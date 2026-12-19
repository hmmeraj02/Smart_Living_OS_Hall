# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSl(models.Model):
    _inherit = 'dsl.sl'

    responsible_sl_officer_ids = fields.Many2many('res.users', 'sl_officer_rel', 'sl_id', 'user_id', string='Responsible Hall Officers', domain="[('share', '=', False)]", tracking=True)
    responsible_provost_ids = fields.Many2many('res.users', 'sl_provost_rel', 'sl_id', 'user_id', string='Responsible Provosts', domain="[('share', '=', False)]", tracking=True)
    total_allocated = fields.Integer(string='Total Allocated', compute='_compute_allocation_counts')
    available_count = fields.Integer(string='Available', compute='_compute_allocation_counts')
    message_from_provost = fields.Text(string="Message from Provost")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # When creating from Hall Management (SH context), default sl_type_id to Student Hall
        if self.env.context.get('default_sl_type_search_code') == 'SH':
            if 'sl_type_id' in fields_list and not res.get('sl_type_id'):
                sh_type = self.env['dsl.sl.type'].search(
                    [('search_code', '=', 'SH')], limit=1
                )
                if sh_type:
                    res['sl_type_id'] = sh_type.id
        return res

    @api.depends('room_ids', 'room_ids.total_allocated', 'room_ids.available_count')
    def _compute_allocation_counts(self):
        for rec in self:
            rec.total_allocated = sum(rec.room_ids.mapped('total_allocated'))
            rec.available_count = sum(rec.room_ids.mapped('available_count'))
