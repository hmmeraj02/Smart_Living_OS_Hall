# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlDiningWeekday(models.Model):
    _name = 'dsl.sl.dining.weekday'
    _description = 'Dining Weekday'
    _order = 'weekday_no asc'

    name = fields.Char(string='Day', required=True, translate=True)
    weekday_no = fields.Integer(
        string='Weekday No',
        help='Python weekday integer: 0=Monday ... 6=Sunday',
        required=True,
    )
    sequence = fields.Integer(default=10)
