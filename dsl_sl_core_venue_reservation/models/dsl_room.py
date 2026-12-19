# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoom(models.Model):
    _inherit = 'dsl.room'

    is_venue = fields.Boolean(
        string='Is Venue',
        compute='_compute_is_venue',
        store=True,
        readonly=False,
        tracking=True,
        help=(
            'Auto-set from Room Type is_venue flag. '
            'Can be manually overridden per room. '
            'Venue rooms are bookable via Venue Reservations.'
        ),
    )

    @api.depends('room_type_id', 'room_type_id.is_venue')
    def _compute_is_venue(self):
        for rec in self:
            rec.is_venue = bool(rec.room_type_id and rec.room_type_id.is_venue)
