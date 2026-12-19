# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlRelationship(models.Model):
    _name = 'dsl.sl.relationship'
    _description = 'Guardian Relationship Type'
    _order = 'name'

    code = fields.Char(
        string='Code', readonly=True, copy=False, default='New',
    )
    name = fields.Char(string='Relationship', required=True, translate=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('name_uniq', 'UNIQUE(name)', 'Relationship type must be unique.'),
        ('code_uniq', 'UNIQUE(code)', 'Relationship code must be unique.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('code') or vals['code'] == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.sl.relationship') or 'New'
        return super().create(vals_list)
