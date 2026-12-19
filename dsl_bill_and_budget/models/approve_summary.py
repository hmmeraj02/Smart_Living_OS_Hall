# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ApproveAdvance(models.Model):
    _name = 'approve.advance.summary'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Advance Approve Summary'

    name = fields.Char('Name')
    vendor_name = fields.Many2one(
        comodel_name="res.partner",
        string='Vendor Name',
        store=True,
    )
    name_job_center = fields.Many2one('job.center', string='Cost Center')
    name_job_create = fields.Many2one(
        'job.create',
        string='Budget Name',
        domain="[('job_center_id', '=', name_job_center)]",
    )
    advance_amount = fields.Float('Advance amount Given')
    total_advance_approve = fields.Float(
        'Total Advance Approved',
        compute='_compute_total_advance_approve',
        store=True,
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Assign To',
        store=True,
        default=lambda self: self.env.uid,
    )
    super_visor = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Supervisor',
        readonly=True,
        store=True,
    )
    work_order_number = fields.Many2one(
        'work.order',
        string='Work Order Number',
        domain="[('job_create_id', '=', name_job_create)]",
    )
    related_account_moves = fields.One2many(
        comodel_name='account.move',
        inverse_name='advance_id',
        string='Related Account Moves',
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('paid', 'Paid'),
    ], default='draft', string='Status', tracking=True)
    note = fields.Text('Note')
    invoice_id = fields.Many2one('account.move', string='Invoice', readonly=True, copy=False)

    @api.onchange('user_id')
    def _onchange_user_id(self):
        if self.user_id:
            employee = self.env['hr.employee'].search([('user_id', '=', self.user_id.id)], limit=1)
            if employee and employee.parent_id and employee.parent_id.user_id:
                self.super_visor = employee.parent_id.user_id
            else:
                self.super_visor = False
        else:
            self.super_visor = False

    @api.onchange('name_job_create')
    def _onchange_name_job_create(self):
        if self.name_job_create:
            self.user_id = self.name_job_create.user_id
            self.super_visor = self.name_job_create.super_visor
            return {
                'domain': {
                    'work_order_number': [('job_create_id', '=', self.name_job_create.id)]
                }
            }
        return {
            'domain': {
                'work_order_number': []
            }
        }

    def action_mark_paid(self):
        self.ensure_one()
        approval_record = self.env['amount.approval'].with_user(SUPERUSER_ID).search(
            [('user_id', '=', self.env.user.id)], limit=1
        )
        if approval_record and self.advance_amount <= approval_record.amount:
            self.state = 'paid'
        else:
            raise UserError(_("You don't have the approval limit to mark this as paid."))

    @api.depends('work_order_number')
    def _compute_total_advance_approve(self):
        for adjustment in self:
            if adjustment.work_order_number:
                cost_advance_records = self.env['cost.advance'].search(
                    [('work_order_number', '=', adjustment.work_order_number.id)]
                )
                total_approve_amount = sum(cost_advance_records.mapped('advance_approve'))
                adjustment.total_advance_approve = total_approve_amount
            else:
                adjustment.total_advance_approve = 0.0

    def open_bill_form(self):
        self.ensure_one()
        if not self.invoice_id:
            invoice_data = {
                'payment_reference': self.name_job_create.name if self.name_job_create else False,
                'partner_id': self.vendor_name.id if self.vendor_name else False,
                'move_type': 'in_invoice',
                'advance_id': self.id,
            }
            new_invoice = self.env['account.move'].create(invoice_data)
            self.invoice_id = new_invoice
        else:
            new_invoice = self.invoice_id

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': new_invoice.id,
            'target': 'current',
        }
