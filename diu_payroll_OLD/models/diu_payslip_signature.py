# -*- coding: utf-8 -*-
from odoo import fields, models


class HrPayslipSignature(models.Model):
    _name = 'diu_payroll.payslip.signature'
    _description = 'Payslip Signature'
    _inherit = ['mail.thread']
    _order = 'sequence, id'

    sequence = fields.Integer('Sequence', default=1, tracking=True)
    name = fields.Char('Name', required=True, tracking=True)
    signature = fields.Binary(string='Signature', tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)

