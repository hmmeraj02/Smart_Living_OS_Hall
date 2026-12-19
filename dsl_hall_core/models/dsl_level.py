# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslLevel(models.Model):
    _inherit = 'dsl.level'

    total_allocated = fields.Integer(string='Total Allocated', compute='_compute_allocation_counts')
    available_count = fields.Integer(string='Available', compute='_compute_allocation_counts')
    support_mobile = fields.Char(
        string='Support Mobile No',
        help="Emergency / support contact number shown to students living on this level.",
    )


    @api.depends('room_ids', 'room_ids.total_allocated', 'room_ids.available_count')
    def _compute_allocation_counts(self):
        for rec in self:
            rec.total_allocated = sum(rec.room_ids.mapped('total_allocated'))
            rec.available_count = sum(rec.room_ids.mapped('available_count'))
