# -*- coding: utf-8 -*-
from odoo import models, fields


class EventSlGuest(models.Model):
    """
    A guest attached to an event registration.
    One registration may have up to event_id.allowed_guest_no guests
    when event_id.allow_guest is True.
    """
    _name = 'event.sl.guest'
    _description = 'Event Registration Guest'
    _order = 'registration_id, id'

    registration_id = fields.Many2one(
        'event.registration',
        string='Registration',
        required=True,
        ondelete='cascade',
        index=True,
    )
    event_id = fields.Many2one(
        'event.event',
        string='Event',
        related='registration_id.event_id',
        store=True,
        readonly=True,
    )

    name = fields.Char(string='Guest Name', required=True)
    email = fields.Char(string='Guest Email')
    phone = fields.Char(string='Guest Phone')
    note = fields.Char(string='Note')
