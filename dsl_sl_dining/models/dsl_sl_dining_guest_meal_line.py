# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningGuestMealLine(models.Model):
    _name = 'dsl.sl.dining.guest.meal.line'
    _description = 'Dining Guest Meal Line'
    _order = 'id'

    parent_id = fields.Many2one(
        'dsl.sl.dining.guest.meal',
        string='Guest Meal',
        required=True,
        ondelete='cascade',
    )
    name = fields.Char(string='Guest Name', required=True)
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
