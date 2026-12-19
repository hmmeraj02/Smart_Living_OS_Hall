# -*- coding: utf-8 -*-
"""Data service of the "Accounts MIS" landing page.

One read-only RPC that gives the accountant the whole money picture on a single screen:
where the money is (cash / bank / mobile accounts), what is owed to us, what we owe,
income vs expense, budget use and the latest movements.

Nothing here writes data. Heavy figures are aggregated in SQL / read_group.
"""
import logging
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

INCOME_TYPES = ('income', 'income_other')
EXPENSE_TYPES = ('expense', 'expense_depreciation', 'expense_direct_cost')
MOBILE_WORDS = ('bkash', 'nagad', 'rocket', 'cellfin', 'card', 'online', 'ssl', 'gateway')


class DslSlAccountantMis(models.AbstractModel):
    _inherit = 'dsl.sl.accountant.dashboard'

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _mis_pay_states(self):
        sel = dict(self.env['account.payment']._fields['state'].selection)
        return ['paid', 'in_process'] if 'paid' in sel else ['posted']

    def _mis_method(self, journal):
        name = (journal.name or '').lower()
        if journal.type == 'cash':
            return 'Cash'
        if any(w in name for w in MOBILE_WORDS):
            return 'Mobile / Card'
        return 'Bank'

    def _mis_account_cards(self, company, curr):
        """Every bank / cash journal with its real ledger balance."""
        Line = self.env['account.move.line']
        cards = []
        journals = self.env['account.journal'].search([
            ('type', 'in', ['bank', 'cash']), ('company_id', '=', company.id)])
        for j in journals:
            accts = j.default_account_id
            for m in (j.inbound_payment_method_line_ids + j.outbound_payment_method_line_ids):
                if m.payment_account_id:
                    accts |= m.payment_account_id
            balance = 0.0
            if accts:
                res = Line._read_group(
                    [('account_id', 'in', accts.ids), ('parent_state', '=', 'posted'),
                     '|', ('account_id', '=', j.default_account_id.id), ('journal_id', '=', j.id)],
                    [], ['balance:sum'])
                balance = res[0][0] or 0.0
            cards.append({
                'id': j.id,
                'name': j.name,
                'code': j.code,
                'type': j.type,
                'method': self._mis_method(j),
                'balance': balance,
                'account_ids': accts.ids,
            })
        cards.sort(key=lambda c: (-abs(c['balance']), c['name'] or ''))
        return cards

    def _mis_escrow(self, company):
        dom = [('account_type', '=', 'liability_current'), ('name', 'ilike', 'deposit')]
        AA = self.env['account.account']
        if 'company_ids' in AA._fields:
            dom.append(('company_ids', 'in', company.ids))
        accts = AA.search(dom)
        if not accts:
            return 0.0
        res = self.env['account.move.line']._read_group(
            [('account_id', 'in', accts.ids), ('parent_state', '=', 'posted')], [], ['balance:sum'])
        return max(0.0, -(res[0][0] or 0.0))

    # ------------------------------------------------------------------
    # main RPC
    # ------------------------------------------------------------------
    @api.model
    def get_accounts_mis_data(self, hall_id='all', period='this_month'):
        self._check_account_admin_access()
        today = fields.Date.today()
        company = self.env.company
        curr = company.currency_id.symbol or '৳'
        start_date, end_date = self._get_period_date_range(period, False, False, today)

        # hall_id may be 'all', one id, or a list of ids (multi-select). `hall` is the
        # cleaned list of ids; an empty list means every residence.
        raw = hall_id if isinstance(hall_id, (list, tuple, set)) else [hall_id]
        hall = []
        for h in raw:
            if h and str(h) != 'all':
                try:
                    hall.append(int(h))
                except (TypeError, ValueError):
                    continue
        hall = sorted(set(hall))

        halls = []
        if 'dsl.sl' in self.env:
            halls = self.env['dsl.sl'].search_read([('active', '=', True)], ['id', 'name'], order='name asc')

        Move = self.env['account.move']
        Pay = self.env['account.payment']
        pay_states = self._mis_pay_states()
        out = {
            'company_name': company.name,
            'currency_symbol': curr,
            'today_str': today.strftime('%A, %d %B %Y'),
            'period_label': '%s to %s' % (start_date, end_date),
            'halls': halls,
            'hall_scope': hall,
        }

        # 1. Where the money is --------------------------------------------------
        try:
            cards = self._mis_account_cards(company, curr)
        except Exception as e:  # keep the page alive if one block fails
            _logger.warning("MIS accounts block failed: %s", e)
            cards = []
        total_liquidity = sum(c['balance'] for c in cards)
        try:
            escrow = self._mis_escrow(company)
        except Exception as e:
            _logger.warning("MIS escrow block failed: %s", e)
            escrow = 0.0
        by_method = {}
        for c in cards:
            by_method[c['method']] = by_method.get(c['method'], 0.0) + c['balance']
        out['accounts'] = cards
        out['liquidity'] = {
            'total': total_liquidity,
            'escrow': escrow,
            'free': total_liquidity - escrow,
            'by_method': [{'label': k, 'value': v} for k, v in by_method.items() if v],
        }

        # 2. Receivable (students) ----------------------------------------------
        recv_dom = [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                    ('payment_state', 'in', ['not_paid', 'partial']), ('amount_residual', '>', 0),
                    ('company_id', '=', company.id)]
        if hall:
            recv_dom.append(('dsl_hall_id', 'in', hall))
        receivable = overdue = 0.0
        overdue_partners = 0
        top_debtors = []
        try:
            receivable = (Move._read_group(recv_dom, [], ['amount_residual:sum']) or [(0.0,)])[0][0] or 0.0
            od_dom = recv_dom + [('invoice_date_due', '<', today)]
            overdue = (Move._read_group(od_dom, [], ['amount_residual:sum']) or [(0.0,)])[0][0] or 0.0
            overdue_partners = len(Move._read_group(od_dom, ['partner_id'], ['__count']))
            for partner, amount in Move._read_group(
                    recv_dom, ['partner_id'], ['amount_residual:sum'],
                    order='amount_residual:sum desc', limit=6):
                top_debtors.append({'partner_id': partner.id, 'name': partner.name or '—', 'due': amount})
        except Exception as e:
            _logger.warning("MIS receivable block failed: %s", e)

        draft_invoices = Move.search_count([('move_type', '=', 'out_invoice'), ('state', '=', 'draft'),
                                            ('company_id', '=', company.id)])

        # 3. Payables (vendors + utility) ---------------------------------------
        pay_dom = [('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
                   ('payment_state', 'in', ['not_paid', 'partial']), ('amount_residual', '>', 0),
                   ('company_id', '=', company.id)]
        if hall:
            pay_dom.append(('dsl_hall_id', 'in', hall))
        vendor_payable = vendor_overdue = due_week = 0.0
        try:
            vendor_payable = (Move._read_group(pay_dom, [], ['amount_residual:sum']) or [(0.0,)])[0][0] or 0.0
            vendor_overdue = (Move._read_group(pay_dom + [('invoice_date_due', '<', today)], [],
                                               ['amount_residual:sum']) or [(0.0,)])[0][0] or 0.0
            due_week = (Move._read_group(
                pay_dom + [('invoice_date_due', '>=', today),
                           ('invoice_date_due', '<=', today + timedelta(days=7))],
                [], ['amount_residual:sum']) or [(0.0,)])[0][0] or 0.0
        except Exception as e:
            _logger.warning("MIS payables block failed: %s", e)

        utility_pending_count = 0
        utility_pending_amount = 0.0
        if 'dsl.sl.utility.bill' in self.env:
            try:
                u_dom = [('state', 'in', ['draft', 'confirmed', 'feedback'])]
                if hall:
                    u_dom.append(('sl_id', 'in', hall))
                bills = self.env['dsl.sl.utility.bill'].search(u_dom)
                utility_pending_count = len(bills)
                utility_pending_amount = sum(
                    (getattr(b, 'bill_amount', 0.0) or getattr(b, 'total_amount', 0.0) or 0.0) for b in bills)
            except Exception as e:
                _logger.warning("MIS utility block failed: %s", e)

        # 4. Collections & payments (company wide) -------------------------------
        def pay_sum(ptype, d1, d2):
            dom = [('payment_type', '=', ptype), ('state', 'in', pay_states),
                   ('company_id', '=', company.id), ('date', '>=', d1), ('date', '<=', d2)]
            return (Pay._read_group(dom, [], ['amount:sum']) or [(0.0,)])[0][0] or 0.0

        collected_today = collected_period = paid_period = 0.0
        daily = []
        coll_by_method = {}
        recent_in, recent_out = [], []
        try:
            collected_today = pay_sum('inbound', today, today)
            collected_period = pay_sum('inbound', start_date, end_date)
            paid_period = pay_sum('outbound', start_date, end_date)
            first_day = today - timedelta(days=13)
            rows = Pay._read_group(
                [('payment_type', '=', 'inbound'), ('state', 'in', pay_states),
                 ('company_id', '=', company.id), ('date', '>=', first_day), ('date', '<=', today)],
                ['date:day'], ['amount:sum'])
            per_day = {d.date() if hasattr(d, 'date') else d: v for d, v in rows}
            for i in range(14):
                d = first_day + timedelta(days=i)
                daily.append({'label': d.strftime('%d %b'), 'value': per_day.get(d, 0.0)})
            for p in Pay.search([('payment_type', '=', 'inbound'), ('state', 'in', pay_states),
                                 ('company_id', '=', company.id),
                                 ('date', '>=', start_date), ('date', '<=', end_date)]):
                m = self._mis_method(p.journal_id)
                coll_by_method[m] = coll_by_method.get(m, 0.0) + p.amount
            for p in Pay.search([('payment_type', '=', 'inbound'), ('state', 'in', pay_states),
                                 ('company_id', '=', company.id)], limit=8, order='date desc, id desc'):
                recent_in.append({'id': p.id, 'name': p.name or '', 'partner': p.partner_id.name or '—',
                                  'journal': p.journal_id.name, 'amount': p.amount, 'date': str(p.date or '')})
            for p in Pay.search([('payment_type', '=', 'outbound'), ('state', 'in', pay_states),
                                 ('company_id', '=', company.id)], limit=8, order='date desc, id desc'):
                recent_out.append({'id': p.id, 'name': p.name or '', 'partner': p.partner_id.name or '—',
                                   'journal': p.journal_id.name, 'amount': p.amount, 'date': str(p.date or '')})
        except Exception as e:
            _logger.warning("MIS collections block failed: %s", e)

        # 5. Income vs expense (opening journals excluded) -----------------------
        trend, expense_cats = [], []
        income_period = expense_period = 0.0
        try:
            cr = self.env.cr
            lang = self.env.user.lang or 'en_US'
            hall_sql = " AND l.dsl_hall_id IN %(hall)s" if hall else ""
            base = """
                FROM account_move_line l
                JOIN account_account a ON a.id = l.account_id
                JOIN account_journal j ON j.id = l.journal_id
               WHERE l.parent_state = 'posted' AND l.company_id = %(company)s
                 AND NOT COALESCE(j.dsl_is_opening, FALSE)""" + hall_sql
            first_month = today.replace(day=1) - relativedelta(months=5)
            cr.execute("""
                SELECT to_char(date_trunc('month', l.date), 'YYYY-MM') AS m,
                       SUM(CASE WHEN a.account_type IN %(inc)s THEN -l.balance ELSE 0 END) AS inc,
                       SUM(CASE WHEN a.account_type IN %(exp)s THEN l.balance ELSE 0 END) AS exp
                """ + base + """ AND l.date >= %(d1)s AND l.date <= %(d2)s
              GROUP BY 1 ORDER BY 1""", {
                'inc': INCOME_TYPES, 'exp': EXPENSE_TYPES, 'company': company.id, 'hall': tuple(hall) or (0,),
                'd1': first_month, 'd2': today})
            got = {r[0]: (r[1] or 0.0, r[2] or 0.0) for r in cr.fetchall()}
            for i in range(6):
                m = first_month + relativedelta(months=i)
                inc, exp = got.get(m.strftime('%Y-%m'), (0.0, 0.0))
                trend.append({'label': m.strftime('%b'), 'income': inc, 'expense': exp})

            cr.execute("""
                SELECT SUM(CASE WHEN a.account_type IN %(inc)s THEN -l.balance ELSE 0 END),
                       SUM(CASE WHEN a.account_type IN %(exp)s THEN l.balance ELSE 0 END)
                """ + base + """ AND l.date >= %(d1)s AND l.date <= %(d2)s""", {
                'inc': INCOME_TYPES, 'exp': EXPENSE_TYPES, 'company': company.id, 'hall': tuple(hall) or (0,),
                'd1': start_date, 'd2': end_date})
            r = cr.fetchone()
            income_period, expense_period = (r[0] or 0.0), (r[1] or 0.0)

            cr.execute("""
                SELECT COALESCE(a.name->>%(lang)s, a.name->>'en_US') AS name, SUM(l.balance) AS amt
                """ + base + """ AND a.account_type IN %(exp)s AND l.date >= %(d1)s AND l.date <= %(d2)s
              GROUP BY 1 HAVING SUM(l.balance) > 0 ORDER BY 2 DESC LIMIT 7""", {
                'lang': lang, 'exp': EXPENSE_TYPES, 'company': company.id, 'hall': tuple(hall) or (0,),
                'd1': start_date, 'd2': end_date})
            expense_cats = [{'label': r[0] or '—', 'value': r[1]} for r in cr.fetchall()]
        except Exception as e:
            _logger.warning("MIS income/expense block failed: %s", e)

        # 6. Budget vs actual per cost center -----------------------------------
        budget_rows = []
        try:
            if 'dsl.bb.panel' in self.env:
                rows = self.env['dsl.bb.panel'].get_budget_vs_actual({'hall_ids': hall})
                rows = [r for r in rows if r['budget'] or r['bills'] or r['advance']]
                rows.sort(key=lambda r: -(r['used_pct'] or 0))
                budget_rows = rows[:8]
        except Exception as e:
            _logger.warning("MIS budget block failed: %s", e)

        # 7. Work waiting for accounts ------------------------------------------
        clearances = 0
        for model in ('dsl.sl.allocation.request', 'dsl.sl.allocation.renew', 'dsl.sl.allocation.cancel'):
            if model in self.env:
                try:
                    clearances += self.env[model].search_count([('state', '=', 'sl_recommended')])
                except Exception:
                    pass

        out.update({
            'position': {
                'receivable': receivable, 'overdue': overdue, 'overdue_partners': overdue_partners,
                'vendor_payable': vendor_payable, 'vendor_overdue': vendor_overdue, 'due_week': due_week,
                'utility_pending': utility_pending_amount,
                'payable_total': vendor_payable + utility_pending_amount,
                'collected_today': collected_today, 'collected_period': collected_period,
                'paid_period': paid_period,
                'income_period': income_period, 'expense_period': expense_period,
                'net_period': income_period - expense_period,
            },
            'attention': {
                'overdue_partners': overdue_partners, 'draft_invoices': draft_invoices,
                'clearances': clearances, 'utility_bills': utility_pending_count,
                'vendor_due_week': due_week, 'vendor_overdue': vendor_overdue,
            },
            'top_debtors': top_debtors,
            'trend': trend,
            'expense_cats': expense_cats,
            'budget': budget_rows,
            'daily': daily,
            'collection_methods': [{'label': k, 'value': v} for k, v in coll_by_method.items() if v],
            'recent_in': recent_in,
            'recent_out': recent_out,
        })
        return out
