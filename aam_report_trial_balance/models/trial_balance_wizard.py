from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class AAMReportTrialBalanceWizard(models.TransientModel):
    _name = 'aam.report.trial.balance.wizard'

    from_date = fields.Date('Start Date')
    to_date = fields.Date('End Date')

    report_type = fields.Selection([('normal', 'Normal'), ('group', 'Group'), ('category', 'Category')],
                                   string="Report Type", default='normal')
    account_ids = fields.Many2many('account.account', string="Accounts")
    group_ids = fields.Many2many('account.group', string="Account Groups")
    report_style = fields.Selection([('detail', 'Details'), ('summary', 'Summary')], string="Reporting Style",
                                    default='detail')

    display_debit_credit = fields.Boolean("Display Debit/Credit", default=True)
    entry_post_status = fields.Selection([('posted', 'Posted Entries'), ('all', 'All Entries')], string="Entry Type",
                                         default='posted')

    def data_creation(self, all_account, layer, journal_domain):
        group_total_db = group_total_cr = 0
        for account_id in all_account:
            domain = journal_domain + [('account_id', '=', account_id.id)]
            result = self.env['account.move.line'].read_group(domain, ['debit:sum', 'credit:sum'], [])
            total_debit = result[0].get('debit', 0.0) or 0.0 if result else 0.0
            total_credit = result[0].get('credit', 0.0) or 0.0 if result else 0.0
            balance = total_debit - total_credit
            group_total_db += total_debit
            group_total_cr += total_credit
            if balance != 0 and self.report_style == 'detail':
                account_values = {
                    'account_name': f"[{account_id.code or ''}] {account_id.name or ''}",
                    'layer': layer,
                    'balance': balance,
                    'debit': total_debit,
                    'credit': total_credit,
                    'display_debit_credit': self.display_debit_credit,
                    'report_type': self.report_type,
                    'report_style': self.report_style,
                    'start_date': self.from_date,
                    'end_date': self.to_date,
                }
                self.env['aam.report.trial.balance'].create(account_values)

        return group_total_db, group_total_cr

    def print_report(self):
        # Clear previous report data safely
        self.env.cr.execute(f"TRUNCATE TABLE {self.env['aam.report.trial.balance']._table} CASCADE;")

        company_id = self.env.company
        journal_domain = [('company_id', '=', company_id.id)]
        if self.from_date:
            journal_domain.append(('date', '>=', self.from_date))
        if self.to_date:
            journal_domain.append(('date', '<=', self.to_date))
        if self.entry_post_status == 'posted':
            journal_domain.append(('move_id.state', '=', 'posted'))
        elif self.entry_post_status == 'all':
            journal_domain.append(('move_id.state', 'in', ['posted', 'draft']))

        # Helper: fetch accounts for multi-company
        def fetch_accounts(domain_extra=None):
            domain = [('company_ids', 'in', company_id.id)]
            if domain_extra:
                domain += domain_extra
            return self.env['account.account'].search(domain)

        # Normal report
        if self.report_type == 'normal':
            all_account = self.account_ids or fetch_accounts()
            self.data_creation(all_account, layer=1, journal_domain=journal_domain)

        # Group report
        elif self.report_type == 'group':
            layer = 1
            groups = self.group_ids or self.env['account.group'].search([])
            for group in groups:
                all_account = fetch_accounts([('group_id', '=', group.id)])
                group_debit, group_credit = self.data_creation(all_account, layer + 1, journal_domain)
                balance = group_debit - group_credit
                if group_debit != 0 or group_credit != 0:
                    group_values = {
                        'group_name': group.name,
                        'layer': layer,
                        'balance': balance,
                        'debit': group_debit,
                        'credit': group_credit,
                        'display_debit_credit': self.display_debit_credit,
                        'report_type': self.report_type,
                        'report_style': self.report_style,
                        'start_date': self.from_date,
                        'end_date': self.to_date,
                    }
                    layer += 2
                    self.env['aam.report.trial.balance'].create(group_values)

        # Category report
        elif self.report_type == 'category':
            layer = 1
            account_types = self.env['account.account']._fields['account_type'].selection
            for type_key, type_label in account_types:
                all_account = fetch_accounts([('account_type', '=', type_key)])
                group_debit, group_credit = self.data_creation(all_account, layer + 1, journal_domain)
                balance = group_debit - group_credit
                if group_debit != 0 or group_credit != 0:
                    group_values = {
                        'group_name': type_label,
                        'layer': layer,
                        'balance': balance,
                        'debit': group_debit,
                        'credit': group_credit,
                        'display_debit_credit': self.display_debit_credit,
                        'report_type': self.report_type,
                        'report_style': self.report_style,
                        'start_date': self.from_date,
                        'end_date': self.to_date,
                    }
                    layer += 2
                    self.env['aam.report.trial.balance'].create(group_values)

        # Return report
        docids = self.env['aam.report.trial.balance'].search([])
        if docids:
            return self.env.ref('aam_report_trial_balance.aam_report_trial_balance').report_action(docids)
        else:
            raise UserError("No Record Found")       
