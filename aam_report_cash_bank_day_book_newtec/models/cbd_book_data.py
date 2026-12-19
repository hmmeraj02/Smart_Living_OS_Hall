from odoo import models, fields, api, _

from odoo.exceptions import UserError


class AAMReportTrialBalance(models.TransientModel):
    _name = 'aam.report.cbd.book'


    credit = fields.Float('Credit')
    debit = fields.Float('Debit')
    balance = fields.Float('Balance')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.user.company_id.currency_id.id)

    start_date = fields.Date('start date')
    end_date = fields.Date('start date')
    report_type = fields.Char('Report Type')
    date = fields.Date(string="Date")
    journal = fields.Char(string="Journal")
    move = fields.Char(string="Move")
    partner = fields.Char(string="partner")
    ref = fields.Char(string="ref")
    line_type = fields.Char(string="line_type")
    balance_state = fields.Char(string="balance_state")