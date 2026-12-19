from odoo import models, fields, api, _
import odoo.addons.decimal_precision as dp
from datetime import datetime, timedelta
from odoo.exceptions import UserError

class AccountJournal(models.Model):
    _inherit = "account.journal"

    payment_debit_account_id = fields.Many2one('account.account', string="Payment Debit Account")
    payment_credit_account_id = fields.Many2one('account.account', string="Payment Credit Account")


class AAMReportCBDBookWizard(models.TransientModel):
    _name = 'aam.report.cbd.book.wizard'

    from_date = fields.Date('Start Date')
    to_date = fields.Date('End Date')

    report_type = fields.Selection([('day','Day Book'),('cash','Cash Book'),('bank','Bank Book')], string="Report Type", default='day')
    bank_journal_id = fields.Many2one('account.journal', string="Journal")
    cash_journal_id = fields.Many2one('account.journal', string="Journal")
    journal_id = fields.Many2one('account.journal', string="Journal")

    def print_report(self):
        self.env.cr.execute(""" TRUNCATE TABLE aam_report_cbd_book; """)
        if self.report_type == 'day' and not self.from_date and not self.to_date:
            self.from_date = fields.Date.today()
            self.to_date = fields.Date.today()

        company_id = self.env.company
        journal_domain = [('company_id','=',company_id.id),('move_id.state','=','posted')]
        account_ids = list()
        if self.report_type == "day":
            bc_journals = self.env['account.journal'].search([('type','in',['bank','cash'])])
        else:
            bc_journals = self.journal_id
        for journal_id in bc_journals:
            if journal_id.default_account_id and journal_id.default_account_id.id not in account_ids:
                account_ids.append(journal_id.default_account_id.id)
            if journal_id.payment_debit_account_id and journal_id.payment_debit_account_id.id not in account_ids:
                account_ids.append(journal_id.payment_debit_account_id.id)
            if journal_id.payment_credit_account_id and journal_id.payment_credit_account_id.id not in account_ids:
                account_ids.append(journal_id.payment_credit_account_id.id)
            journal_domain.append(('account_id','in',account_ids))

        opening_move_line = []
        if self.from_date:
            doamin = journal_domain + [('date','<',self.from_date)]
            opening_move_line = self.env['account.move.line'].search(doamin, order="date asc")
            journal_domain.append(('date','>=',self.from_date))
        if self.to_date:
            journal_domain.append(('date','<=',self.to_date))
        current_move_line = self.env['account.move.line'].search(journal_domain, order="date asc")

        total_debit = total_credit = 0
        opening_total = 0
        for line in opening_move_line:
            opening_total += (line.debit-line.credit)
        balance_state = "Cr"
        if opening_total > 0:
            balance_state = "Dr"
            total_debit = abs(opening_total)
        else:
            balance_state = "Cr"
            total_credit = abs(opening_total)
        self.env['aam.report.cbd.book'].create({
                    'ref': "Opening Balance",
                    'balance': abs(opening_total),
                    'balance_state': balance_state,
                    'debit': total_debit,
                    'credit': total_credit,
                    'report_type': self.report_type,
                    'start_date': self.from_date,
                    'end_date': self.to_date,
                    'line_type': 'opening',
                    'journal': journal_id.name,
                })

        current_total = opening_total

        for line in current_move_line:
            total_debit += line.debit
            total_credit += line.credit
            balance = line.debit - line.credit
            current_total += balance
            if current_total > 0:
                balance_state = "Dr"
            else:
                balance_state = "Cr"
            self.env['aam.report.cbd.book'].create({
                    'date': line.date,
                    'journal': line.journal_id.name,
                    'move': line.move_id.name,
                    'partner': line.partner_id.name,
                    'ref': line.move_id.ref or line.name,
                    'balance': abs(current_total),
                    'balance_state': balance_state,
                    'debit': line.debit,
                    'credit': line.credit,
                    'report_type': self.report_type,
                    'start_date': self.from_date,
                    'end_date': self.to_date,
                    'line_type': 'line',
                    'journal': journal_id.name,
                })

        closing_total = total_debit - total_credit
        balance_state = "Cr"
        if closing_total > 0:
            balance_state = "Dr"
        self.env['aam.report.cbd.book'].create({
                    'ref': "Closing Balance",
                    'balance': abs(closing_total),
                    'balance_state': balance_state,
                    'debit': total_debit,
                    'credit': total_credit,
                    'report_type': self.report_type,
                    'start_date': self.from_date,
                    'end_date': self.to_date,
                    'line_type': 'closing',
                    'journal': journal_id.name,
                })



        docids = self.env['aam.report.cbd.book'].search([])
        if len(docids)>0:
            return self.env.ref('aam_report_cash_bank_day_book_newtec.aam_report_cbd_book').report_action(docids)
        else:
            raise UserError("No Record Found")
