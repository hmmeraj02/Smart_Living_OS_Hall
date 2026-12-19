# -*- coding: utf-8 -*-
from odoo import api, fields, models

class OpAcademicPaymentHead(models.Model):
    _name = "op.academic.payment.head"
    _description = 'Academic Payment Heads'

    name = fields.Char(string='Name', required=True)
    note = fields.Text(string='Note')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], string='Status', default='draft')
    sequence = fields.Integer(string='Sequence')
    erp_code = fields.Char(string='ERP Head Name')
    is_other = fields.Boolean(string="Other Head", default=False, tracking=True)

    _sql_constraints = [
        ('sequence_unique', 'unique(sequence)', 'Sequence already exists!'),
    ]
