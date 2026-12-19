from odoo import models, fields, api, _

from datetime import datetime, timedelta
from odoo.exceptions import UserError


class AAMReportTrialBalance(models.TransientModel):
    _name = 'aam.report.trial.balance'
    _order = 'layer asc,id asc'


    credit = fields.Float('Credit')
    debit = fields.Float('Debit')
    balance = fields.Float('Balance')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.user.company_id.currency_id.id)

    account_name = fields.Char('Account Name')
    group_name = fields.Char('Group Name')
    layer = fields.Integer('Layer')
    
    start_date = fields.Date('start date')
    end_date = fields.Date('start date')
    display_debit_credit = fields.Boolean("Display Debit/Credit")
    report_style = fields.Char('Report Style')
    report_type = fields.Char('Report Type')