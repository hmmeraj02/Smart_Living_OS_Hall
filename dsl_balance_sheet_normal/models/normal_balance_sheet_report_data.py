from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class NormalBalanceSheetReportData(models.TransientModel):
    _name = 'normal.balance.sheet.report.data.meta'
    # _order = 'priority asc,layer asc,id asc'
    _order = 'priority asc,id asc'

    date = fields.Date('Date')
    account_id = fields.Many2one('account.account','Account')
    credit = fields.Float('Credit')
    debit = fields.Float('Debit')
    balance = fields.Float('Balance')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id.id)

    account_name = fields.Char('Account Name')
    group_name = fields.Char('Group Name')
    account_type_name = fields.Char('Account type')
    layer = fields.Integer('Layer')
    priority = fields.Integer('Layer')
    
    start_date = fields.Date('start date')
    end_date = fields.Date('start date')
    display_debit_credit = fields.Boolean("Display Debit/Credit")
    report_type = fields.Selection([('detail','Details'),('summary','Summary')], string="Report Type")    
    