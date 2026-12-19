# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningType(models.Model):
    _name = 'dsl.sl.dining.type'
    _description = 'Dining Type'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Type Name', required=True, tracking=True, translate=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.type') or 'New')
        return super().create(vals_list)
