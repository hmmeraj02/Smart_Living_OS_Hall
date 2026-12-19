# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class DslRoomTransferType(models.Model):
    _name = 'dsl.room.transfer.type'
    _description = 'Room Transfer Type'
    _order = 'sequence, name'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(string='Code')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Description / Instructions')

    # ── Document upload ───────────────────────────────────────────
    require_attachment = fields.Boolean(
        string='Document Upload Required',
        help="If checked, at least one document must be uploaded before the transfer can be submitted.",
    )
    allow_attachment = fields.Boolean(
        string='Allow Document Upload', default=True,
        help="If unchecked, the upload field is hidden on the transfer request.",
    )
    attachment_instruction = fields.Char(
        string='Required Document',
        help="Describe which document the student/officer must upload (e.g. Medical certificate).",
    )

    # ── Payment ───────────────────────────────────────────────────
    is_payment_required = fields.Boolean(
        string='Payment Required',
        help="If checked, the transfer fee must be invoiced and fully paid before approval.",
    )
    fee_amount = fields.Float(string='Transfer Fee')
    fee_product_id = fields.Many2one(
        'product.product', string='Fee Product',
        help="Product used to generate the transfer fee invoice. "
             "Falls back to the product configured in settings.",
    )

    # ── Rules ─────────────────────────────────────────────────────
    require_reason = fields.Boolean(string='Reason Required', default=True)
    same_hall_only = fields.Boolean(
        string='Same Hall Only',
        help="If checked, the new room must be in the student's current hall.",
    )
    approve_type_id = fields.Many2one(
        'multi.approval.type', string='Approval Type',
        help="Default approval flow applied to transfer requests of this type.",
    )

    transfer_ids = fields.One2many('dsl.sl.room.transfer', 'transfer_type_id', string='Transfers')
    transfer_count = fields.Integer(compute='_compute_transfer_count')

    _sql_constraints = [
        ('code_uniq', 'unique(code)', 'Transfer type code must be unique.'),
    ]

    @api.depends('transfer_ids')
    def _compute_transfer_count(self):
        for rec in self:
            rec.transfer_count = len(rec.transfer_ids)

    @api.constrains('is_payment_required', 'fee_amount')
    def _check_fee_amount(self):
        for rec in self:
            if rec.is_payment_required and rec.fee_amount <= 0:
                raise ValidationError("Transfer fee must be greater than 0 when payment is required.")

    @api.onchange('is_payment_required')
    def _onchange_is_payment_required(self):
        if not self.is_payment_required:
            self.fee_amount = 0.0

    @api.onchange('allow_attachment')
    def _onchange_allow_attachment(self):
        if not self.allow_attachment:
            self.require_attachment = False

    def action_view_transfers(self):
        self.ensure_one()
        return {
            'name': 'Room Transfers',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.room.transfer',
            'view_mode': 'list,form',
            'domain': [('transfer_type_id', '=', self.id)],
            'context': {'default_transfer_type_id': self.id},
        }
