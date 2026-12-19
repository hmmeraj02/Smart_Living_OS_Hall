# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningMenuLine(models.Model):
    _name = 'dsl.sl.dining.menu.line'
    _description = 'Dining Menu Day Line'
    _order = 'date_no'

    parent_id = fields.Many2one(
        'dsl.sl.dining.menu',
        string='Menu',
        required=True,
        ondelete='cascade',
    )
    date_no = fields.Integer(string='Day No.', required=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Note')
    food_line_ids = fields.One2many(
        'dsl.sl.dining.menu.food',
        'parent_id',
        string='Food Items',
    )
