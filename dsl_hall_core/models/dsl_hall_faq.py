# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslHallFaq(models.Model):
    _name = 'dsl.hall.faq'
    _description = 'Hall FAQ'
    _order = 'sequence asc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Question', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    answer = fields.Text(string='Answer', tracking=True)
    is_publish = fields.Boolean(string='Published', default=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.hall.faq') or 'New'
        return super().create(vals_list)
