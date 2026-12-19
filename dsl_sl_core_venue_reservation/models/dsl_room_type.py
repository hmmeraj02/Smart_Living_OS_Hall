# -*- coding: utf-8 -*-
from odoo import models, fields


class DslRoomType(models.Model):
    _inherit = 'dsl.room.type'

    is_venue = fields.Boolean(
        string='Is Venue',
        default=False,
        tracking=True,
        help=(
            'When enabled, rooms of this type are venue/event rooms. '
            'They will NOT appear in standard allocation flows. '
            'Rent configuration is not required for venue types.'
        ),
    )
    venue_amount = fields.Float(
        string='Venue Booking Amount',
        default=0.0,
        tracking=True,
        help='Fee charged to the requester when this room type is booked as a venue.',
    )
