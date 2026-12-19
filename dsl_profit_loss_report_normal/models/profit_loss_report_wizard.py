from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError

class ProfitLossReportWizard(models.Model):
    _name = 'profit.loss.report.wizard.meta'

    from_date = fields.Date('From Date', default=lambda self: fields.datetime.now())
    to_date = fields.Date('To Date', default=lambda self: fields.datetime.now())

    def done(self):
        self.env.cr.execute(""" TRUNCATE TABLE profit_loss_report_data_meta; """)
        company = self.env.company.id
        value_list = list()
        total_inc = 0
        total_cor = 0
        total_exp = 0
        gross_profit = 0
        net_profit = 0

        # Header
        values = {
            'account_type_name': 'Income',
            'layer': '1',
        }
        value_list.append(values)

        ######## Account Income
        account_ids = self.env['account.account'].sudo().with_company(company).search([
            ('company_ids', 'in', [company]),
            ('account_type', '=', 'income')
        ]).ids

        all_filtered_journal_items = self.env['account.move.line'].sudo().with_company(company).search([
            ('company_id', '=', company),
            ('account_id', 'in', account_ids),
            ('date', '>=', self.from_date),
            ('date', '<=', self.to_date)
        ])

        for item in all_filtered_journal_items:
            if item.move_id.state == 'posted':
                values = {
                    'account_id': item.account_id.id,
                    'date': item.date,
                    'customer_id': item.partner_id.id,
                    'debit': item.debit,
                    'credit': item.credit,
                    'qty': item.quantity,
                    'amount': item.credit - item.debit,
                    # Removed account_type here to bypass database error!
                    'layer': '3',
                }
                total_inc += (item.credit - item.debit)
                value_list.append(values)

        ######## Account Other Income
        account_ids = self.env['account.account'].sudo().with_company(company).search([
            ('company_ids', 'in', [company]),
            ('account_type', '=', 'income_other')
        ]).ids

        all_filtered_journal_items = self.env['account.move.line'].sudo().with_company(company).search([
            ('company_id', '=', company),
            ('account_id', 'in', account_ids),
            ('date', '>=', self.from_date),
            ('date', '<=', self.to_date)
        ])

        for item in all_filtered_journal_items:
            if item.move_id.state == 'posted':
                values = {
                    'account_id': item.account_id.id,
                    'date': item.date,
                    'customer_id': item.partner_id.id,
                    'debit': item.debit,
                    'credit': item.credit,
                    'qty': item.quantity,
                    'amount': item.credit - item.debit,
                    # Removed account_type
                    'layer': '3',
                }
                total_inc += (item.credit - item.debit)
                value_list.append(values)

        # Footer
        values = {
            'account_type_name': 'Total Income',
            'amount': total_inc,
            'layer': '2',
        }
        value_list.append(values)

        # Header
        values = {
            'account_type_name': 'Cost of Revenue',
            'layer': '1',
        }
        value_list.append(values)

        ######## Account Cost of Revenue
        account_ids = self.env['account.account'].sudo().with_company(company).search([
            ('company_ids', 'in', [company]),
            ('account_type', '=', 'expense_direct_cost')
        ]).ids

        all_filtered_journal_items = self.env['account.move.line'].sudo().with_company(company).search([
            ('company_id', '=', company),
            ('account_id', 'in', account_ids),
            ('date', '>=', self.from_date),
            ('date', '<=', self.to_date)
        ])

        for item in all_filtered_journal_items:
            if item.move_id.state == 'posted':
                values = {
                    'account_id': item.account_id.id,
                    'date': item.date,
                    'customer_id': item.partner_id.id,
                    'debit': item.debit,
                    'credit': item.credit,
                    'qty': item.quantity,
                    'amount': item.debit - item.credit,
                    # Removed account_type
                    'layer': '3',
                }
                value_list.append(values)
                total_cor += (item.debit - item.credit)

        # Gross Profit
        gross_profit = (total_inc - total_cor)
        values = {
            'account_type_name': 'Gross Profit',
            'amount': gross_profit,
            'layer': '2',
        }
        value_list.append(values)

        # Header
        values = {
            'account_type_name': 'Expenses',
            'layer': '1',
        }
        value_list.append(values)

        ######## Account Expense
        account_ids = self.env['account.account'].sudo().with_company(company).search([
            ('company_ids', 'in', [company]),
            ('account_type', '=', 'expense')
        ]).ids

        all_filtered_journal_items = self.env['account.move.line'].sudo().with_company(company).search([
            ('company_id', '=', company),
            ('account_id', 'in', account_ids),
            ('date', '>=', self.from_date),
            ('date', '<=', self.to_date)
        ])

        for item in all_filtered_journal_items:
            if item.move_id.state == 'posted':
                values = {
                    'account_id': item.account_id.id,
                    'date': item.date,
                    'customer_id': item.partner_id.id,
                    'debit': item.debit,
                    'credit': item.credit,
                    'qty': item.quantity,
                    'amount': item.debit - item.credit,
                    # Removed account_type
                    'layer': '3',
                }
                total_exp += (item.debit - item.credit)
                value_list.append(values)

        ######## Account Depreciation
        account_ids = self.env['account.account'].sudo().with_company(company).search([
            ('company_ids', 'in', [company]),
            ('account_type', '=', 'expense_depreciation')
        ]).ids

        all_filtered_journal_items = self.env['account.move.line'].sudo().with_company(company).search([
            ('company_id', '=', company),
            ('account_id', 'in', account_ids),
            ('date', '>=', self.from_date),
            ('date', '<=', self.to_date)
        ])

        for item in all_filtered_journal_items:
            if item.move_id.state == 'posted':
                values = {
                    'account_id': item.account_id.id,
                    'date': item.date,
                    'customer_id': item.partner_id.id,
                    'debit': item.debit,
                    'credit': item.credit,
                    'qty': item.quantity,
                    'amount': item.debit - item.credit,
                    # Removed account_type
                    'layer': '3',
                }
                total_exp += (item.debit - item.credit)
                value_list.append(values)

        # Footer
        values = {
            'account_type_name': 'Total Expense',
            'amount': total_exp,
            'layer': '2',
        }
        value_list.append(values)

        # Net Profit
        net_profit = (gross_profit - total_exp)
        values = {
            'account_type_name': 'Net Profit',
            'amount': net_profit,
            'layer': '2',
        }
        value_list.append(values)

        for values in value_list:
            values['start_date'] = self.from_date
            values['end_date'] = self.to_date
            if 'account_id' in values:
                exist = self.env['profit.loss.report.data.meta'].search([('account_id', '=', values['account_id'])])
                if exist:
                    exist.write({
                        'amount': exist.amount + values['amount']
                    })
                else:
                    self.env['profit.loss.report.data.meta'].create(values)
            else:
                self.env['profit.loss.report.data.meta'].create(values)

        docids = self.env['profit.loss.report.data.meta'].search([])
        if len(docids) > 0:
            return self.env.ref('dsl_profit_loss_report_normal.report_profit_loss_report').report_action(docids)
        else:
            raise UserError("No Record Found")

    def close(self):
        pass