from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = "account.account"

    is_investment = fields.Boolean(string="Is Investment?")
