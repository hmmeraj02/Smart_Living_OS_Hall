from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class PaymentReportData(models.TransientModel):
    _name = 'payment.report.data.meta'
    _order = 'date desc'

    communication = fields.Char('INV/MR')
    date = fields.Date('Date')
    customer_id = fields.Many2one('res.partner','Partner Name')
    cash = fields.Float('Cash')
    bank = fields.Float('Bank')
    inv_amount = fields.Float('Inv. Amt')
    due = fields.Float('Due')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.user.company_id.currency_id.id)

    partner_type = fields.Char('Type')
    journal_id = fields.Many2one('account.journal', 'Journal')

    start_date = fields.Date('start date')
    end_date = fields.Date('start date')
