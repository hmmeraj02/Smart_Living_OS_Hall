# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlDiningVendor(models.Model):
    """Approved vendors for Dining purchase orders."""
    _name = 'dsl.sl.dining.vendor'
    _description = 'Dining Vendor'
    _order = 'partner_id'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        required=True,
        ondelete='cascade',
    )
    note = fields.Text(string='Note')

    _sql_constraints = [
        ('unique_partner', 'UNIQUE(partner_id)', 'This vendor is already in the dining vendor list.'),
    ]
