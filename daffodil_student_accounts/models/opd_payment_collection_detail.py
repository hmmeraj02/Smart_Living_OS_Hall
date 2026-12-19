# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class OpdPaymentCollectionDetail(models.Model):
    _name = "opd.payment.collection.detail"
    _description = 'Payment Collection Details'

    code = fields.Char(string='Code')

    other_head = fields.Boolean(related="other_head_id.is_other", string="Other Fee", readonly=True)
    other_head_receivable_id = fields.Many2one(comodel_name='opd.payment.collection', string='Received Head')
    other_head_id = fields.Many2one(comodel_name="op.academic.payment.head", string="Other Fee")
    total_payable_amount = fields.Float(string="Amount")
    late_fee_amount = fields.Float(string="Late Fee Amount")
    description = fields.Text(string="Description")

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Code already exists!')
    ]


    @api.model
    def create(self, vals):
        vals['code'] = self.env['ir.sequence'].next_by_code('opd.payment.collection.detail')
        res = super(OpdPaymentCollectionDetail, self).create(vals)
        return res