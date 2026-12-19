# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoomType(models.Model):
    _inherit = 'dsl.room.type'

    event_venue = fields.Boolean(
        string='Event Venue',
        default=False,
        tracking=True,
        help=(
            'When enabled, all rooms of this type will be automatically '
            'marked as event venues. They will appear in the Venue Room '
            'selection on Smart Living Events, but NOT in facility allocation '
            'requests or the student portal.'
        ),
    )


class DslRoom(models.Model):
    _inherit = 'dsl.room'

    event_venue = fields.Boolean(
        string='Event Venue',
        default=False,
        tracking=True,
        help=(
            'When enabled, this room is used as an event venue. '
            'It will appear in the Venue Room selection on Smart Living Events, '
            'but will NOT appear in facility allocation requests or the student portal.'
        ),
    )

    @api.onchange('room_type_id')
    def _onchange_room_type_id(self):
        for rec in self:
            if rec.room_type_id.event_venue:
                rec.event_venue = True
            else:
                rec.event_venue = False
