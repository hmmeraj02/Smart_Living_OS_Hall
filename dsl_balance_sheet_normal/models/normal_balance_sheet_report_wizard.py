from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class NormalBalanceSheetReportWizard(models.Model):
    _name = 'normal.balance.sheet.report.wizard.meta'

    from_date = fields.Date('From Date', required=False)
    to_date = fields.Date('To Date', default=lambda self: fields.datetime.now(), required=True)
    display_debit_credit = fields.Boolean("Display Debit/Credit")
    entry_post_status = fields.Selection([('posted', 'All Posted Entries'), ('draft', 'All Entries')],
                                         string="Entry Type", default='posted')
    report_type = fields.Selection([('detail', 'Details'), ('summary', 'Summary')], string="Report Type")

    def data_creation(self, group_name, priority, layer, groups_list, reverse):
        top_layer = {
            'group_name': group_name,
            'display_debit_credit': self.display_debit_credit,
            'start_date': self.from_date,
            'end_date': self.to_date,
            'debit': 0,
            'credit': 0,
            'balance': 0,
            'layer': layer,
            'priority': priority,
            'report_type': self.report_type
        }

        journal_state = ['posted'] if self.entry_post_status == 'posted' else ['draft', 'posted']

        for ac_type in groups_list:
            priority += 1
            group_layer = {
                'group_name': ac_type,
                'display_debit_credit': self.display_debit_credit,
                'start_date': self.from_date,
                'end_date': self.to_date,
                'debit': 0,
                'credit': 0,
                'balance': 0,
                'layer': layer + 1,
                'priority': priority,
                'report_type': self.report_type
            }

            # Find the account type key from selection label
            account_type_key = False
            for key, label in self.env['account.account']._fields['account_type'].selection:
                if label == ac_type:
                    account_type_key = key
                    break
                    
            if not account_type_key:
                continue

            # Use 'account_type' field and company_ids for Odoo 18
            all_account = self.env['account.account'].search([
                ('account_type', '=', account_type_key),
                ('company_ids', 'in', self.env.companies.ids)
            ])

            for account_id in all_account:
                priority += 1
                account_total_db = 0
                account_total_cr = 0
                domain = [
                    ('account_id', '=', account_id.id),
                    ('company_id', 'in', self.env.companies.ids),
                    ('move_id.state', 'in', journal_state)
                ]
                if self.to_date:
                    domain.append(('date', '<=', self.to_date))

                result = self.env['account.move.line'].read_group(domain, ['debit:sum', 'credit:sum'], [])
                if result:
                    account_total_db = result[0].get('debit', 0.0) or 0.0
                    account_total_cr = result[0].get('credit', 0.0) or 0.0


                balance = account_total_db - account_total_cr
                if reverse:
                    balance *= -1

                account_layer = {
                    'account_id': account_id.id,
                    'display_debit_credit': self.display_debit_credit,
                    'start_date': self.from_date,
                    'end_date': self.to_date,
                    'debit': account_total_db,
                    'credit': account_total_cr,
                    'balance': balance,
                    'layer': layer + 2,
                    'priority': priority,
                    'report_type': self.report_type
                }
                if balance != 0:
                    self.env['normal.balance.sheet.report.data.meta'].create(account_layer)

                group_layer['debit'] += account_total_db
                group_layer['credit'] += account_total_cr

            balance = group_layer['debit'] - group_layer['credit']
            if reverse:
                balance *= -1

            if balance != 0:
                group_layer['balance'] = balance
                self.env['normal.balance.sheet.report.data.meta'].create(group_layer)

            top_layer['debit'] += group_layer['debit']
            top_layer['credit'] += group_layer['credit']

        balance = top_layer['debit'] - top_layer['credit']
        if reverse:
            balance *= -1

        if balance != 0:
            top_layer['balance'] = balance
            self.env['normal.balance.sheet.report.data.meta'].create(top_layer)

        return [priority, top_layer['debit'], top_layer['credit']]

    def done(self):
        # raise UserError(self.number_of_layer)
        self.env.cr.execute(""" TRUNCATE TABLE normal_balance_sheet_report_data_meta; """)

        assets_group = ["Fixed Assets", "Non-current Assets", "Bank and Cash", "Credit Card", "Current Assets",
                        "Receivable", "Prepayments"]
        liabilities_group = ["Current Liabilities", "Payable", "Non-current Liabilities"]
        owners_equity_group = ["Equity", "Current Year Earnings"]

        result1 = self.data_creation('Assets', 0, 1, assets_group, False)
        result2 = self.data_creation('Liabilities', result1[0] + 2, 2, liabilities_group, True)
        result3 = self.data_creation('Owners Equity', result2[0] + 1, 2, owners_equity_group, True)

        profit_loss = self.get_profit_loss()
        profit_loss_values = {
            'group_name': "Profit and Loss",
            'display_debit_credit': self.display_debit_credit,
            'start_date': self.from_date,
            'end_date': self.to_date,
            'debit': 0,
            'credit': abs(profit_loss),
            'balance': profit_loss,
            'layer': 2,
            'priority': result3[0] + 1,
            'report_type': self.report_type
        }
        self.env['normal.balance.sheet.report.data.meta'].create(profit_loss_values)

        top_layer = {
            'group_name': "Liabilities and Owner's Equity with Profit",
            'display_debit_credit': self.display_debit_credit,
            'start_date': self.from_date,
            'end_date': self.to_date,
            'debit': result2[1] + result3[1],
            'credit': result2[2] + result3[2] + profit_loss,
            'balance': (result2[2] + result3[2] + profit_loss) - (result2[1] + result3[1]),
            'layer': 1,
            'priority': result1[0] + 1,
            'report_type': self.report_type
        }
        balance = top_layer['credit'] - top_layer['debit']
        if balance != 0:
            top_layer['balance'] = balance
            self.env['normal.balance.sheet.report.data.meta'].create(top_layer)

        docids = self.env['normal.balance.sheet.report.data.meta'].search([])
        if len(docids) > 0:
            return self.env.ref('dsl_balance_sheet_normal.report_normal_balance_sheet_report').report_action(
                docids)
        else:
            raise UserError("No Record Found")

    def get_profit_loss(self):
        journal_state = ['posted'] if self.entry_post_status == 'posted' else ['draft', 'posted']
        total_inc = total_cor = total_exp = 0

        account_types = ['Income', 'Other Income', 'Cost of Revenue', 'Expenses', 'Depreciation']

        for type_name in account_types:
            account_type_key = False
            for key, label in self.env['account.account']._fields['account_type'].selection:
                if label == type_name:
                    account_type_key = key
                    break
                    
            if not account_type_key:
                continue

            account_ids = self.env['account.account'].search([
                ('account_type', '=', account_type_key),
                ('company_ids', 'in', self.env.companies.ids)
            ]).ids

            domain = [
                ('account_id', 'in', account_ids),
                ('company_id', 'in', self.env.companies.ids),
                ('move_id.state', 'in', journal_state)
            ]
            if self.to_date:
                domain.append(('date', '<=', self.to_date))

            result = self.env['account.move.line'].read_group(domain, ['debit:sum', 'credit:sum'], [])
            sum_debit = result[0].get('debit', 0.0) or 0.0 if result else 0.0
            sum_credit = result[0].get('credit', 0.0) or 0.0 if result else 0.0

            if type_name in ['Income', 'Other Income']:
                total_inc += sum_credit - sum_debit
            elif type_name == 'Cost of Revenue':
                total_cor += sum_debit - sum_credit
            else:  # Expenses & Depreciation
                total_exp += sum_debit - sum_credit

        gross_profit = total_inc - total_cor
        net_profit = gross_profit - total_exp
        return net_profit

    def close(self):
        pass