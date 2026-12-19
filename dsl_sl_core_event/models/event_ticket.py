# -*- coding: utf-8 -*-
from odoo import models, fields


class EventEventTicket(models.Model):
    """Add price and currency fields to event tickets (normally added by event_sale)."""
    _inherit = 'event.event.ticket'

    price = fields.Float(
        string='Price',
        digits='Product Price',
        default=0.0,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='event_id.company_id.currency_id',
        readonly=True,
        store=True,
    )
