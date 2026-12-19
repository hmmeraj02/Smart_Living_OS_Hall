# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class JobSummaryAdditionalItem(models.Model):
    _name = 'job.summary.additional.item'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Additional Item'
    _rec_name = 'item_name'

    job_summary_id = fields.Many2one('job.summary', string='Job Summary')
    item_name = fields.Char(string='Item Name')
    quantity = fields.Float(string='Quantity')
    unit_price = fields.Float(string='Unit Price')
    total = fields.Float(string='Total', compute='_compute_total', store=True)
    unit = fields.Selection([
        ("bag", "BAG"),
        ("box", "BOX"),
        ("cft", "CFT"),
        ("dollar", "DOLLAR"),
        ("floor", "FLOOR"),
        ("foot", "FOOT"),
        ("gm", "GM"),
        ("inch", "INCH"),
        ("kg", "KG"),
        ("liter", "LITER"),
        ("mbps", "MBPS"),
        ("meter", "METER"),
        ("ml", "ML"),
        ("node", "NODE"),
        ("package", "PACKAGE"),
        ("pair", "PAIR"),
        ("per month", "PER MONTH"),
        ("person", "PERSON"),
        ("pices", "PICES"),
        ("pkt", "PKT"),
        ("ream", "REAM"),
        ("set", "SET"),
        ("sft", "SFT"),
        ("taka", "TAKA"),
        ("ton", "TON"),
        ("yards", "YARDS"),
        ("year", "YEAR"),
    ])
    approved_amount = fields.Float('Approve', compute='_compute_approved_amount', inverse='_set_approved_amount', store=True)

    @api.depends('total')
    def _compute_approved_amount(self):
        for record in self:
            record.approved_amount = record.total

    def _set_approved_amount(self):
        for record in self:
            record.total = record.approved_amount

    @api.depends('quantity', 'unit_price')
    def _compute_total(self):
        for record in self:
            record.total = record.quantity * record.unit_price


class JobSummaryAdditionalApprover(models.Model):
    _name = 'job.summary.additional.approver'
    _description = 'Additional Approver'

    job_summary_id = fields.Many2one('job.summary', string='Job Summary')
    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Request By',
        store=True,
        required=True,
        default=lambda self: self.env.user.id
    )
    option = fields.Selection([
        ('recommendation', 'Forward'),
        ('approve', 'Approve'),
        ('reject', 'Reject')
    ], string='Flow')
    recommended_user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Forwarded To',
        store=True
    )
    b_note = fields.Char("Note")
    time_of_approval = fields.Datetime(
        string='Time of Approval/Forward',
        default=fields.Datetime.now
    )
    status_display = fields.Char(string='Status', compute='_compute_status_display', store=True, readonly=True)
    approved_amount = fields.Float(string='Approved Amount', copy=False)

    @api.depends('option')
    def _compute_status_display(self):
        for record in self:
            if record.option == 'reject':
                record.status_display = 'Rejected'
            elif record.option == 'recommendation':
                record.status_display = 'Forwarded'
            elif record.option == 'approve':
                record.status_display = 'Approved'
            else:
                record.status_display = False

    def unlink(self):
        raise ValidationError(_("Approver records cannot be deleted."))
