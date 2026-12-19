# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlCoreComplainCategory(models.Model):
    _name = 'dsl.sl.core.complain.category'
    _description = 'Smart Living Core Complain Category'
    _order = 'name'

    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    name = fields.Char(string='Name', required=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Note')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.sl.core.complain.category') or 'New'
        return super().create(vals_list)
