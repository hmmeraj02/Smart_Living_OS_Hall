# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError

class DslAllowAmountWizard(models.TransientModel):
    _name = 'dsl.allow.amount.wizard'
    _description = 'Allow Amount Wizard'

    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Allocation', required=True)
    allowed_amount = fields.Float(string='Allowed Amount', required=True)

    def action_confirm(self):
        self.ensure_one()
        if self.allowed_amount <= 0:
            raise UserError("Allowed amount must be greater than zero.")
        if self.allowed_amount > self.allocation_id.total_payable:
            raise UserError("Allowed amount cannot be greater than the total payable amount.")
        self.allocation_id.allowed_amount = self.allowed_amount
