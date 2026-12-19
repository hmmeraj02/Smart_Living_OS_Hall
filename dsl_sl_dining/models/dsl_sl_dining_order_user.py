# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlDiningOrderUser(models.Model):
    _name = 'dsl.sl.dining.order.user'
    _description = 'Dining Order Registered User'
    _order = 'user_id'

    user_id = fields.Many2one(
        'res.users',
        string='User',
        required=True,
        ondelete='cascade',
    )
    registration_no = fields.Char(string='Registration No', readonly=True)
    no_of_guest = fields.Integer(
        string='No. of Guests',
        default=0,
    )
