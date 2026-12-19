# -*- coding: utf-8 -*-
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sl_core_venue_product_id = fields.Many2one(
        'product.product',
        string='Venue Booking Product',
        config_parameter='dsl_sl_core_venue_reservation.venue_product_id',
        help='Product used as the invoice line when a user submits a venue reservation.',
        domain=[('type', 'in', ['service', 'consu'])],
    )
