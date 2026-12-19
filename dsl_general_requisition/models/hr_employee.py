# -*- coding: utf-8 -*-
from odoo import api, fields, models

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    location_id = fields.Many2one(
        'stock.location',
        string="Location",
        help="Stock location associated with this employee (used as requisition destination location)."
    )
    destination_location_id = fields.Many2one(
        'stock.location',
        string="Destination Location",
        related='location_id',
        readonly=False,
        store=True,
        help="Location where requested products will be allocated."
    )
