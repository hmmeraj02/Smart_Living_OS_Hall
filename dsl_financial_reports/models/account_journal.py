# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    dsl_is_opening = fields.Boolean(
        string='Opening Balance Journal',
        help="Entries of this journal are balances brought forward: the hall financial statements show them in "
             "the opening balance of a period instead of counting them as period activity.")
