# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlTerms(models.Model):
    _name = 'dsl.sl.terms'
    _description = 'Smart Living Terms and Conditions'

    name = fields.Char(string='Name', required=True)
    code = fields.Selection([
        ('allocation', 'Allocation'),
        ('renewal', 'Renewal'),
        ('cancellation', 'Cancellation'),
    ], string='Code', required=True, copy=False)
    terms = fields.Html(string='Terms & Conditions', required=True)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'The terms code must be unique!'),
    ]
