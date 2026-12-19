from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class AAMReportGeneralLedger(models.TransientModel):
    _name = 'aam.report.general.ledger'
    _order = 'layer asc,id asc'


    credit = fields.Float('Credit')
    debit = fields.Float('Debit')
    balance = fields.Float('Balance')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.user.company_id.currency_id.id)

    account_name = fields.Char('Account Name')
    group_name = fields.Char('Group Name')
    layer = fields.Integer('Layer')

    from_date = fields.Date(string="Start Date")
    to_date = fields.Date(string="End Date")
    display_debit_credit = fields.Boolean("Display Debit/Credit")
    report_style = fields.Char('Report Style')
    report_type = fields.Char('Report Type')
    date = fields.Date(string="Date")
    journal = fields.Char(string="Journal")
    move = fields.Char(string="Move")
    partner = fields.Char(string="partner")
    ref = fields.Char(string="ref")
    line_type = fields.Char(string="line_type")
    partner_id = fields.Many2one('res.partner', string="Partner")
