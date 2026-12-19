# -*- coding: utf-8 -*-
from odoo import models, fields


class AccountMove(models.Model):
    _inherit = 'account.move'

    dining_registration_id = fields.Many2one(
        'dsl.sl.dining.registration',
        string='Dining Registration',
        ondelete='set null',
        copy=False,
        index=True,
    )
