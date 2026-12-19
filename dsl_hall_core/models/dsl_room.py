# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoom(models.Model):
    _inherit = 'dsl.room'

    # ── Allocation ──
    allocation_ids = fields.One2many(
        'dsl.sl.allocation.request',
        'room_id',
        string="Allocations",
        domain=[('state', 'in', ['provost_approved'])],
        context={'default_state': 'provost_approved'}
    )
    total_allocated = fields.Integer(
        string='Total Allocated', compute='_compute_allocation_counts', search='_search_total_allocated')
    available_count = fields.Integer(
        string='Available', compute='_compute_allocation_counts', search='_search_available_count')


    def _compute_allocation_counts(self):
        for rec in self:
            allocated = self.env['dsl.sl.allocation.request'].search_count([
                ('room_id', '=', rec.id),
                ('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved'])
            ])
            rec.total_allocated = allocated
            rec.available_count = max((rec.capacity or 0) - allocated, 0)

    def _search_total_allocated(self, operator, value):
        rooms = self.search([])
        valid_ids = []
        if operator == '>':
            valid_ids = [r.id for r in rooms if r.total_allocated > value]
        elif operator == '<':
            valid_ids = [r.id for r in rooms if r.total_allocated < value]
        elif operator == '=':
            valid_ids = [r.id for r in rooms if r.total_allocated == value]
        elif operator == '>=':
            valid_ids = [r.id for r in rooms if r.total_allocated >= value]
        elif operator == '<=':
            valid_ids = [r.id for r in rooms if r.total_allocated <= value]
        elif operator == '!=':
            valid_ids = [r.id for r in rooms if r.total_allocated != value]
        if not valid_ids:
            return [('id', '=', 0)]
        return [('id', 'in', valid_ids)]

    def _search_available_count(self, operator, value):
        rooms = self.search([])
        valid_ids = []
        if operator == '>':
            valid_ids = [r.id for r in rooms if r.available_count > value]
        elif operator == '<':
            valid_ids = [r.id for r in rooms if r.available_count < value]
        elif operator == '=':
            valid_ids = [r.id for r in rooms if r.available_count == value]
        elif operator == '>=':
            valid_ids = [r.id for r in rooms if r.available_count >= value]
        elif operator == '<=':
            valid_ids = [r.id for r in rooms if r.available_count <= value]
        elif operator == '!=':
            valid_ids = [r.id for r in rooms if r.available_count != value]
        return [('id', 'in', valid_ids)]


    @api.depends('allocation_ids.state')
    def _compute_approved_allocations(self):
        for record in self:
            record.approved_allocation_ids = record.allocation_ids.filtered(
                lambda x: x.state == 'provost_approved'
            )

    def action_create_allocation(self):
        self.ensure_one()
        return {
            'name': 'New Allocation',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.allocation.request',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_room_id': self.id,
                'default_level_id': self.level_id.id,
                'default_sl_id': self.sl_id.id,
            }
        }
