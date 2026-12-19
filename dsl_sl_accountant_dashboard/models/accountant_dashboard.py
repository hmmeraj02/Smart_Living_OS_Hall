# -*- coding: utf-8 -*-
import logging
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo import models, api, fields, _
from odoo.exceptions import UserError, ValidationError, AccessError

_logger = logging.getLogger(__name__)


class DslSlAccountantDashboard(models.AbstractModel):
    _name = 'dsl.sl.accountant.dashboard'
    _description = 'Smart Living Accountant Command Center & Financial Engine'

    def _check_account_admin_access(self):
        if not self.env.user.has_group('dsl_sl_accountant_dashboard.group_accountant_dashboard_admin') and not self.env.is_superuser():
            raise AccessError(_("Access Denied: You must have 'Account Admin' rights to access the Account Dashboard."))

    @api.model
    def get_accountant_dashboard_data(self, hall_id=False, period='this_month', date_from=False, date_to=False, journal_id=False):
        """
        Master RPC data aggregator for the Accountant Command Center.
        Returns all real-time financial metrics, approval queues, aging brackets,
        liquidity balances, and chart datasets in a single optimized, resilient payload.
        """
        self._check_account_admin_access()
        today = fields.Date.today()
        now = fields.Datetime.now()
        company = self.env.company
        currency = company.currency_id if (company and company.currency_id) else False
        curr_symbol = currency.symbol if (currency and currency.symbol) else '৳'

        # ── 1. Date Range Normalization ──────────────────────────────────────────
        start_date, end_date = self._get_period_date_range(period, date_from, date_to, today)

        # ── 2. Hall Filter ───────────────────────────────────────────────────────
        all_halls = []
        try:
            if 'dsl.sl' in self.env:
                all_halls = self.env['dsl.sl'].search_read(
                    [('active', '=', True)],
                    ['id', 'name', 'code', 'sl_type'],
                    order='name asc'
                )
        except Exception as e:
            _logger.warning("Error fetching halls: %s", e)

        selected_hall_id = False
        if hall_id and str(hall_id) != 'all':
            try:
                selected_hall_id = int(hall_id)
            except (ValueError, TypeError):
                selected_hall_id = False

        hall_domain = [('active', '=', True)]
        if selected_hall_id:
            hall_domain.append(('id', '=', selected_hall_id))
        target_halls = self.env['dsl.sl'].search(hall_domain) if 'dsl.sl' in self.env else self.env['dsl.sl']
        target_hall_ids = target_halls.ids if target_halls else []

        # ── 3. Journals List (Bank & Cash) ───────────────────────────────────────
        journals_data = []
        selected_journal_id = False
        if journal_id and str(journal_id) != 'all':
            try:
                selected_journal_id = int(journal_id)
            except (ValueError, TypeError):
                selected_journal_id = False

        total_bank_cash_balance = 0.0
        petty_cash_balance = 0.0
        today_petty_spent = 0.0
        period_petty_spent = 0.0
        recent_petty_vouchers = []

        try:
            cash_and_bank_journals = self.env['account.journal'].search([
                ('type', 'in', ['bank', 'cash']),
                ('company_id', '=', company.id)
            ])

            for j in cash_and_bank_journals:
                bal = 0.0
                accts = j.default_account_id
                for m in (j.inbound_payment_method_line_ids + j.outbound_payment_method_line_ids):
                    if m.payment_account_id:
                        accts |= m.payment_account_id
                if accts:
                    domain = [
                        ('account_id', 'in', accts.ids),
                        ('parent_state', '=', 'posted'),
                        '|',
                        ('account_id', '=', j.default_account_id.id),
                        ('journal_id', '=', j.id)
                    ]
                    lines = self.env['account.move.line'].search(domain)
                    bal = sum(lines.mapped('balance'))

                unrec_count = 0
                if 'account.bank.statement.line' in self.env:
                    try:
                        unrec_count = self.env['account.bank.statement.line'].search_count([
                            ('journal_id', '=', j.id),
                            ('is_reconciled', '=', False)
                        ])
                    except Exception:
                        unrec_count = 0

                total_bank_cash_balance += bal
                if j.type == 'cash':
                    petty_cash_balance += bal

                journals_data.append({
                    'id': j.id,
                    'name': j.name,
                    'type': j.type,
                    'code': j.code,
                    'balance': bal,
                    'balance_formatted': f"{curr_symbol} {bal:,.2f}",
                    'unreconciled_count': unrec_count,
                    'is_cash': j.type == 'cash',
                })

            # Calculate Petty Cash / Cash Drawer Outflow Metrics
            cash_journal_ids = [j.id for j in cash_and_bank_journals if j.type == 'cash']
            if cash_journal_ids:
                pay_model = self.env['account.payment']
                state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]

                # Today's Cash Outflow
                today_outflow_domain = [
                    ('payment_type', '=', 'outbound'),
                    ('journal_id', 'in', cash_journal_ids),
                    ('date', '=', today),
                    ('company_id', '=', company.id)
                ] + state_domain
                today_petty_spent = sum(pay_model.search(today_outflow_domain).mapped('amount'))

                # Period Cash Outflow
                period_outflow_domain = [
                    ('payment_type', '=', 'outbound'),
                    ('journal_id', 'in', cash_journal_ids),
                    ('date', '>=', start_date),
                    ('date', '<=', end_date),
                    ('company_id', '=', company.id)
                ] + state_domain
                period_petty_spent = sum(pay_model.search(period_outflow_domain).mapped('amount'))

                # Recent Petty Cash Vouchers (Last 15 Outbound Cash Payments)
                vouchers = pay_model.search([
                    ('payment_type', '=', 'outbound'),
                    ('journal_id', 'in', cash_journal_ids),
                    ('company_id', '=', company.id)
                ] + state_domain, limit=15, order='date desc, id desc')

                for v in vouchers:
                    recent_petty_vouchers.append({
                        'id': v.id,
                        'name': v.name or f"VCH-{v.id}",
                        'date': str(v.date or ''),
                        'amount': v.amount,
                        'amount_formatted': f"{curr_symbol} {v.amount:,.2f}",
                        'journal_id': v.journal_id.id,
                        'journal_name': v.journal_id.name,
                        'memo': v.memo or 'Petty Cash Expense Voucher',
                        'partner_name': v.partner_id.name if v.partner_id else 'Office Expense',
                        'user_name': v.create_uid.name if v.create_uid else 'Accountant',
                        'state': v.state,
                    })
        except Exception as e:
            _logger.warning("Error fetching journals and petty cash metrics: %s", e)

        # ── 4. Cashier & Collection Metrics (AR) ──────────────────────────────────
        today_collections_cash = 0.0
        today_collections_bank = 0.0
        today_collections_online = 0.0
        today_collections_total = 0.0
        period_collections_total = 0.0
        period_invoiced_total = 0.0

        try:
            # Query payments (in Odoo 18 state is 'paid' / 'in_process' or not canceled/draft)
            pay_model = self.env['account.payment']
            state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]

            payment_today_domain = [
                ('payment_type', '=', 'inbound'),
                ('date', '=', today),
                ('company_id', '=', company.id)
            ] + state_domain
            if selected_journal_id:
                payment_today_domain.append(('journal_id', '=', selected_journal_id))

            today_payments = pay_model.search(payment_today_domain)
            for p in today_payments:
                if p.journal_id.type == 'cash':
                    today_collections_cash += p.amount
                elif 'ssl' in p.journal_id.name.lower() or 'online' in p.journal_id.name.lower() or 'gateway' in p.journal_id.name.lower():
                    today_collections_online += p.amount
                else:
                    today_collections_bank += p.amount

            today_collections_total = today_collections_cash + today_collections_bank + today_collections_online

            # Period Collections
            period_payment_domain = [
                ('payment_type', '=', 'inbound'),
                ('date', '>=', start_date),
                ('date', '<=', end_date),
                ('company_id', '=', company.id)
            ] + state_domain
            if selected_journal_id:
                period_payment_domain.append(('journal_id', '=', selected_journal_id))

            period_payments = pay_model.search(period_payment_domain)
            period_collections_total = sum(period_payments.mapped('amount'))

            # Period Invoicing
            invoice_period_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('invoice_date', '>=', start_date),
                ('invoice_date', '<=', end_date),
                ('company_id', '=', company.id)
            ]
            period_invoices = self.env['account.move'].search(invoice_period_domain)
            period_invoiced_total = sum(period_invoices.mapped('amount_total'))
        except Exception as e:
            _logger.warning("Error fetching collections: %s", e)

        collection_target = period_invoiced_total if period_invoiced_total > 0 else (period_collections_total * 1.25 or 100000.0)
        collection_rate = round((period_collections_total / collection_target * 100), 1) if collection_target > 0 else 0.0

        # Outstanding Student Dues & Overdue
        total_outstanding_dues = 0.0
        overdue_students_count = 0
        aging_0_30 = 0.0
        aging_31_60 = 0.0
        aging_61_90 = 0.0
        aging_90_plus = 0.0
        pending_fee_invoices = []
        top_debtors = []

        draft_invoices_count = 0
        try:
            # 1. Fetch Draft Student Invoices (Awaiting 1-Click Posting)
            draft_invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'draft'),
                ('company_id', '=', company.id)
            ], limit=10, order='id desc')
            draft_invoices_count = self.env['account.move'].search_count([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'draft'),
                ('company_id', '=', company.id)
            ])
            for dinv in draft_invoices:
                pending_fee_invoices.append({
                    'id': dinv.id,
                    'name': dinv.name or f"DRAFT/{dinv.id}",
                    'partner_id': dinv.partner_id.id if dinv.partner_id else False,
                    'partner_name': dinv.partner_id.name if dinv.partner_id else 'Resident (Draft)',
                    'amount_total': dinv.amount_total,
                    'amount_residual': dinv.amount_total,
                    'amount_formatted': f"{curr_symbol} {dinv.amount_total:,.2f}",
                    'invoice_date': str(dinv.invoice_date or today),
                    'due_date': str(dinv.invoice_date_due or dinv.invoice_date or today),
                    'payment_state': 'not_paid',
                    'state': 'draft',
                })

            # 2. Fetch Posted Unpaid Invoices
            all_unpaid_invoices_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('amount_residual', '>', 0),
                ('company_id', '=', company.id)
            ]
            all_unpaid_invoices = self.env['account.move'].search(all_unpaid_invoices_domain)
            total_outstanding_dues = sum(all_unpaid_invoices.mapped('amount_residual'))

            overdue_invoices = all_unpaid_invoices.filtered(lambda inv: inv.invoice_date_due and inv.invoice_date_due < today)
            overdue_students_count = len(overdue_invoices.mapped('partner_id'))

            for inv in all_unpaid_invoices:
                due_d = inv.invoice_date_due or inv.invoice_date or today
                days_overdue = (today - due_d).days
                res = inv.amount_residual
                if days_overdue <= 30:
                    aging_0_30 += res
                elif 31 <= days_overdue <= 60:
                    aging_31_60 += res
                elif 61 <= days_overdue <= 90:
                    aging_61_90 += res
                else:
                    aging_90_plus += res

            # Top 15 Posted Student Invoices with pending balance
            for inv in all_unpaid_invoices[:15]:
                pending_fee_invoices.append({
                    'id': inv.id,
                    'name': inv.name or f"INV/{inv.id}",
                    'partner_id': inv.partner_id.id if inv.partner_id else False,
                    'partner_name': inv.partner_id.name if inv.partner_id else 'Unknown',
                    'amount_total': inv.amount_total,
                    'amount_residual': inv.amount_residual,
                    'amount_formatted': f"{curr_symbol} {inv.amount_residual:,.2f}",
                    'invoice_date': str(inv.invoice_date or ''),
                    'due_date': str(inv.invoice_date_due or ''),
                    'payment_state': inv.payment_state,
                    'state': inv.state,
                })

            # Top Debtors
            debtor_dict = {}
            for inv in all_unpaid_invoices:
                if not inv.partner_id:
                    continue
                pid = inv.partner_id.id
                if pid not in debtor_dict:
                    debtor_dict[pid] = {
                        'partner_id': pid,
                        'name': inv.partner_id.name,
                        'phone': inv.partner_id.phone or inv.partner_id.mobile or '',
                        'total_due': 0.0,
                        'invoice_count': 0,
                        'max_days_overdue': 0,
                    }
                debtor_dict[pid]['total_due'] += inv.amount_residual
                debtor_dict[pid]['invoice_count'] += 1
                days = (today - (inv.invoice_date_due or today)).days
                if days > debtor_dict[pid]['max_days_overdue']:
                    debtor_dict[pid]['max_days_overdue'] = days

            sorted_debtors = sorted(debtor_dict.values(), key=lambda x: x['total_due'], reverse=True)[:10]
            for d in sorted_debtors:
                top_debtors.append({
                    'partner_id': d['partner_id'],
                    'name': d['name'],
                    'phone': d['phone'],
                    'total_due': d['total_due'],
                    'total_due_formatted': f"{curr_symbol} {d['total_due']:,.2f}",
                    'invoice_count': d['invoice_count'],
                    'max_days_overdue': max(0, d['max_days_overdue']),
                    'risk_level': 'critical' if d['max_days_overdue'] > 60 else ('high' if d['max_days_overdue'] > 30 else 'normal'),
                })
        except Exception as e:
            _logger.warning("Error computing invoice dues and aging: %s", e)

        # Recent Collections (Cashier Money Receipts)
        recent_collections = []
        try:
            seen_payment_ids = set()
            if 'dsl.smart.billing.collection' in self.env:
                col_domain = []
                if selected_hall_id:
                    col_domain.append(('sl_id', '=', selected_hall_id))
                cols = self.env['dsl.smart.billing.collection'].search(col_domain, limit=12, order='collection_date desc, id desc')
                for c in cols:
                    if c.payment_id:
                        seen_payment_ids.add(c.payment_id.id)
                    recent_collections.append({
                        'id': c.id,
                        'name': c.name,
                        'res_model': 'dsl.smart.billing.collection',
                        'student_id': c.student_id.id if c.student_id else False,
                        'student_name': c.student_id.name if c.student_id else 'Unknown Student',
                        'student_reg': getattr(c.student_id, 'student_registration_no', '') or getattr(c.student_id, 'student_id_string', '') or '',
                        'hall_name': c.sl_id.name if c.sl_id else '',
                        'amount': c.collection_amount,
                        'amount_formatted': f"{curr_symbol} {c.collection_amount:,.2f}",
                        'date': str(c.collection_date or ''),
                        'journal_name': c.journal_id.name if c.journal_id else 'Cash Counter',
                        'state': c.state,
                    })

            # Also fetch direct customer inbound payments
            pay_model = self.env['account.payment']
            state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]
            inbound_domain = [
                ('payment_type', '=', 'inbound'),
                ('partner_type', '=', 'customer'),
                ('company_id', '=', company.id)
            ] + state_domain
            if seen_payment_ids:
                inbound_domain.append(('id', 'not in', list(seen_payment_ids)))

            inbound_pays = pay_model.search(inbound_domain, limit=12, order='date desc, id desc')
            for p in inbound_pays:
                s_name = p.partner_id.name if p.partner_id else 'Resident'
                s_id = False
                reg_no = ''
                h_name = ''
                if 'dsl.student' in self.env and p.partner_id:
                    std = self.env['dsl.student'].search([('partner_id', '=', p.partner_id.id)], limit=1)
                    if std:
                        s_id = std.id
                        s_name = std.name
                        reg_no = std.student_registration_no or std.student_id_string or ''
                        if 'dsl.sl.allocation.request' in self.env:
                            alloc = self.env['dsl.sl.allocation.request'].search([('student_id', '=', std.id)], limit=1, order='id desc')
                            if alloc and alloc.sl_id:
                                h_name = alloc.sl_id.name

                recent_collections.append({
                    'id': p.id,
                    'name': p.name or f"PAY-{p.id}",
                    'res_model': 'account.payment',
                    'student_id': s_id,
                    'student_name': s_name,
                    'student_reg': reg_no,
                    'hall_name': h_name,
                    'amount': p.amount,
                    'amount_formatted': f"{curr_symbol} {p.amount:,.2f}",
                    'date': str(p.date or ''),
                    'journal_name': p.journal_id.name if p.journal_id else 'Cash Counter',
                    'state': 'collected',
                })

            recent_collections = sorted(recent_collections, key=lambda x: str(x['date']), reverse=True)[:15]
        except Exception as e:
            _logger.warning("Error fetching recent collections: %s", e)

        # ── 5. Tenancy Clearance Desk (Hall Core Approvals) ──────────────────────
        pending_allocations = []
        pending_renewals = []
        pending_checkouts = []

        # Model: dsl.sl.allocation.request
        alloc_model_name = 'dsl.sl.allocation.request' if 'dsl.sl.allocation.request' in self.env else ('dsl.sl.allocation' if 'dsl.sl.allocation' in self.env else False)
        if alloc_model_name:
            try:
                alloc_domain = [('state', '=', 'sl_recommended')]
                if selected_hall_id:
                    alloc_domain.append(('sl_id', '=', selected_hall_id))
                allocs = self.env[alloc_model_name].search(alloc_domain, limit=15, order='id desc')
                for a in allocs:
                    pending_allocations.append({
                        'id': a.id,
                        'name': a.name,
                        'model_name': alloc_model_name,
                        'student_name': a.student_id.name if a.student_id else 'Unknown',
                        'student_reg': getattr(a.student_id, 'student_registration_no', '') or '',
                        'hall_name': a.sl_id.name if a.sl_id else '',
                        'room_name': a.room_id.name if a.room_id else '',
                        'registration_fee': getattr(a, 'registration_cost', 0.0) or 0.0,
                        'rent_fee': getattr(a, 'rent_cost', 0.0) or 0.0,
                        'total_payable': getattr(a, 'total_payable', 0.0) or 0.0,
                        'total_paid': getattr(a, 'total_paid', 0.0) or 0.0,
                        'total_due': getattr(a, 'total_due', 0.0) or 0.0,
                        'amount_formatted': f"{curr_symbol} {getattr(a, 'total_payable', 0.0):,.2f}",
                        'has_moves': bool(getattr(a, 'move_ids', False)),
                        'state': a.state,
                    })
            except Exception as e:
                _logger.warning("Error fetching allocations queue: %s", e)

        if 'dsl.sl.allocation.renew' in self.env:
            try:
                renew_domain = [('state', '=', 'sl_recommended')]
                if selected_hall_id:
                    renew_domain.append(('sl_id', '=', selected_hall_id))
                renewals = self.env['dsl.sl.allocation.renew'].search(renew_domain, limit=15, order='id desc')
                for r in renewals:
                    pending_renewals.append({
                        'id': r.id,
                        'name': r.name,
                        'model_name': 'dsl.sl.allocation.renew',
                        'student_name': r.student_id.name if r.student_id else 'Unknown',
                        'hall_name': r.sl_id.name if r.sl_id else '',
                        'room_name': r.room_id.name if r.room_id else '',
                        'total_payable': getattr(r, 'total_payable', 0.0) or 0.0,
                        'total_paid': getattr(r, 'total_paid', 0.0) or 0.0,
                        'total_due': getattr(r, 'total_due', 0.0) or 0.0,
                        'amount_formatted': f"{curr_symbol} {getattr(r, 'total_payable', 0.0):,.2f}",
                        'state': r.state,
                    })
            except Exception as e:
                _logger.warning("Error fetching renewals queue: %s", e)

        if 'dsl.sl.allocation.cancel' in self.env:
            try:
                cancel_domain = [('state', '=', 'sl_recommended')]
                if selected_hall_id:
                    cancel_domain.append(('sl_id', '=', selected_hall_id))
                cancels = self.env['dsl.sl.allocation.cancel'].search(cancel_domain, limit=15, order='id desc')
                for c in cancels:
                    pending_checkouts.append({
                        'id': c.id,
                        'name': c.name,
                        'model_name': 'dsl.sl.allocation.cancel',
                        'student_name': c.student_id.name if c.student_id else 'Unknown',
                        'student_reg': getattr(c, 'student_registration_no', '') or '',
                        'hall_name': c.sl_id.name if c.sl_id else '',
                        'room_name': c.room_id.name if c.room_id else '',
                        'total_due': getattr(c, 'total_due', 0.0) or 0.0,
                        'total_due_formatted': f"{curr_symbol} {getattr(c, 'total_due', 0.0):,.2f}",
                        'state': c.state,
                    })
            except Exception as e:
                _logger.warning("Error fetching checkouts queue: %s", e)

        # ── 6. Vendor Bills & Accounts Payable (AP) ──────────────────────────────
        pending_utility_bills = []
        utility_bills_pending_amount = 0.0

        if 'dsl.sl.utility.bill' in self.env:
            try:
                u_domain = [('state', 'in', ['draft', 'confirmed', 'feedback'])]
                if selected_hall_id:
                    u_domain.append(('sl_id', '=', selected_hall_id))
                u_bills = self.env['dsl.sl.utility.bill'].search(u_domain, limit=15, order='id desc')
                for ub in u_bills:
                    amt = getattr(ub, 'bill_amount', 0.0) or getattr(ub, 'total_amount', 0.0) or 0.0
                    utility_bills_pending_amount += amt
                    m_label = getattr(ub, 'month_name', '') or str(getattr(ub, 'month', '') or '')
                    pending_utility_bills.append({
                        'id': ub.id,
                        'name': ub.name,
                        'hall_name': ub.sl_id.name if ub.sl_id else '',
                        'utility_type': getattr(ub, 'bill_type', '') or 'Utility',
                        'billing_month': m_label,
                        'amount': amt,
                        'amount_formatted': f"{curr_symbol} {amt:,.2f}",
                        'state': ub.state,
                    })
            except Exception as e:
                _logger.warning("Error fetching utility bills: %s", e)

        # Open Vendor Bills
        open_vendor_bills = []
        total_unpaid_ap = 0.0
        vendor_bills_due_week = 0.0
        try:
            open_vendor_bills_domain = [
                ('move_type', '=', 'in_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('amount_residual', '>', 0),
                ('company_id', '=', company.id)
            ]
            vendor_invoices = self.env['account.move'].search(open_vendor_bills_domain, limit=15, order='invoice_date_due asc')
            total_unpaid_ap = sum(self.env['account.move'].search(open_vendor_bills_domain).mapped('amount_residual'))

            week_ahead = today + timedelta(days=7)
            vendor_bills_due_week = sum(vendor_invoices.filtered(lambda b: b.invoice_date_due and b.invoice_date_due <= week_ahead).mapped('amount_residual'))

            for vb in vendor_invoices:
                open_vendor_bills.append({
                    'id': vb.id,
                    'name': vb.name or f"BILL/{vb.id}",
                    'partner_name': vb.partner_id.name if vb.partner_id else 'Vendor',
                    'invoice_date': str(vb.invoice_date or ''),
                    'due_date': str(vb.invoice_date_due or ''),
                    'amount_total': vb.amount_total,
                    'amount_residual': vb.amount_residual,
                    'amount_formatted': f"{curr_symbol} {vb.amount_residual:,.2f}",
                    'state': vb.state,
                    'payment_state': vb.payment_state,
                })
        except Exception as e:
            _logger.warning("Error fetching vendor bills: %s", e)

        # ── 7. Treasury & Bank Liquidity ─────────────────────────────────────────
        outflow_today = 0.0
        try:
            pay_model = self.env['account.payment']
            state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]
            outflow_today_domain = [
                ('payment_type', '=', 'outbound'),
                ('date', '=', today),
                ('company_id', '=', company.id)
            ] + state_domain
            outflow_today = sum(pay_model.search(outflow_today_domain).mapped('amount'))
        except Exception as e:
            _logger.warning("Error fetching outflows: %s", e)

        net_cash_flow_today = today_collections_total - outflow_today

        # Security Deposit Escrow Liability
        security_deposits_held = 0.0
        try:
            dep_domain = [('account_type', '=', 'liability_current'), ('name', 'ilike', 'deposit')]
            if 'company_ids' in self.env['account.account']._fields:
                dep_domain.append(('company_ids', 'in', company.ids))
            elif 'company_id' in self.env['account.account']._fields:
                dep_domain.append(('company_id', '=', company.id))

            deposit_accounts = self.env['account.account'].search(dep_domain)
            if deposit_accounts:
                dep_lines = self.env['account.move.line'].search([
                    ('account_id', 'in', deposit_accounts.ids),
                    ('parent_state', '=', 'posted')
                ])
                security_deposits_held = max(0.0, -sum(dep_lines.mapped('balance')))
        except Exception as e:
            _logger.warning("Error fetching deposit accounts: %s", e)

        if security_deposits_held == 0.0 and alloc_model_name:
            try:
                active_alloc_count = self.env[alloc_model_name].search_count([('state', '=', 'provost_approved')])
                security_deposits_held = active_alloc_count * 5000.0  # fallback deposit proxy
            except Exception:
                pass

        free_operating_cash = max(0.0, total_bank_cash_balance - security_deposits_held)

        # ── 9. Financial Charts Data ─────────────────────────────────────────────
        velocity_labels = []
        velocity_invoiced = []
        velocity_collected = []

        try:
            pay_model = self.env['account.payment']
            state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]

            for i in range(29, -1, -1):
                d = today - timedelta(days=i)
                d_str = d.strftime('%d %b')
                velocity_labels.append(d_str)

                inv_day = self.env['account.move'].search([
                    ('move_type', '=', 'out_invoice'),
                    ('state', '=', 'posted'),
                    ('invoice_date', '=', d),
                    ('company_id', '=', company.id)
                ])
                velocity_invoiced.append(sum(inv_day.mapped('amount_total')))

                pay_day = pay_model.search([
                    ('payment_type', '=', 'inbound'),
                    ('date', '=', d),
                    ('company_id', '=', company.id)
                ] + state_domain)
                velocity_collected.append(sum(pay_day.mapped('amount')))
        except Exception as e:
            _logger.warning("Error generating velocity chart: %s", e)

        chart_aging = {
            'labels': ['0-30 Days (Current)', '31-60 Days (Moderate)', '61-90 Days (High Risk)', '90+ Days (Critical)'],
            'data': [round(aging_0_30, 2), round(aging_31_60, 2), round(aging_61_90, 2), round(aging_90_plus, 2)],
        }

        # 6-Month Cash Flow & Liquidity
        flow_labels = []
        flow_in = []
        flow_out = []
        flow_net = []

        try:
            pay_model = self.env['account.payment']
            state_domain = [('state', 'in', ['paid', 'in_process'])] if 'paid' in dict(pay_model._fields['state'].selection) else [('state', '!=', 'canceled')]

            for m_idx in range(5, -1, -1):
                m_date = today - relativedelta(months=m_idx)
                m_start = m_date.replace(day=1)
                m_end = (m_start + relativedelta(months=1)) - timedelta(days=1)
                flow_labels.append(m_start.strftime('%b %Y'))

                p_in = sum(pay_model.search([
                    ('payment_type', '=', 'inbound'),
                    ('date', '>=', m_start),
                    ('date', '<=', m_end),
                    ('company_id', '=', company.id)
                ] + state_domain).mapped('amount'))

                p_out = sum(pay_model.search([
                    ('payment_type', '=', 'outbound'),
                    ('date', '>=', m_start),
                    ('date', '<=', m_end),
                    ('company_id', '=', company.id)
                ] + state_domain).mapped('amount'))

                flow_in.append(p_in)
                flow_out.append(p_out)
                flow_net.append(p_in - p_out)
        except Exception as e:
            _logger.warning("Error generating cash flow chart: %s", e)

        chart_cash_flow = {
            'labels': flow_labels,
            'cash_in': flow_in,
            'cash_out': flow_out,
            'net': flow_net,
        }

        return {
            'company_id': company.id if company else 1,
            'company_name': company.name if company else 'Smart Living',
            'currency_symbol': curr_symbol,
            'today_str': today.strftime('%A, %d %B %Y'),
            'halls': all_halls,
            'selected_hall_id': selected_hall_id or 'all',
            'selected_period': period,
            'selected_journal_id': selected_journal_id or 'all',
            'journals': journals_data,

            'kpi': {
                'today_collections_total': today_collections_total,
                'today_collections_total_formatted': f"{curr_symbol} {today_collections_total:,.2f}",
                'today_collections_cash': today_collections_cash,
                'today_collections_bank': today_collections_bank,
                'today_collections_online': today_collections_online,

                'period_collections_total': period_collections_total,
                'period_collections_total_formatted': f"{curr_symbol} {period_collections_total:,.2f}",
                'collection_target': collection_target,
                'collection_target_formatted': f"{curr_symbol} {collection_target:,.2f}",
                'collection_rate': collection_rate,

                'total_outstanding_dues': total_outstanding_dues,
                'total_outstanding_dues_formatted': f"{curr_symbol} {total_outstanding_dues:,.2f}",
                'overdue_students_count': overdue_students_count,

                'allocations_pending_count': len(pending_allocations),
                'renewals_pending_count': len(pending_renewals),
                'cancellations_pending_count': len(pending_checkouts),
                'total_clearances_pending': len(pending_allocations) + len(pending_renewals) + len(pending_checkouts),

                'utility_bills_pending_count': len(pending_utility_bills),
                'utility_bills_pending_amount': utility_bills_pending_amount,
                'utility_bills_pending_amount_formatted': f"{curr_symbol} {utility_bills_pending_amount:,.2f}",
                'vendor_bills_due_week': vendor_bills_due_week,
                'vendor_bills_due_week_formatted': f"{curr_symbol} {vendor_bills_due_week:,.2f}",
                'total_unpaid_ap': total_unpaid_ap,
                'total_unpaid_ap_formatted': f"{curr_symbol} {total_unpaid_ap:,.2f}",
                'petty_cash_balance': petty_cash_balance,
                'petty_cash_balance_formatted': f"{curr_symbol} {petty_cash_balance:,.2f}",
                'today_petty_spent': today_petty_spent,
                'today_petty_spent_formatted': f"{curr_symbol} {today_petty_spent:,.2f}",
                'period_petty_spent': period_petty_spent,
                'period_petty_spent_formatted': f"{curr_symbol} {period_petty_spent:,.2f}",

                'total_bank_cash_balance': total_bank_cash_balance,
                'total_bank_cash_balance_formatted': f"{curr_symbol} {total_bank_cash_balance:,.2f}",
                'security_deposits_held': security_deposits_held,
                'security_deposits_held_formatted': f"{curr_symbol} {security_deposits_held:,.2f}",
                'free_operating_cash': free_operating_cash,
                'free_operating_cash_formatted': f"{curr_symbol} {free_operating_cash:,.2f}",
                'net_cash_flow_today': net_cash_flow_today,
                'net_cash_flow_today_formatted': f"{curr_symbol} {net_cash_flow_today:,.2f}",

                'draft_invoices_count': draft_invoices_count,
            },

            'collections': {
                'recent_collections': recent_collections,
                'pending_fee_invoices': pending_fee_invoices,
                'top_debtors': top_debtors,
            },

            'petty_cash': {
                'balance': petty_cash_balance,
                'balance_formatted': f"{curr_symbol} {petty_cash_balance:,.2f}",
                'today_spent': today_petty_spent,
                'today_spent_formatted': f"{curr_symbol} {today_petty_spent:,.2f}",
                'period_spent': period_petty_spent,
                'period_spent_formatted': f"{curr_symbol} {period_petty_spent:,.2f}",
                'journals': [j for j in journals_data if j.get('is_cash')],
                'recent_vouchers': recent_petty_vouchers,
            },

            'clearances': {
                'pending_allocations': pending_allocations,
                'pending_renewals': pending_renewals,
                'pending_checkouts': pending_checkouts,
            },

            'payables': {
                'pending_utility_bills': pending_utility_bills,
                'open_vendor_bills': open_vendor_bills,
            },

            'reports': {
                'aging_0_30': aging_0_30,
                'aging_0_30_formatted': f"{curr_symbol} {aging_0_30:,.2f}",
                'aging_31_60': aging_31_60,
                'aging_31_60_formatted': f"{curr_symbol} {aging_31_60:,.2f}",
                'aging_61_90': aging_61_90,
                'aging_61_90_formatted': f"{curr_symbol} {aging_61_90:,.2f}",
                'aging_90_plus': aging_90_plus,
                'aging_90_plus_formatted': f"{curr_symbol} {aging_90_plus:,.2f}",
                'total_receivables': total_outstanding_dues,
                'total_receivables_formatted': f"{curr_symbol} {total_outstanding_dues:,.2f}",
            },

            'charts': {
                'velocity': {
                    'labels': velocity_labels,
                    'invoiced': velocity_invoiced,
                    'collected': velocity_collected,
                },
                'aging': chart_aging,
                'cash_flow': chart_cash_flow,
            }
        }

    # ── Action Execution Methods ("See & Do" Architecture) ───────────────────

    @api.model
    def search_students_for_receipt(self, query=False, limit=15):
        """
        Instant live search across students and residents for Fee Collection Receipt.
        Searches: Name, Student ID String, Registration No, Code, Phone, Mobile.
        Returns student info, active hall/room, total due, and open invoices.
        """
        self._check_account_admin_access()
        results = []
        q = (query or "").strip()
        matched_partner_ids = set()
        curr_symbol = self.env.company.currency_id.symbol or '৳'

        # 1. Search in dsl.student
        if 'dsl.student' in self.env:
            student_domain = []
            if q:
                student_domain = ['|', '|', '|', '|',
                    ('name', 'ilike', q),
                    ('student_id_string', 'ilike', q),
                    ('student_registration_no', 'ilike', q),
                    ('code', 'ilike', q),
                    ('phone', 'ilike', q),
                ]
            students = self.env['dsl.student'].search(student_domain, limit=limit, order='id desc')
            for s in students:
                p = s.partner_id
                if p:
                    matched_partner_ids.add(p.id)

                # Find active allocation / room
                hall_name = ""
                room_name = ""
                if 'dsl.sl.allocation.request' in self.env:
                    alloc = self.env['dsl.sl.allocation.request'].search([
                        ('student_id', '=', s.id),
                        ('state', 'in', ['provost_approved', 'sl_recommended', 'accounts_recommended', 'requested'])
                    ], limit=1, order='id desc')
                    if alloc:
                        hall_name = alloc.sl_id.name if alloc.sl_id else ""
                        room_name = alloc.room_id.name if alloc.room_id else ""

                # Fetch open invoices
                open_invs = []
                total_due = 0.0
                if p:
                    inv_records = self.env['account.move'].search([
                        ('move_type', '=', 'out_invoice'),
                        ('partner_id', '=', p.id),
                        ('state', '=', 'posted'),
                        ('payment_state', 'in', ['not_paid', 'partial']),
                        ('amount_residual', '>', 0),
                        ('company_id', '=', self.env.company.id)
                    ], order='invoice_date_due asc, id asc')

                    for inv in inv_records:
                        total_due += inv.amount_residual
                        open_invs.append({
                            'id': inv.id,
                            'name': inv.name or f"INV/{inv.id}",
                            'invoice_date': str(inv.invoice_date or ''),
                            'due_date': str(inv.invoice_date_due or inv.invoice_date or ''),
                            'amount_total': inv.amount_total,
                            'amount_residual': inv.amount_residual,
                            'amount_residual_formatted': f"{curr_symbol} {inv.amount_residual:,.2f}",
                            'state': inv.state,
                            'payment_state': inv.payment_state,
                        })

                    # Also check draft invoices
                    draft_invs = self.env['account.move'].search([
                        ('move_type', '=', 'out_invoice'),
                        ('partner_id', '=', p.id),
                        ('state', '=', 'draft'),
                        ('company_id', '=', self.env.company.id)
                    ], limit=5, order='id desc')
                    for dinv in draft_invs:
                        open_invs.append({
                            'id': dinv.id,
                            'name': dinv.name or f"DRAFT/{dinv.id}",
                            'invoice_date': str(dinv.invoice_date or ''),
                            'due_date': str(dinv.invoice_date_due or ''),
                            'amount_total': dinv.amount_total,
                            'amount_residual': dinv.amount_total,
                            'amount_residual_formatted': f"{curr_symbol} {dinv.amount_total:,.2f}",
                            'state': 'draft',
                            'payment_state': 'draft',
                        })

                results.append({
                    'student_id': s.id,
                    'partner_id': p.id if p else False,
                    'name': s.name,
                    'student_id_string': s.student_id_string or s.code or '',
                    'reg_no': s.student_registration_no or '',
                    'phone': s.phone or s.mobile or '',
                    'hall_name': hall_name,
                    'room_name': room_name,
                    'total_due': total_due,
                    'total_due_formatted': f"{curr_symbol} {total_due:,.2f}",
                    'invoice_count': len(open_invs),
                    'open_invoices': open_invs,
                })

        # 2. Also search res.partner if fewer results
        if len(results) < limit and q:
            partner_domain = [
                ('name', 'ilike', q),
                ('id', 'not in', list(matched_partner_ids)),
                ('is_company', '=', False)
            ]
            partners = self.env['res.partner'].search(partner_domain, limit=limit - len(results))
            for p in partners:
                inv_records = self.env['account.move'].search([
                    ('move_type', '=', 'out_invoice'),
                    ('partner_id', '=', p.id),
                    ('state', '=', 'posted'),
                    ('payment_state', 'in', ['not_paid', 'partial']),
                    ('amount_residual', '>', 0),
                    ('company_id', '=', self.env.company.id)
                ], order='invoice_date_due asc, id asc')

                total_due = sum(inv_records.mapped('amount_residual'))
                open_invs = [{
                    'id': inv.id,
                    'name': inv.name or f"INV/{inv.id}",
                    'invoice_date': str(inv.invoice_date or ''),
                    'due_date': str(inv.invoice_date_due or ''),
                    'amount_total': inv.amount_total,
                    'amount_residual': inv.amount_residual,
                    'amount_residual_formatted': f"{curr_symbol} {inv.amount_residual:,.2f}",
                    'state': inv.state,
                    'payment_state': inv.payment_state,
                } for inv in inv_records]

                results.append({
                    'student_id': False,
                    'partner_id': p.id,
                    'name': p.name,
                    'student_id_string': '',
                    'reg_no': '',
                    'phone': p.phone or p.mobile or '',
                    'hall_name': '',
                    'room_name': '',
                    'total_due': total_due,
                    'total_due_formatted': f"{curr_symbol} {total_due:,.2f}",
                    'invoice_count': len(open_invs),
                    'open_invoices': open_invs,
                })

        # Sort so residents with outstanding dues are at the top
        results.sort(key=lambda r: (r['total_due'] > 0, r['total_due']), reverse=True)
        return results

    @api.model
    def action_quick_collect_fee(self, student_id=False, partner_id=False, fee_id=False, invoice_id=False, amount=0.0, journal_id=False, notes=""):
        """
        Records a fee payment, registers account.payment, reconciles with invoice,
        and updates smart billing collection. Supports:
        - Specific invoice payment
        - Smart billing fee collection
        - Direct partner/student payment with automatic FIFO reconciliation against open receivable invoices
        - Advance receipt if no invoices exist
        """
        self._check_account_admin_access()
        if not amount or float(amount) <= 0:
            raise UserError(_("Please specify a valid collection amount greater than 0."))
        if not journal_id:
            raise UserError(_("Please select a payment journal (Cash Counter or Bank)."))

        journal = self.env['account.journal'].browse(int(journal_id))
        if not journal.exists():
            raise UserError(_("Selected journal does not exist."))

        # Auto-ensure inbound payment method lines have a payment_account_id configured
        # In Odoo 18, if payment_account_id is empty and full accounting is installed,
        # Odoo skips journal entry creation, leaving invoices unpaid and balances unchanged.
        fallback_acc = journal.default_account_id or self.env.company.transfer_account_id
        for m in journal.inbound_payment_method_line_ids:
            if not m.payment_account_id and fallback_acc:
                m.payment_account_id = fallback_acc

        # 1. Resolve Target Student & Target Partner
        target_partner = False
        target_student = False

        if student_id and 'dsl.student' in self.env:
            target_student = self.env['dsl.student'].browse(int(student_id))
            if target_student.exists():
                if target_student.partner_id:
                    target_partner = target_student.partner_id
                else:
                    existing_p = self.env['res.partner'].search([('name', '=', target_student.name)], limit=1)
                    if existing_p:
                        target_partner = existing_p
                    else:
                        target_partner = self.env['res.partner'].create({
                            'name': target_student.name,
                            'phone': target_student.phone or target_student.mobile,
                            'is_company': False,
                        })
                    target_student.partner_id = target_partner.id

        if not target_partner and partner_id:
            target_partner = self.env['res.partner'].browse(int(partner_id))

        if not target_partner and notes:
            target_partner = self.env['res.partner'].search([('name', 'ilike', notes.strip())], limit=1)

        if not target_partner:
            raise UserError(_("Could not identify a valid student or contact partner. Please search and select a resident."))

        pay_amount = float(amount)

        # 2. Try smart billing fee collection if fee_id provided
        if fee_id and 'dsl.smart.billing.collection' in self.env:
            fee = self.env['dsl.smart.billing.fee'].browse(int(fee_id))
            if fee.exists():
                col = self.env['dsl.smart.billing.collection'].create({
                    'fee_id': fee.id,
                    'student_id': fee.student_id.id,
                    'collection_amount': pay_amount,
                    'collection_date': fields.Date.today(),
                    'journal_id': journal.id,
                    'notes': notes or "Collected via Accountant Command Center",
                })
                col.action_collect()
                return {
                    'status': 'success',
                    'message': _("Fee collection receipt %s created and reconciled successfully for %s.") % (col.name, target_partner.name),
                    'collection_id': col.id,
                    'payment_id': col.payment_id.id if col.payment_id else False,
                }

        # 3. Handle Specific Targeted Invoice
        reconciled_inv_names = []
        if invoice_id and str(invoice_id) != 'fifo':
            inv = self.env['account.move'].browse(int(invoice_id))
            if inv.exists():
                if inv.state == 'draft':
                    inv.action_post()
                if inv.amount_residual > 0:
                    memo_text = notes or f"Fee Payment for {inv.name} ({target_partner.name})"
                    pay_method_line = journal.inbound_payment_method_line_ids[:1]
                    payment = self.env['account.payment'].create({
                        'payment_type': 'inbound',
                        'partner_type': 'customer',
                        'partner_id': target_partner.id,
                        'amount': min(pay_amount, inv.amount_residual),
                        'journal_id': journal.id,
                        'payment_method_line_id': pay_method_line.id if pay_method_line else False,
                        'date': fields.Date.today(),
                        'memo': memo_text,
                    })
                    payment.action_post()

                    # Reconcile with target invoice
                    p_lines = payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
                    i_lines = inv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
                    if p_lines and i_lines:
                        (p_lines + i_lines).reconcile()
                        reconciled_inv_names.append(inv.name)

                    if inv.id not in payment.reconciled_invoice_ids.ids:
                        inv.matched_payment_ids = [(4, payment.id)]

                    if target_student and inv.id not in target_student.move_ids.ids:
                        target_student.move_ids = [(4, inv.id)]

                    curr_symbol = self.env.company.currency_id.symbol or '৳'
                    return {
                        'status': 'success',
                        'message': _("Payment %s of %s %s recorded for %s (Invoice: %s) successfully.") % (
                            payment.name, curr_symbol, f"{pay_amount:,.2f}", target_partner.name, inv.name
                        ),
                        'payment_id': payment.id,
                        'payment_name': payment.name,
                        'reconciled_invoices': reconciled_inv_names,
                    }

        # 4. Direct / FIFO Payment across open student invoices
        memo_text = notes or f"Cashier Fee Receipt for {target_partner.name}"
        pay_method_line = journal.inbound_payment_method_line_ids[:1]
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': target_partner.id,
            'amount': pay_amount,
            'journal_id': journal.id,
            'payment_method_line_id': pay_method_line.id if pay_method_line else False,
            'date': fields.Date.today(),
            'memo': memo_text,
        })
        payment.action_post()

        # Reconcile against open invoices of this partner (FIFO)
        open_invoices = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('partner_id', '=', target_partner.id),
            ('payment_state', 'in', ['not_paid', 'partial']),
            ('amount_residual', '>', 0),
            ('company_id', '=', self.env.company.id)
        ], order='invoice_date_due asc, id asc')

        for oinv in open_invoices:
            p_lines = payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
            i_lines = oinv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
            if p_lines and i_lines:
                (p_lines + i_lines).reconcile()
                reconciled_inv_names.append(oinv.name)
                oinv.matched_payment_ids = [(4, payment.id)]
            if not payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled):
                break

        curr_symbol = self.env.company.currency_id.symbol or '৳'
        reconcile_msg = f" (Reconciled with {', '.join(reconciled_inv_names)})" if reconciled_inv_names else " (Advance Fee Receipt)"

        return {
            'status': 'success',
            'message': _("Fee collection receipt %s of %s %s recorded for %s%s.") % (
                payment.name, curr_symbol, f"{pay_amount:,.2f}", target_partner.name, reconcile_msg
            ),
            'payment_id': payment.id,
            'payment_name': payment.name,
            'reconciled_invoices': reconciled_inv_names,
        }

    @api.model
    def action_post_invoice(self, invoice_id):
        """Posts a single draft customer invoice."""
        inv = self.env['account.move'].browse(int(invoice_id))
        if not inv.exists() or inv.state != 'draft':
            raise UserError(_("Draft invoice not found."))
        inv.action_post()
        return {'status': 'success', 'message': _("Invoice %s posted successfully.") % inv.name}

    @api.model
    def action_post_all_draft_invoices(self):
        """Batch posts all draft student invoices."""
        drafts = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'draft'),
            ('company_id', '=', self.env.company.id)
        ])
        count = len(drafts)
        if count == 0:
            return {'status': 'info', 'message': _("No draft student invoices awaiting posting.")}
        drafts.action_post()
        return {'status': 'success', 'message': _("%s draft student invoices posted successfully.") % count}

    @api.model
    def action_quick_pay_vendor_bill(self, bill_id, journal_id, amount=0.0, memo=""):
        """Quickly registers payment for an open vendor bill directly in the dashboard."""
        if not bill_id or not journal_id:
            raise UserError(_("Bill and payment journal are required."))
        bill = self.env['account.move'].browse(int(bill_id))
        if not bill.exists() or bill.move_type != 'in_invoice':
            raise UserError(_("Vendor bill not found."))
        if bill.state != 'posted':
            raise UserError(_("Vendor bill must be in Posted state to register payment."))
        if bill.payment_state in ['paid', 'in_process']:
            raise UserError(_("This vendor bill is already paid."))

        journal = self.env['account.journal'].browse(int(journal_id))
        if not journal.exists():
            raise UserError(_("Payment journal not found."))

        pay_amount = float(amount) if amount and float(amount) > 0 else bill.amount_residual
        pay_amount = min(pay_amount, bill.amount_residual)

        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': bill.partner_id.id,
            'amount': pay_amount,
            'journal_id': journal.id,
            'date': fields.Date.today(),
            'memo': memo or f"Payment for {bill.name} via Accountant Desk",
        })
        payment.action_post()

        pay_lines = payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable' and not l.reconciled)
        bill_lines = bill.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable' and not l.reconciled)
        if pay_lines and bill_lines:
            (pay_lines + bill_lines).reconcile()

        return {
            'status': 'success',
            'message': _("Payment of %s for %s completed successfully.") % (pay_amount, bill.name),
            'payment_id': payment.id,
        }

    @api.model
    def action_approve_tenancy_recommendation(self, record_model, record_id, note=""):
        """
        Approves the Accounts Recommendation gate for allocation or renewal.
        """
        if not record_model or not record_id:
            raise UserError(_("Invalid record identifier."))

        # Remap any legacy or frontend shorthand to canonical model name
        if record_model == 'dsl.sl.allocation' and 'dsl.sl.allocation.request' in self.env:
            record_model = 'dsl.sl.allocation.request'

        if record_model not in self.env:
            raise UserError(_("Target model '%s' does not exist in registry.") % record_model)

        rec = self.env[record_model].browse(int(record_id))
        if not rec.exists():
            raise UserError(_("Record not found."))

        # Model: dsl.sl.allocation.request or dsl.sl.allocation
        if record_model in ['dsl.sl.allocation.request', 'dsl.sl.allocation']:
            if hasattr(rec, 'move_ids') and not rec.move_ids:
                raise UserError(_("An invoice must be created before issuing Accounts Recommendation."))
            required_amount = rec.allowed_amount if hasattr(rec, 'allowed_amount') and rec.allowed_amount > 0 else getattr(rec, 'total_payable', 0.0)
            if hasattr(rec, 'total_paid') and rec.total_paid < required_amount:
                raise UserError(_("Resident must pay at least %s before Accounts Recommendation.") % required_amount)

            rec.write({
                'accounts_recommend_status': 'recommended',
                'accounts_recommend_date': fields.Date.today(),
                'accounts_recommend_note': note or "Recommended by Accountant via Command Center",
                'state': 'accounts_recommended',
            })
            return {'status': 'success', 'message': _("Accounts Recommendation approved for %s.") % rec.name}

        # Model: dsl.sl.allocation.renew
        elif record_model == 'dsl.sl.allocation.renew':
            rec.write({
                'accounts_recommend_status': 'recommended',
                'accounts_recommend_date': fields.Date.today(),
                'accounts_recommend_note': note or "Renewal recommended via Accountant Command Center",
                'state': 'accounts_recommended',
            })
            return {'status': 'success', 'message': _("Renewal clearance approved for %s.") % rec.name}

        # Model: dsl.sl.allocation.cancel (Checkout / Security Deposit)
        elif record_model == 'dsl.sl.allocation.cancel':
            total_due = getattr(rec, 'total_due', 0.0)
            if total_due > 0:
                raise UserError(_("Resident has pending dues of %s. All dues must be cleared before deposit refund clearance.") % total_due)

            rec.write({
                'accounts_recommend_status': 'recommended',
                'accounts_recommend_date': fields.Date.today(),
                'accounts_recommend_note': note or "Security deposit clearance verified (0 dues).",
                'state': 'accounts_recommended',
            })
            return {'status': 'success', 'message': _("Security deposit clearance approved for %s.") % rec.name}

        raise UserError(_("Unsupported model for tenancy recommendation."))

    @api.model
    def action_approve_utility_bill(self, bill_id):
        """
        Approves utility bill and moves it forward or generates in_invoice.
        """
        if 'dsl.sl.utility.bill' not in self.env:
            raise UserError(_("Utility bill module is not available."))

        bill = self.env['dsl.sl.utility.bill'].browse(int(bill_id))
        if not bill.exists():
            raise UserError(_("Utility bill not found."))

        if hasattr(bill, 'action_accountant_approve'):
            bill.action_accountant_approve()
        elif hasattr(bill, 'action_verify'):
            bill.action_verify()
        else:
            bill.write({'state': 'confirmed'})

        return {'status': 'success', 'message': _("Utility bill %s approved.") % bill.name}

    @api.model
    def action_internal_fund_transfer(self, from_journal_id, to_journal_id, amount, ref=""):
        """
        Records an internal fund transfer between two cash/bank journals.
        Creates a balanced posted journal entry:
        Debit: Destination Journal Default Account (e.g. Bank)
        Credit: Source Journal Default Account (e.g. Cash)
        Immediately decrements the source drawer/bank and increments destination.
        """
        if not amount or float(amount) <= 0:
            raise UserError(_("Please specify an amount greater than 0."))
        if int(from_journal_id) == int(to_journal_id):
            raise UserError(_("Source and destination journals must be different."))

        from_j = self.env['account.journal'].browse(int(from_journal_id))
        to_j = self.env['account.journal'].browse(int(to_journal_id))

        if not from_j.exists() or not to_j.exists():
            raise UserError(_("Invalid source or destination journal."))

        if not from_j.default_account_id or not to_j.default_account_id:
            raise UserError(_("Both journals must have a Default Account configured to perform an internal transfer."))

        transfer_amount = float(amount)
        memo_ref = ref or f"Internal transfer: {from_j.name} -> {to_j.name}"

        # Create balanced journal entry
        move_vals = {
            'move_type': 'entry',
            'journal_id': from_j.id,
            'date': fields.Date.today(),
            'ref': memo_ref,
            'line_ids': [
                (0, 0, {
                    'name': f"Transfer to {to_j.name}",
                    'account_id': to_j.default_account_id.id,
                    'debit': transfer_amount,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': f"Transfer from {from_j.name}",
                    'account_id': from_j.default_account_id.id,
                    'debit': 0.0,
                    'credit': transfer_amount,
                }),
            ],
        }
        move = self.env['account.move'].create(move_vals)
        move.action_post()

        curr_symbol = self.env.company.currency_id.symbol or '৳'
        return {
            'status': 'success',
            'message': _("Sweep/Transfer of %s %s from %s to %s completed successfully (Entry: %s).") % (
                curr_symbol, f"{transfer_amount:,.2f}", from_j.name, to_j.name, move.name
            ),
            'move_id': move.id,
            'move_name': move.name,
        }

    @api.model
    def action_create_petty_cash_voucher(self, journal_id, amount, description="", payee="", category=""):
        """
        Creates a verified petty cash expense voucher and posts payment to deduct from cash drawer.
        """
        if not amount or float(amount) <= 0:
            raise UserError(_("Please specify an expense amount greater than 0."))
        if not journal_id:
            raise UserError(_("Please select a petty cash / cash drawer journal."))

        journal = self.env['account.journal'].browse(int(journal_id))
        if not journal.exists():
            raise UserError(_("Selected journal does not exist."))

        # Auto-ensure outbound payment method line has a payment_account_id configured
        fallback_acc = journal.default_account_id or self.env.company.transfer_account_id
        for m in journal.outbound_payment_method_line_ids:
            if not m.payment_account_id and fallback_acc:
                m.payment_account_id = fallback_acc

        pay_amount = float(amount)

        # Partner for petty cash payment
        target_partner = False
        if payee and payee.strip():
            target_partner = self.env['res.partner'].search([('name', 'ilike', payee.strip())], limit=1)
            if not target_partner:
                target_partner = self.env['res.partner'].create({
                    'name': payee.strip(),
                    'supplier_rank': 1,
                    'is_company': False,
                })
        if not target_partner:
            target_partner = self.env.company.partner_id

        # Format clear descriptive memo
        memo_parts = []
        if category:
            memo_parts.append(f"[{category}]")
        memo_parts.append(description or "Petty Cash Office Expense")
        if payee:
            memo_parts.append(f"- Paid to: {payee}")
        full_memo = " ".join(memo_parts)

        pay_method_line = journal.outbound_payment_method_line_ids[:1]
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': target_partner.id,
            'amount': pay_amount,
            'journal_id': journal.id,
            'payment_method_line_id': pay_method_line.id if pay_method_line else False,
            'date': fields.Date.today(),
            'memo': full_memo,
        })
        payment.action_post()

        # Recalculate remaining journal balance
        new_bal = 0.0
        accts = journal.default_account_id
        for m in (journal.inbound_payment_method_line_ids + journal.outbound_payment_method_line_ids):
            if m.payment_account_id:
                accts |= m.payment_account_id
        if accts:
            lines = self.env['account.move.line'].search([
                ('account_id', 'in', accts.ids),
                ('parent_state', '=', 'posted'),
                '|',
                ('account_id', '=', journal.default_account_id.id),
                ('journal_id', '=', journal.id)
            ])
            new_bal = sum(lines.mapped('balance'))

        curr_symbol = self.env.company.currency_id.symbol or '৳'
        return {
            'status': 'success',
            'message': _("Petty cash voucher %s of %s %s recorded successfully. Remaining drawer balance: %s %s.") % (
                payment.name, curr_symbol, f"{pay_amount:,.2f}", curr_symbol, f"{new_bal:,.2f}"
            ),
            'payment_id': payment.id,
            'payment_name': payment.name,
            'new_balance': new_bal,
            'new_balance_formatted': f"{curr_symbol} {new_bal:,.2f}",
        }

    @api.model
    def action_export_debtors_xlsx(self, hall_id=False, period='this_month'):
        """
        Exports the overdue residents / debtors ledger into a styled, professional Excel (XLSX) workbook.
        """
        import io
        import base64
        import xlsxwriter

        company = self.env.company
        today = fields.Date.today()
        curr_symbol = company.currency_id.symbol or '৳'

        domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ['not_paid', 'partial']),
            ('amount_residual', '>', 0),
            ('company_id', '=', company.id),
        ]
        if hall_id and hall_id != 'all' and str(hall_id).isdigit():
            if 'dsl_sl_id' in self.env['account.move']._fields:
                domain.append(('dsl_sl_id', '=', int(hall_id)))
            elif 'sl_id' in self.env['account.move']._fields:
                domain.append(('sl_id', '=', int(hall_id)))

        invoices = self.env['account.move'].search(domain)
        debtors_map = {}
        for inv in invoices:
            p = inv.partner_id
            if not p:
                continue
            due_d = inv.invoice_date_due or inv.invoice_date or today
            days_overdue = max(0, (today - due_d).days)
            if p.id not in debtors_map:
                student = False
                if 'dsl.student' in self.env:
                    student = self.env['dsl.student'].search([('partner_id', '=', p.id)], limit=1)

                hall_name = ""
                room_name = ""
                if student and 'dsl.sl.allocation.request' in self.env:
                    alloc = self.env['dsl.sl.allocation.request'].search([
                        ('student_id', '=', student.id),
                        ('state', 'in', ['provost_approved', 'sl_recommended', 'accounts_recommended', 'requested'])
                    ], limit=1, order='id desc')
                    if alloc:
                        hall_name = alloc.sl_id.name if alloc.sl_id else ""
                        room_name = alloc.room_id.name if alloc.room_id else ""

                debtors_map[p.id] = {
                    'name': p.name,
                    'student_id': (student.student_id_string or student.code or '') if student else '',
                    'reg_no': (student.student_registration_no or '') if student else '',
                    'hall_name': hall_name,
                    'room_name': room_name,
                    'phone': p.phone or p.mobile or '',
                    'total_due': 0.0,
                    'max_days_overdue': 0,
                    'invoice_count': 0,
                }
            debtors_map[p.id]['total_due'] += inv.amount_residual
            debtors_map[p.id]['invoice_count'] += 1
            if days_overdue > debtors_map[p.id]['max_days_overdue']:
                debtors_map[p.id]['max_days_overdue'] = days_overdue

        debtors_list = list(debtors_map.values())
        debtors_list.sort(key=lambda d: d['total_due'], reverse=True)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Resident Debtors')

        title_fmt = workbook.add_format({
            'bold': True, 'font_size': 14, 'font_color': '#0B5DB5',
            'align': 'left', 'valign': 'vcenter'
        })
        subtitle_fmt = workbook.add_format({
            'font_size': 9, 'font_color': '#64748B', 'italic': True
        })
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#0B5DB5', 'font_color': '#FFFFFF',
            'align': 'center', 'valign': 'vcenter', 'border': 1, 'font_size': 10
        })
        cell_fmt = workbook.add_format({
            'border': 1, 'valign': 'vcenter', 'font_size': 9
        })
        cell_center = workbook.add_format({
            'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_size': 9
        })
        curr_fmt = workbook.add_format({
            'border': 1, 'align': 'right', 'valign': 'vcenter', 'num_format': '#,##0.00',
            'font_size': 9, 'bold': True, 'font_color': '#DC2626'
        })
        total_curr_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#F1F5F9', 'align': 'right',
            'valign': 'vcenter', 'num_format': '#,##0.00', 'font_size': 10, 'font_color': '#0B5DB5'
        })
        total_label_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#F1F5F9', 'align': 'right',
            'valign': 'vcenter', 'font_size': 10
        })
        risk_crit_fmt = workbook.add_format({
            'border': 1, 'bg_color': '#FEE2E2', 'font_color': '#991B1B', 'bold': True,
            'align': 'center', 'valign': 'vcenter', 'font_size': 9
        })
        risk_high_fmt = workbook.add_format({
            'border': 1, 'bg_color': '#FEF3C7', 'font_color': '#92400E', 'bold': True,
            'align': 'center', 'valign': 'vcenter', 'font_size': 9
        })
        risk_mod_fmt = workbook.add_format({
            'border': 1, 'bg_color': '#EFF6FF', 'font_color': '#1E40AF',
            'align': 'center', 'valign': 'vcenter', 'font_size': 9
        })

        worksheet.write(0, 0, f"{company.name} - Outstanding Resident Debtors Ledger", title_fmt)
        worksheet.write(1, 0, f"Generated on: {today.strftime('%d %B %Y')} | Currency: {curr_symbol}", subtitle_fmt)
        worksheet.set_row(0, 24)
        worksheet.set_row(1, 16)
        worksheet.set_row(3, 24)

        headers = [
            'Sl', 'Resident Name', 'Student ID', 'Registration No',
            'Residence / Hall', 'Room', 'Contact Phone',
            'Open Invoices', 'Days Overdue', 'Risk Level', f'Total Outstanding ({curr_symbol})'
        ]
        for col_idx, h in enumerate(headers):
            worksheet.write(3, col_idx, h, header_fmt)

        row_idx = 4
        for idx, d in enumerate(debtors_list, start=1):
            worksheet.set_row(row_idx, 20)
            worksheet.write(row_idx, 0, idx, cell_center)
            worksheet.write(row_idx, 1, d['name'], cell_fmt)
            worksheet.write(row_idx, 2, d['student_id'] or '-', cell_center)
            worksheet.write(row_idx, 3, d['reg_no'] or '-', cell_center)
            worksheet.write(row_idx, 4, d['hall_name'] or '-', cell_fmt)
            worksheet.write(row_idx, 5, d['room_name'] or '-', cell_center)
            worksheet.write(row_idx, 6, d['phone'] or '-', cell_center)
            worksheet.write(row_idx, 7, d['invoice_count'], cell_center)
            worksheet.write(row_idx, 8, f"{d['max_days_overdue']} days", cell_center)

            if d['max_days_overdue'] > 60:
                risk_str = "Critical 60d+"
                r_fmt = risk_crit_fmt
            elif d['max_days_overdue'] > 30:
                risk_str = "High 30d+"
                r_fmt = risk_high_fmt
            else:
                risk_str = "Normal"
                r_fmt = risk_mod_fmt

            worksheet.write(row_idx, 9, risk_str, r_fmt)
            worksheet.write(row_idx, 10, d['total_due'], curr_fmt)
            row_idx += 1

        worksheet.set_row(row_idx, 22)
        worksheet.merge_range(row_idx, 0, row_idx, 9, "Total Outstanding Receivables:", total_label_fmt)
        if row_idx > 4:
            worksheet.write_formula(row_idx, 10, f"=SUM(K5:K{row_idx})", total_curr_fmt)
        else:
            worksheet.write(row_idx, 10, 0.0, total_curr_fmt)

        col_widths = [6, 26, 15, 16, 24, 10, 16, 14, 15, 16, 22]
        for c_idx, w in enumerate(col_widths):
            worksheet.set_column(c_idx, c_idx, w)

        workbook.close()
        output.seek(0)
        file_content = base64.b64encode(output.read()).decode()

        return {
            'file_content': file_content,
            'file_name': f"Resident_Debtors_{today.strftime('%Y_%m_%d')}.xlsx",
            'file_type': 'xlsx',
        }

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _get_period_date_range(self, period, date_from, date_to, today):
        if period == 'today':
            return today, today
        elif period == 'this_week':
            start = today - timedelta(days=today.weekday())
            return start, start + timedelta(days=6)
        elif period == 'this_month':
            start = today.replace(day=1)
            end = (start + relativedelta(months=1)) - timedelta(days=1)
            return start, end
        elif period == 'this_quarter':
            q_month = ((today.month - 1) // 3) * 3 + 1
            start = today.replace(month=q_month, day=1)
            end = (start + relativedelta(months=3)) - timedelta(days=1)
            return start, end
        elif period == 'this_year':
            start = today.replace(month=1, day=1)
            end = today.replace(month=12, day=31)
            return start, end
        elif period == 'custom' and date_from and date_to:
            try:
                start = fields.Date.from_string(date_from)
                end = fields.Date.from_string(date_to)
                return start, end
            except Exception:
                pass
        start = today.replace(day=1)
        end = (start + relativedelta(months=1)) - timedelta(days=1)
        return start, end
