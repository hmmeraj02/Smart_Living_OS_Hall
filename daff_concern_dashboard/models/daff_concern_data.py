import calendar
import logging
import re
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import formatLang

_logger = logging.getLogger(__name__)

CREDIT_NORMAL_TYPES = (
    'liability_payable',
    'liability_credit_card',
    'liability_current',
    'liability_non_current',
    'equity',
    'equity_unaffected',
    'income',
    'income_other',
)

ASSET_ACCOUNT_TYPES = (
    'asset_cash',
    'asset_bank',
    'asset_receivable',
    'asset_current',
    'asset_non_current',
    'asset_fixed',
    'asset_prepayments',
)

LIABILITY_ACCOUNT_TYPES = (
    'liability_payable',
    'liability_credit_card',
    'liability_current',
    'liability_non_current',
)


def _clean_to_float(value):
    if not value:
        return 0.0
    val_str = str(value).replace(',', '').strip()
    val_str = re.sub(r'[^\d.-]', '', val_str)
    try:
        return float(val_str)
    except (ValueError, TypeError):
        return 0.0


class ConcernData(models.Model):
    _name = "concern.data"
    _description = "Concern Data"
    _rec_name = "year"
    _order = "date desc, id desc"

    # =====================
    # META
    # =====================
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
    date_from = fields.Date(string="Start Date")
    date_to = fields.Date(string="End Date")
    year = fields.Char(string="Year", required=True)
    active = fields.Boolean(default=True)

    # =====================
    # TABLE 1 FIELDS
    # =====================
    leadership_role = fields.Char("Leadership Role")
    corporate_coordinator = fields.Char("Corporate Coordinator")
    business_dev_coordinator = fields.Char("Business Development Coordinator")
    accounts_support = fields.Char("Accounts Support")
    hr_support = fields.Char("HR Support")
    social_media_support = fields.Char("Social Media Support")
    website_lookafter = fields.Char("Website Lookafter")
    wiki_maintain = fields.Char("Wiki Maintain")
    data_backup = fields.Char("Data Backup")
    compliance_visit = fields.Integer("No. of Compliance Visit")
    yearly_audit_status = fields.Char("Yearly Audit Status")
    total_students = fields.Char("Total No of Students")
    total_employees = fields.Char("Total No of Employees")
    meeting_held = fields.Char("Meetings Held This Month")
    meeting_decision = fields.Char("Total Decision from Meeting")

    # =====================
    # TABLE 2 FIELDS
    # =====================
    first_tier_leader = fields.Char("1st Tier Leader")
    second_tier_leader = fields.Char("2nd Tier Leader")
    third_tier_leader = fields.Char("3rd Tier Leader")
    organizational_sop = fields.Char("Organizational SOP")
    report_submission = fields.Char("Report Submission Responsibilities")
    website_link = fields.Char("Website Link")
    fb_page = fields.Char("Facebook Page")
    wiki_link = fields.Char("Wiki Link")
    erp_link = fields.Char("ERP / SmartEdu Link")
    compliance_remarks = fields.Text("Compliance Cell Remarks")
    concern_head_remarks = fields.Text("Concern Head Remarks")
    total_lead = fields.Char("Total Lead / Inquiry")
    total_sales = fields.Char("Total Admission / Sales")
    decision_implemented = fields.Char("Decision Implemented")

    # =====================
    # TABLE 3A - Closing Balance
    # =====================
    closing_balance = fields.Char("Closing Bank & Cash Balance")

    # =====================
    # TABLE 3B - Invoice & Collection
    # =====================
    total_invoice = fields.Char("Total Invoice Amount")
    invoice_collection = fields.Char("Invoice Collection")
    current_due_invoice = fields.Char("Current Due (Invoice)")
    due_collection = fields.Char("Due Collection")
    total_collection = fields.Char("Total Collection")

    # =====================
    # TABLE 3C - Payment & Payable
    # =====================
    total_bill = fields.Char("Total Bill Amount")
    bill_payment = fields.Char("Bill Payment")
    current_due_bill = fields.Char("Current Due (Payment)")
    due_payment = fields.Char("Due Payment")
    total_payment = fields.Char("Total Payment")

    # =====================
    # TABLE 3D - Monthly Overview
    # =====================
    monthly_income_target = fields.Char("Income Target")
    monthly_actual_income = fields.Char("Income Actual")
    monthly_income_percentage = fields.Char("Income Percentage")
    monthly_expense_target = fields.Char("Expense Target")
    monthly_actual_expense = fields.Char("Expense Actual")
    monthly_expense_percentage = fields.Char("Expense Percentage")
    monthly_net_profit_loss = fields.Char("Profit Loss Target")
    monthly_actual_net_profit_loss = fields.Char("Profit Loss Actual")
    monthly_net_profit_loss_percentage = fields.Char("Profit Loss Percentage")
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    # =====================
    # TABLE 3E - Finance Summary
    # =====================
    total_asset = fields.Char("Total Asset")
    total_liability = fields.Char("Total Liability")
    total_equity = fields.Char("Total Equity")
    receivable = fields.Char("Receivable")
    payables = fields.Char("Payables")
    loan_balance = fields.Char("Loan Balance")
    stock_balance = fields.Char("Stock Balance")
    total_pf = fields.Char("Total PF Amount of Employees")
    pf_reserve = fields.Char("PF Reserve Fund/Bank Balance")

    # =====================
    # TABLE 3F - Other Payments / Liabilities
    # =====================
    office_rent = fields.Char("Office Rent")
    office_rent_due = fields.Char("Office Rent Due")
    common_fund_payment = fields.Char("Common Fund Payment")
    common_fund_due = fields.Char("Common Fund Due")
    remuneration_payment = fields.Char("Remuneration Payment")
    remuneration_due = fields.Char("Remuneration Due")
    tax_vat_payment = fields.Char("Tax & VAT Payment")
    tax_vat_payable = fields.Char("Tax & VAT Payable")
    gf_reserve = fields.Char("G.F Reserve Fund/Bank Balance")
    advance_employee_loan = fields.Char("Advance / Employee Loan")

    # =====================
    # FORMATTING HELPER
    # =====================
    def _format_currency(self, amount):
        if amount is None:
            return "N/A"
        return formatLang(
            self.env,
            amount,
            currency_obj=self.env.company.currency_id
        )

    # =====================
    # BUDGET SUMMARY (TABLE 3D & GRAPH)
    # =====================
    def _get_budget_summary(self, budget_type='income', date_from=False, date_to=False):
        """
        Returns (planned_amount, practical_amount, percentage_str) for a budget type
        from non-cancelled crossovered.budget.lines of the current company.
        """
        if 'crossovered.budget.lines' not in self.env:
            return 0.0, 0.0, "0.00%"

        try:
            with self.env.cr.savepoint():
                self.env.cr.execute(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'crossovered_budget_lines' AND column_name = 'type'"
                )
                if not self.env.cr.fetchone():
                    return 0.0, 0.0, "0.00%"

                BudgetLine = self.env['crossovered.budget.lines']
                domain = [
                    ('type', '=', budget_type),
                    ('crossovered_budget_state', '!=', 'cancel'),
                    ('company_id', '=', self.env.company.id),
                ]
                if date_from:
                    domain.append(('date_from', '>=', date_from))
                if date_to:
                    domain.append(('date_to', '<=', date_to))
                lines = BudgetLine.sudo().search(domain)

                planned = sum(lines.mapped('planned_amount'))
                actual = sum(lines.mapped('practical_amount'))
                percentage_v = (actual / planned * 100.0) if planned else 0.0
                percentage = f"{percentage_v:.2f}%"
                return planned, actual, percentage
        except Exception as e:
            _logger.warning("Error fetching budget summary: %s", e)
            return 0.0, 0.0, "0.00%"

    # =====================
    # TABLE 3A - Closing Bank & Cash Balance
    # =====================
    def _get_closing_bank_cash_balance(self, date_to=False):
        dt = fields.Date.to_date(date_to) if date_to else False
        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
            ('account_id.account_type', 'in', ('asset_cash', 'asset_bank')),
        ]
        if dt:
            domain.append(('date', '<=', dt))

        groups = self.env['account.move.line'].sudo()._read_group(
            domain=domain,
            groupby=[],
            aggregates=['balance:sum'],
        )
        total_balance = groups[0][0] or 0.0 if groups else 0.0
        return self._format_currency(total_balance)

    # =====================
    # TABLE 3B - Collection & Receivable Status (Float Helpers)
    # =====================
    def _get_total_invoice_val(self, date_from=False, date_to=False):
        domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
        ]
        if date_from:
            domain.append(('invoice_date', '>=', date_from))
        if date_to:
            domain.append(('invoice_date', '<=', date_to))

        groups = self.env['account.move'].sudo()._read_group(
            domain=domain,
            groupby=[],
            aggregates=['amount_total:sum'],
        )
        return groups[0][0] or 0.0 if groups else 0.0

    def _get_invoice_collection_val(self, date_from=False, date_to=False):
        start_date = fields.Date.to_date(date_from) if date_from else False
        end_date = fields.Date.to_date(date_to) if date_to else False

        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('move_id.move_type', '=', 'out_invoice'),
        ]
        if start_date:
            domain.append(('move_id.invoice_date', '>=', start_date))
        if end_date:
            domain.append(('move_id.invoice_date', '<=', end_date))

        invoice_lines = self.env['account.move.line'].sudo().search(domain)
        total_collected = 0.0
        for line in invoice_lines:
            for partial in line.matched_credit_ids:
                payment_date = partial.credit_move_id.date
                if start_date and payment_date < start_date:
                    continue
                if end_date and payment_date > end_date:
                    continue
                total_collected += partial.amount
        return total_collected

    def _get_total_collection_val(self, date_from=False, date_to=False):
        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False

        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
            ('account_id.account_type', 'in', ('asset_cash', 'asset_bank')),
            ('payment_id.payment_type', '=', 'inbound'),
            ('payment_id.partner_type', '=', 'customer'),
        ]
        if df:
            domain.append(('date', '>=', df))
        if dt:
            domain.append(('date', '<=', dt))

        groups = self.env['account.move.line'].sudo()._read_group(
            domain=domain,
            groupby=[],
            aggregates=['debit:sum'],
        )
        return groups[0][0] or 0.0 if groups else 0.0

    # =====================
    # TABLE 3C - Payment & Payable Status (Float Helpers)
    # =====================
    def _get_total_bill_val(self, date_from=False, date_to=False):
        domain = [
            ('move_type', '=', 'in_invoice'),
            ('state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
        ]
        if date_from:
            domain.append(('invoice_date', '>=', date_from))
        if date_to:
            domain.append(('invoice_date', '<=', date_to))

        groups = self.env['account.move'].sudo()._read_group(
            domain=domain,
            groupby=[],
            aggregates=['amount_total:sum'],
        )
        return groups[0][0] or 0.0 if groups else 0.0

    def _get_bill_payment_val(self, date_from=False, date_to=False):
        """
        Returns total payments applied within the selected period against
        vendor bills created in the selected period.
        """
        start_date = fields.Date.to_date(date_from) if date_from else False
        end_date = fields.Date.to_date(date_to) if date_to else False

        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
            ('account_id.account_type', '=', 'liability_payable'),
            ('move_id.move_type', '=', 'in_invoice'),
        ]
        if start_date:
            domain.append(('move_id.invoice_date', '>=', start_date))
        if end_date:
            domain.append(('move_id.invoice_date', '<=', end_date))

        bill_lines = self.env['account.move.line'].sudo().search(domain)
        total_paid = 0.0
        for line in bill_lines:
            for partial in line.matched_debit_ids:
                payment_date = partial.debit_move_id.date
                if start_date and payment_date < start_date:
                    continue
                if end_date and payment_date > end_date:
                    continue
                total_paid += partial.amount
        return total_paid

    def _get_total_payment_val(self, date_from=False, date_to=False):
        """
        Returns total outbound cash/bank payments made to suppliers within the period.
        """
        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False

        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
            ('account_id.account_type', 'in', ('asset_cash', 'asset_bank')),
            ('payment_id.payment_type', '=', 'outbound'),
            ('payment_id.partner_type', '=', 'supplier'),
        ]
        if df:
            domain.append(('date', '>=', df))
        if dt:
            domain.append(('date', '<=', dt))

        groups = self.env['account.move.line'].sudo()._read_group(
            domain=domain,
            groupby=[],
            aggregates=['credit:sum'],
        )
        return groups[0][0] or 0.0 if groups else 0.0

    # =====================
    # ACCOUNT BALANCE AGGREGATION HELPER
    # =====================
    def _get_account_balances(self, date_from=False, date_to=False, account_ids=None):
        """
        Single SQL GROUP BY query returning {account_record: raw_balance (debit - credit)}.
        """
        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False

        domain = [
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.env.company.id),
        ]
        if df:
            domain.append(('date', '>=', df))
        if dt:
            domain.append(('date', '<=', dt))
        if account_ids is not None:
            if not account_ids:
                return {}
            domain.append(('account_id', 'in', list(account_ids)))

        groups = self.env['account.move.line'].sudo()._read_group(
            domain=domain,
            groupby=['account_id'],
            aggregates=['balance:sum'],
        )
        return {account: (balance or 0.0) for account, balance in groups}

    @staticmethod
    def _natural_account_sum(balance_by_account, accounts):
        """
        Sums configured accounts using their natural accounting sign:
        - Asset / Expense accounts: debit - credit (balance)
        - Liability / Equity / Income accounts: credit - debit (-balance)
        Returns None if no accounts are configured.
        """
        if not accounts:
            return None
        total = 0.0
        for acc in accounts:
            bal = balance_by_account.get(acc, 0.0)
            if acc.account_type in CREDIT_NORMAL_TYPES:
                total += -bal
            else:
                total += bal
        return total

    # =====================
    # TABLE 3E - Finance Summary (Cumulative up to date_to)
    # =====================
    def _get_table3e_data(self, date_to=False, cache_vals=None, raw_vals=None):
        balance_by_account = self._get_account_balances(date_to=date_to)
        settings = self.env['daff.dashboard.config'].sudo().get_singleton()

        total_asset = sum(
            bal for acc, bal in balance_by_account.items()
            if acc.account_type in ASSET_ACCOUNT_TYPES
        )
        total_liability = sum(
            -bal for acc, bal in balance_by_account.items()
            if acc.account_type in LIABILITY_ACCOUNT_TYPES
        )
        total_equity = sum(
            -bal for acc, bal in balance_by_account.items()
            if acc.account_type in ('equity', 'equity_unaffected')
        )
        receivable = sum(
            bal for acc, bal in balance_by_account.items()
            if acc.account_type == 'asset_receivable'
        )
        payables = sum(
            -bal for acc, bal in balance_by_account.items()
            if acc.account_type == 'liability_payable'
        )

        if raw_vals is not None:
            raw_vals.update({
                'total_asset': float(total_asset),
                'total_liability': float(total_liability),
                'total_equity': float(total_equity),
                'receivable': float(receivable),
                'payables': float(payables),
            })

        loan_balance = self._natural_account_sum(balance_by_account, settings.loan_balance_account_ids)
        stock_balance = self._natural_account_sum(balance_by_account, settings.stock_balance_account_ids)
        total_pf = self._natural_account_sum(balance_by_account, settings.total_pf_account_ids)
        pf_reserve = self._natural_account_sum(balance_by_account, settings.pf_reserve_account_ids)

        fmt = self._format_currency
        formatted = {
            'total_asset': fmt(total_asset),
            'total_liability': fmt(total_liability),
            'total_equity': fmt(total_equity),
            'receivable': fmt(receivable),
            'payables': fmt(payables),
            'loan_balance': fmt(loan_balance),
            'stock_balance': fmt(stock_balance),
            'total_pf': fmt(total_pf),
            'pf_reserve': fmt(pf_reserve),
        }
        if cache_vals is not None:
            cache_vals.update(formatted)

        return [
            {"heading": "Total Asset", "name": formatted['total_asset']},
            {"heading": "Total Liability", "name": formatted['total_liability']},
            {"heading": "Total Equity", "name": formatted['total_equity']},
            {"heading": "Receivable", "name": formatted['receivable']},
            {"heading": "Payables", "name": formatted['payables']},
            {"heading": "Loan (IF) Balance", "name": formatted['loan_balance']},
            {"heading": "Stock Balance", "name": formatted['stock_balance']},
            {"heading": "Total PF Amount of Current employees", "name": formatted['total_pf']},
            {"heading": "P.F Reserve Fund/Bank balance", "name": formatted['pf_reserve']},
        ]

    # =====================
    # TABLE 3F - Other Payments / Liabilities
    # =====================
    def _get_table3f_data(self, date_from=False, date_to=False, cache_vals=None):
        settings = self.env['daff.dashboard.config'].sudo().get_singleton()

        range_accounts = (
            settings.office_rent_account_ids
            | settings.common_fund_payment_account_ids
            | settings.remuneration_payment_account_ids
            | settings.tax_vat_payment_account_ids
        )
        cum_accounts = (
            settings.office_rent_due_account_ids
            | settings.common_fund_due_account_ids
            | settings.remuneration_due_account_ids
            | settings.tax_vat_payable_account_ids
            | settings.gf_reserve_account_ids
            | settings.advance_employee_loan_account_ids
        )

        bal_range = self._get_account_balances(
            date_from=date_from, date_to=date_to, account_ids=range_accounts.ids
        )
        bal_cum = self._get_account_balances(
            date_to=date_to, account_ids=cum_accounts.ids
        )

        office_rent = self._natural_account_sum(bal_range, settings.office_rent_account_ids)
        common_fund_payment = self._natural_account_sum(bal_range, settings.common_fund_payment_account_ids)
        remuneration_payment = self._natural_account_sum(bal_range, settings.remuneration_payment_account_ids)
        tax_vat_payment = self._natural_account_sum(bal_range, settings.tax_vat_payment_account_ids)

        office_rent_due = self._natural_account_sum(bal_cum, settings.office_rent_due_account_ids)
        common_fund_due = self._natural_account_sum(bal_cum, settings.common_fund_due_account_ids)
        remuneration_due = self._natural_account_sum(bal_cum, settings.remuneration_due_account_ids)
        tax_vat_payable = self._natural_account_sum(bal_cum, settings.tax_vat_payable_account_ids)
        gf_reserve = self._natural_account_sum(bal_cum, settings.gf_reserve_account_ids)
        advance_employee_loan = self._natural_account_sum(bal_cum, settings.advance_employee_loan_account_ids)

        fmt = self._format_currency
        formatted = {
            'office_rent': fmt(office_rent),
            'office_rent_due': fmt(office_rent_due),
            'common_fund_payment': fmt(common_fund_payment),
            'common_fund_due': fmt(common_fund_due),
            'remuneration_payment': fmt(remuneration_payment),
            'remuneration_due': fmt(remuneration_due),
            'tax_vat_payment': fmt(tax_vat_payment),
            'tax_vat_payable': fmt(tax_vat_payable),
            'gf_reserve': fmt(gf_reserve),
            'advance_employee_loan': fmt(advance_employee_loan),
        }
        if cache_vals is not None:
            cache_vals.update(formatted)

        return [
            {"heading": "Office Rent", "name": formatted['office_rent']},
            {"heading": "Office Rent Due", "name": formatted['office_rent_due']},
            {"heading": "Common Fund Payment", "name": formatted['common_fund_payment']},
            {"heading": "Common Fund Due", "name": formatted['common_fund_due']},
            {"heading": "Remuneration Payment", "name": formatted['remuneration_payment']},
            {"heading": "Remuneration Due Balance", "name": formatted['remuneration_due']},
            {"heading": "Tax & VAT Payment", "name": formatted['tax_vat_payment']},
            {"heading": "Tax & VAT Payable", "name": formatted['tax_vat_payable']},
            {"heading": "G.F Reserve Fund/Bank Balance", "name": formatted['gf_reserve']},
            {"heading": "Advance Payment / Personal Employees Loan", "name": formatted['advance_employee_loan']},
        ]

    # =====================
    # MONTHLY GRAPH DATA (LIGHTWEIGHT & LIVE)
    # =====================
    def _build_monthly_graph_data(self, date_from=False, date_to=False):
        monthly_graph_data = []
        today = fields.Date.context_today(self)
        df = fields.Date.to_date(date_from) if date_from else today
        dt = fields.Date.to_date(date_to) if date_to else today

        if not df or not dt or df > dt:
            return monthly_graph_data

        current = df.replace(day=1)
        while current <= dt:
            month_start = current
            last_day = calendar.monthrange(current.year, current.month)[1]
            month_end = current.replace(day=last_day)

            actual_start = max(df, month_start)
            actual_end = min(dt, month_end)

            inc_target, m_income_actual, _ = self._get_budget_summary('income', actual_start, actual_end)
            exp_target, m_expense_actual, _ = self._get_budget_summary('expense', actual_start, actual_end)
            pnl_target, m_pnl_actual, _ = self._get_budget_summary('profit_loss', actual_start, actual_end)

            monthly_graph_data.append({
                "month": current.strftime('%b %Y'),
                "Income": {
                    "target": float(inc_target),
                    "actual": float(m_income_actual),
                },
                "Expense": {
                    "target": float(exp_target),
                    "actual": float(m_expense_actual),
                },
                "Net Profit/Loss": {
                    "target": float(pnl_target),
                    "actual": float(m_pnl_actual),
                },
            })
            current += relativedelta(months=1)

        return monthly_graph_data

    @api.model
    def get_graph_data(self, date_from=False, date_to=False):
        """
        Lightweight RPC endpoint for updating the Growth Graph modal without
        recomputing all dashboard accounting tables.
        """
        return {
            "monthly_overview_graph_data": self._build_monthly_graph_data(date_from, date_to),
            "currency_symbol": self.env.company.currency_id.symbol or "",
        }

    # =====================
    # MAIN DASHBOARD RPC
    # =====================
    @api.model
    def get_message(self, date_from=False, date_to=False):
        domain = [("active", "=", True)]
        if date_from:
            domain.append(("date", ">=", date_from))
        if date_to:
            domain.append(("date", "<=", date_to))

        record = self.env["concern.data"].sudo().search(
            domain, order="date desc, id desc", limit=1
        )

        msg = "No active data found for selected period"
        if record:
            msg = f"Dashboard Data for Year {record.year}"

        # Optional daff.compliance integration
        total_compliance_count = 0
        remarks_list = []
        has_compliance_module = 'daff.compliance' in self.env
        if has_compliance_module:
            try:
                with self.env.cr.savepoint():
                    Compliance = self.env['daff.compliance']
                    self.env.cr.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'daff_compliance' AND column_name IN ('date', 'date_from')"
                    )
                    existing_cols = [r[0] for r in self.env.cr.fetchall()]
                    date_field = (
                        'date' if ('date' in existing_cols and 'date' in Compliance._fields)
                        else ('date_from' if ('date_from' in existing_cols and 'date_from' in Compliance._fields) else None)
                    )
                    domain_comp = []
                    if date_field:
                        if date_from:
                            domain_comp.append((date_field, '>=', date_from))
                        if date_to:
                            domain_comp.append((date_field, '<=', date_to))

                    total_compliance_count = Compliance.sudo().search_count(domain_comp)
                    compliances = Compliance.sudo().search(domain_comp, order="create_date asc")
                    for comp in compliances:
                        if getattr(comp, 'remark', False):
                            creation_date = comp.create_date.strftime('%d-%m-%Y') if comp.create_date else ''
                            remarks_list.append(f"{creation_date}|{comp.remark}")
            except Exception as e:
                _logger.warning("Error fetching daff.compliance data: %s", e)

        cache_vals = {}
        compliance_visit_val = total_compliance_count if has_compliance_module else (record.compliance_visit if record else 0)
        auto_compliance_remarks = "\n".join(remarks_list)
        if record:
            if has_compliance_module:
                cache_vals['compliance_visit'] = compliance_visit_val
                if auto_compliance_remarks:
                    cache_vals['compliance_remarks'] = auto_compliance_remarks

        # TABLE 1 DATA
        table1_data = []
        if record:
            table1_data = [
                {"heading": "Leadership Role", "name": record.leadership_role},
                {"heading": "Corporate Coordinator", "name": record.corporate_coordinator},
                {"heading": "Business Development Coordinator", "name": record.business_dev_coordinator},
                {"heading": "Accounts Support", "name": record.accounts_support},
                {"heading": "HR Support", "name": record.hr_support},
                {"heading": "Social Media Support", "name": record.social_media_support},
                {"heading": "Website Lookafter", "name": record.website_lookafter},
                {"heading": "Wiki Maintain", "name": record.wiki_maintain},
                {"heading": "Data Backup", "name": record.data_backup},
                {"heading": "No. of Compliance Visit", "name": compliance_visit_val},
                {"heading": "Yearly Audit Status", "name": record.yearly_audit_status},
                {"heading": "Total No of Students", "name": record.total_students},
                {"heading": "Total No of Employees", "name": record.total_employees},
                {"heading": "Meetings Held This Month", "name": record.meeting_held},
                {"heading": "Total Decision from Meeting", "name": record.meeting_decision},
            ]

        # TABLE 2 DATA
        table2_data = None
        if record:
            effective_compliance_remarks = auto_compliance_remarks or record.compliance_remarks or ""
            table2_data = {
                "first_tier_leader": record.first_tier_leader,
                "second_tier_leader": record.second_tier_leader,
                "third_tier_leader": record.third_tier_leader,
                "organizational_sop": record.organizational_sop,
                "report_submission": record.report_submission,
                "website_link": record.website_link,
                "fb_page": record.fb_page,
                "wiki_link": record.wiki_link,
                "erp_link": record.erp_link,
                "compliance_remarks": effective_compliance_remarks,
                "concern_head_remarks": record.concern_head_remarks or "",
                "total_lead": record.total_lead,
                "total_sales": record.total_sales,
                "decision_implemented": record.decision_implemented,
            }

        # TABLE 3A - Closing Bank & Cash Balance
        closing_balance = self._get_closing_bank_cash_balance(date_to=date_to)
        cache_vals['closing_balance'] = closing_balance
        table3a_data = [{
            "heading": "Closing Bank & Cash Balance",
            "name": closing_balance,
        }]

        # TABLE 3B - Collection & Receivable Status (computed once, no redundant queries)
        total_invoice_val = self._get_total_invoice_val(date_from, date_to)
        invoice_collection_val = self._get_invoice_collection_val(date_from, date_to)
        current_due_val = total_invoice_val - invoice_collection_val
        total_collection_val = self._get_total_collection_val(date_from, date_to)
        due_collection_val = total_collection_val - invoice_collection_val

        fmt = self._format_currency
        total_invoice_str = fmt(total_invoice_val)
        invoice_collection_str = fmt(invoice_collection_val)
        current_due_str = fmt(current_due_val)
        due_collection_str = fmt(due_collection_val)
        total_collection_str = fmt(total_collection_val)

        cache_vals.update({
            'total_invoice': total_invoice_str,
            'invoice_collection': invoice_collection_str,
            'current_due_invoice': current_due_str,
            'due_collection': due_collection_str,
            'total_collection': total_collection_str,
        })
        table3b_data = [{
            "data1": total_invoice_str,
            "data2": invoice_collection_str,
            "data3": current_due_str,
            "data4": due_collection_str,
            "data5": total_collection_str,
        }]

        # TABLE 3C - Payment & Payable Status (computed once, accurate outbound payments)
        total_bill_val = self._get_total_bill_val(date_from, date_to)
        bill_payment_val = self._get_bill_payment_val(date_from, date_to)
        current_due_bill_val = total_bill_val - bill_payment_val
        total_payment_val = self._get_total_payment_val(date_from, date_to)
        due_payment_val = total_payment_val - bill_payment_val

        total_bill_str = fmt(total_bill_val)
        bill_payment_str = fmt(bill_payment_val)
        current_due_bill_str = fmt(current_due_bill_val)
        due_payment_str = fmt(due_payment_val)
        total_payment_str = fmt(total_payment_val)

        cache_vals.update({
            'total_bill': total_bill_str,
            'bill_payment': bill_payment_str,
            'current_due_bill': current_due_bill_str,
            'due_payment': due_payment_str,
            'total_payment': total_payment_str,
        })
        table3c_data = [{
            "data1": total_bill_str,
            "data2": bill_payment_str,
            "data3": current_due_bill_str,
            "data4": due_payment_str,
            "data5": total_payment_str,
        }]

        # TABLE 3D - Monthly Overview (Budget vs Actual)
        income_target, income_actual, income_percentage = self._get_budget_summary('income', date_from, date_to)
        expense_target, expense_actual, expense_percentage = self._get_budget_summary('expense', date_from, date_to)
        profitnloss_target, profitnloss_actual, profitnloss_percentage = self._get_budget_summary('profit_loss', date_from, date_to)

        cache_vals.update({
            'monthly_income_target': fmt(income_target),
            'monthly_actual_income': fmt(income_actual),
            'monthly_income_percentage': income_percentage,
            'monthly_expense_target': fmt(expense_target),
            'monthly_actual_expense': fmt(expense_actual),
            'monthly_expense_percentage': expense_percentage,
            'monthly_net_profit_loss': fmt(profitnloss_target),
            'monthly_actual_net_profit_loss': fmt(profitnloss_actual),
            'monthly_net_profit_loss_percentage': profitnloss_percentage,
        })

        table3d_data = [
            {
                "heading": "Income",
                "data1": fmt(income_target),
                "data2": fmt(income_actual),
                "data3": income_percentage,
                "is_alert": income_actual < 0,
            },
            {
                "heading": "Expense",
                "data1": fmt(expense_target),
                "data2": fmt(expense_actual),
                "data3": expense_percentage,
                "is_alert": bool(expense_target > 0 and abs(expense_actual) > expense_target),
            },
            {
                "heading": "Net Profit/Loss",
                "data1": fmt(profitnloss_target),
                "data2": fmt(profitnloss_actual),
                "data3": profitnloss_percentage,
                "is_alert": profitnloss_actual < 0,
            },
        ]

        # TABLE 3E & 3F - Always computed from accounting (even if no concern.data record exists)
        raw_3e = {}
        table3e_data = self._get_table3e_data(date_to=date_to, cache_vals=cache_vals, raw_vals=raw_3e)
        table3f_data = self._get_table3f_data(date_from=date_from, date_to=date_to, cache_vals=cache_vals)

        # Single batched cache write ONLY if a matching concern.data record exists and values changed
        if record:
            changed_vals = {
                k: v for k, v in cache_vals.items()
                if record[k] != v
            }
            if changed_vals:
                record.sudo().write(changed_vals)

        # MONTHLY GRAPH DATA (uses live budget figures, never overwrites period totals)
        df_val = date_from or (record.date_from or record.date if record else fields.Date.context_today(self))
        dt_val = date_to or (record.date_to or record.date if record else fields.Date.context_today(self))
        monthly_graph_data = self._build_monthly_graph_data(df_val, dt_val)

        company = self.env.company
        company_address = ", ".join(filter(None, [
            company.street,
            company.street2,
            company.city,
            company.state_id.name,
            company.zip,
            company.country_id.name,
        ]))

        return {
            "message": msg,
            "date_from": date_from,
            "date_to": date_to,
            "table1_data": table1_data,
            "table2_data": table2_data,
            "table3a_data": table3a_data,
            "table3b_data": table3b_data,
            "table3c_data": table3c_data,
            "table3d_data": table3d_data,
            "table3e_data": table3e_data,
            "table3f_data": table3f_data,
            "monthly_overview_graph_data": monthly_graph_data,
            "chart_metrics": {
                "total_invoice": float(total_invoice_val),
                "invoice_collection": float(invoice_collection_val),
                "current_due_invoice": float(max(0.0, current_due_val)),
                "total_bill": float(total_bill_val),
                "bill_payment": float(bill_payment_val),
                "current_due_bill": float(max(0.0, current_due_bill_val)),
                "total_asset": float(max(0.0, raw_3e.get('total_asset', 0.0))),
                "total_liability": float(max(0.0, raw_3e.get('total_liability', 0.0))),
                "total_equity": float(max(0.0, raw_3e.get('total_equity', 0.0))),
                "receivable": float(max(0.0, raw_3e.get('receivable', 0.0))),
                "payables": float(max(0.0, raw_3e.get('payables', 0.0))),
            },
            "currency_symbol": company.currency_id.symbol or "",
            "company_id": company.id,
            "company_name": company.name or "",
            "company_address": company_address,
            "company_website": company.website or "",
            "printed_by": self.env.user.name or "",
        }
