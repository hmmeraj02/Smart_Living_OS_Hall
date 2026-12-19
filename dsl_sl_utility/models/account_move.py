# -*- coding: utf-8 -*-
from odoo import models, fields


class AccountMove(models.Model):
    _inherit = 'account.move'

    utility_bill_id = fields.Many2one(
        'dsl.sl.utility.bill',
        string='Source Utility Bill',
        ondelete='set null',
        copy=False,
        index=True,
        help='Monthly utility bill record from which this vendor bill was generated.'
    )

