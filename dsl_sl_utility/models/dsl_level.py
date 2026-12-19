# -*- coding: utf-8 -*-
from odoo import models, fields


class DslLevel(models.Model):
    _inherit = 'dsl.level'

    utility_responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_level_utility_user_rel',
        'level_id',
        'user_id',
        string='Utility Responsible Users',
        domain="[('share', '=', False)]",
        tracking=True,
        help='Staff / Officers responsible for utility management on this floor.'
    )
    # Direct alias supporting the exact requested variable name
    utility_reponsible_usres = fields.Many2many(
        'res.users',
        related='utility_responsible_user_ids',
        readonly=False,
        string='Utility Responsible Users (Alias)'
    )

