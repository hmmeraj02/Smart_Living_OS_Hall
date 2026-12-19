# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslCancelReason(models.Model):
    _name = 'dsl.cancel.reason'
    _description = 'Cancellation Reason'
    _order = 'name'

    name = fields.Char(string='Reason Name', required=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True)
    greeting_type = fields.Selection([
        ('degree', 'Degree Completion'),
        ('job', 'Internee / Job Issue'),
    ], string='Greeting Card Category', help='Configure whether this cancellation reason triggers an official celebratory farewell greeting card.')
    note = fields.Text(string='Note')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.cancel.reason') or 'New'
        return super().create(vals_list)
