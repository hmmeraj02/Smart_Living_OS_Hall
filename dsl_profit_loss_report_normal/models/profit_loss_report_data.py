from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class ProfitLossReportData(models.TransientModel):
    _name = 'profit.loss.report.data.meta'
    _order = 'id asc'

    date = fields.Date('Date')
    customer_id = fields.Many2one('res.partner','Partner Name')
    account_id = fields.Many2one('account.account','Account')
    credit = fields.Float('Credit')
    debit = fields.Float('Debit')
    qty = fields.Float('Qty')
    amount = fields.Float('Qty')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.user.company_id.currency_id.id)

    # account_type = fields.Many2one('account.account.type','Account type')
    # account_type = fields.Char(string='Account Type')
    account_type_name = fields.Char('Account type')
    layer = fields.Char('Layer')
    
    start_date = fields.Date('start date')
    end_date = fields.Date('start date')