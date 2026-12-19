# -*- coding: utf-8 -*-
from odoo import fields, models


class JobCenterHall(models.Model):
    _inherit = 'job.center'

    hall_id = fields.Many2one(
        'dsl.sl', string='Hall', index='btree_not_null', tracking=True,
        help="Hall this cost center belongs to. Budgets, advances and bills of the cost center are reported "
             "under this hall in the hall-wise financial statements.")
