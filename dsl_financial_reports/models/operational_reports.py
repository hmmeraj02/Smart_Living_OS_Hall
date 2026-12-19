# -*- coding: utf-8 -*-
"""Cash-basis register and chronological ledgers shared by screen/PDF/XLSX.

Opening always stops strictly before date_from. No future opening journal is
moved backwards in time. ORM queries respect accounting record rules.
"""
from collections import defaultdict
from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError

OP_KINDS = ('payment_register', 'cash_book', 'gl_group')


class DslOperationalReports(models.AbstractModel):
    _inherit = 'dsl.fin.report'

    @api.model
    def get_options(self):
        result = super().get_options()
        accounts = self.env['account.account'].with_context(active_test=False).search([
            ('company_ids', 'in', self.env.companies.ids)], order='code')
        journals = self.env['account.journal'].search([
            ('company_id', 'in', self.env.companies.ids), ('type', 'in', ['cash', 'bank'])], order='name')
        result.update(
            accounts=[{'id': a.id, 'name': '%s %s' % (a.code, a.name), 'cash': a.account_type == 'asset_cash'} for a in accounts],
            cash_journals=[{'id': j.id, 'name': j.name, 'type': j.type} for j in journals],
            account_groups=[{'id': g.id, 'name': g.display_name} for g in self.env['account.group'].search([
                ('company_id', 'in', self.env.companies.ids)])],
            account_categories=[{'id': k, 'name': v} for k, v in self.env['account.account']._fields['account_type']._description_selection(self.env)],
        )
        return result

    def _op_filters(self, filters):
        raw = dict(filters or {})
        if raw.get('date_from') and raw.get('date_to') and fields.Date.to_date(raw['date_from']) > fields.Date.to_date(raw['date_to']):
            raise UserError(_('Start date must be on or before end date.'))
        f = self._normalize_filters(raw)
        f.update({key: raw.get(key) for key in ('book_type', 'group_by', 'detail', 'category')})
        for key in ('account_ids', 'group_ids'):
            f[key] = [int(v) for v in raw.get(key, []) if v]
        f['journal_id'] = int(raw.get('journal_id') or 0)
        f['partner_id'] = int(raw.get('partner_id') or 0)
        f['opening_bf'] = False
        if len(self.env.companies.mapped('currency_id')) > 1:
            raise UserError(_('Select companies using the same currency for this report.'))
        return f

    def _op_accounts(self, kind, f):
        domain = [('company_ids', 'in', f['company_ids'])]
        if kind != 'gl_group':
            domain.append(('account_type', '=', 'asset_cash'))
            journals = self.env['account.journal'].search([
                ('company_id', 'in', f['company_ids']), ('type', 'in', ['cash', 'bank'])])
            if f['journal_id']:
                journal = journals.filtered(lambda j: j.id == f['journal_id'])
                if not journal:
                    raise UserError(_('Select an accessible cash or bank journal.'))
                domain.append(('id', 'in', journal.default_account_id.ids))
            elif f.get('book_type') in ('cash', 'bank'):
                ids = journals.filtered(lambda j: j.type == f['book_type']).default_account_id.ids
                domain.append(('id', 'in', ids))
        if f['account_ids']:
            domain.append(('id', 'in', f['account_ids']))
        if kind == 'gl_group' and f['group_ids']:
            domain.append(('group_id', 'child_of', f['group_ids']))
        if kind == 'gl_group' and f.get('category'):
            domain.append(('account_type', '=', f['category']))
        return self.env['account.account'].with_context(active_test=False).search(domain, order='code')

    def _op_domain(self, f, accounts):
        domain = [('company_id', 'in', f['company_ids']), ('account_id', 'in', accounts.ids),
                  ('parent_state', 'in', ['posted'] if f['posted_only'] else ['posted', 'draft'])]
        if f['hall_ids']:
            if f['include_unassigned']:
                domain += ['|', ('dsl_hall_id', 'in', f['hall_ids']), ('dsl_hall_id', '=', False)]
            else:
                domain.append(('dsl_hall_id', 'in', f['hall_ids']))
        if f['partner_id']:
            domain.append(('partner_id', '=', f['partner_id']))
        return domain

    def _op_table(self, kind, f):
        title = {'payment_register': _('Receipt and Payment Register'), 'cash_book': _('Cash / Bank / Day Book'),
                 'gl_group': _('General Ledger (Group / Category)')}[kind]
        meta = self._envelope('gl', f, self._periods('gl', f), [], [])
        return {'kind': kind, 'title': title, 'company': meta['company'], 'currency': meta['currency_name'],
                'subtitle': meta['subtitle'], 'halls_text': meta['halls_text'], 'posted_only': f['posted_only'],
                'headers': [], 'rows': [], 'num_start': 2, 'pct_cols': [],
                'opening_date': fields.Date.to_string(f['date_from'] - timedelta(days=1)),
                'note': _('Opening = closing balance through the day before the selected start date. Amounts are in company currency.')}

    @api.model
    def get_operational(self, kind, filters=None):
        self._check_access_rights_fin()
        if kind not in OP_KINDS:
            raise UserError(_('Unknown operational report.'))
        f = self._op_filters(filters)
        accounts = self._op_accounts(kind, f)
        domain = self._op_domain(f, accounts)
        AML = self.env['account.move.line']
        before = AML._read_group(domain + [('date', '<', f['date_from'])], ['account_id'], ['balance:sum'])
        opening = {a.id: b for a, b in before}
        lines = AML.search(domain + [('date', '>=', f['date_from']), ('date', '<=', f['date_to'])], order='date, id')
        table = self._op_table(kind, f)
        if kind == 'payment_register':
            return self._op_register(table, f, accounts, opening, lines)
        return self._op_ledger(table, f, accounts, opening, lines, kind)

    def _op_register(self, table, f, accounts, opening, lines):
        table.update(headers=[_('Code'), _('Description'), _('Amount')], num_start=2)
        rows = table['rows']
        def row(label, amount='', code='', cls='account', lvl=0, account_id=False):
            rows.append({'cells': [code, label, amount], 'cls': cls, 'lvl': lvl, 'account_id': account_id})
        bank_accounts = set(self.env['account.journal'].search([
            ('company_id', 'in', f['company_ids']), ('type', '=', 'bank')]).default_account_id.ids)
        def balance_section(label, amounts):
            row(label, cls='group')
            for name, bank in [(_('Cash in hand'), False), (_('Cash at bank'), True)]:
                subset = accounts.filtered(lambda a: (a.id in bank_accounts) == bank)
                total = sum(amounts.get(a.id, 0.0) for a in subset)
                row(name, total, cls='layer')
                for a in subset:
                    value = amounts.get(a.id, 0.0)
                    if f['show_zero'] or abs(value) >= .005:
                        row(a.name, value, a.code, lvl=1, account_id=a.id)
            total = sum(amounts.values())
            row(_('Total %s') % label, total, cls='subtotal')
            return total
        opening_total = balance_section(_('Opening Balance'), opening)
        by_move = defaultdict(list)
        closing = dict(opening)
        for line in lines:
            by_move[line.move_id.id].append(line)
            closing[line.account_id.id] = closing.get(line.account_id.id, 0.0) + line.balance
        # Fetch all counterparts in one query, rather than one query per cash line.
        other_lines = self.env['account.move.line'].search([('move_id', 'in', list(by_move))])
        counterparts = defaultdict(list)
        selected_ids = set(lines.ids)
        for line in other_lines:
            if line.id not in selected_ids:
                counterparts[line.move_id.id].append(line)
        received, paid = defaultdict(float), defaultdict(float)
        account_meta = {}
        adjustments = 0.0
        mixed = False
        for move_id, cash_lines in by_move.items():
            debit, credit = sum(l.debit for l in cash_lines), sum(l.credit for l in cash_lines)
            if cash_lines[0].journal_id.dsl_is_opening:
                adjustments += debit - credit
                continue
            others = counterparts[move_id]
            credits, debits = sum(l.credit for l in others), sum(l.debit for l in others)
            if abs((debit - credit) - (credits - debits)) > .01:
                raise UserError(_('A cash entry is unbalanced or its counterparts are inaccessible. Review entry %s.') % cash_lines[0].move_id.display_name)
            receipt, payment = min(debit, credits), min(credit, debits)
            mixed |= bool(debits and credits)
            # Only external cash movements are classified. Pure internal transfers
            # cancel. Mixed entries allocate cash proportionally to counterpart sides.
            for line in others:
                aid = line.account_id.id
                account_meta[aid] = line.account_id
                if credits:
                    received[aid] += receipt * line.credit / credits
                if debits:
                    paid[aid] += payment * line.debit / debits
        def flow_section(label, amounts):
            row(label, cls='group')
            for aid in sorted(amounts, key=lambda aid: account_meta[aid].code or ''):
                if abs(amounts[aid]) >= .005 or f['show_zero']:
                    a = account_meta[aid]
                    row(a.name, amounts[aid], a.code)
            total = sum(amounts.values())
            row(_('Total %s') % label, total, cls='subtotal')
            return total
        receipts = flow_section(_('Receive'), received)
        if abs(adjustments) >= .005:
            row(_('Opening journal movements within selected period'), adjustments, cls='subtotal')
        available = opening_total + receipts + adjustments
        row(_('Total Cash Available'), available, cls='total')
        payments = flow_section(_('Payment'), paid)
        closing_total = balance_section(_('Closing Balance'), closing)
        row(_('Reconciliation: payment + closing balance'), payments + closing_total, cls='total')
        difference = available - payments - closing_total
        table.update(balanced=abs(difference) < .01, summary={'opening': opening_total, 'received': receipts,
            'paid': payments, 'closing': closing_total, 'adjustments': adjustments, 'difference': difference})
        table['note'] += ' ' + _('Pure internal cash/bank transfers are excluded from receipts and payments. In-period opening journal entries are shown separately.')
        if mixed:
            table['note'] += ' ' + _('Cash in mixed journal entries is allocated proportionally to counterpart debit/credit lines.')
        return table

    def _op_ledger(self, table, f, accounts, opening, lines, kind):
        table.update(headers=[_('Date'), _('Journal'), _('Entry'), _('Partner'), _('Reference'), _('Debit'), _('Credit'), _('Balance')], num_start=5)
        rows = table['rows']
        def add(label, dr='', cr='', balance='', cls='account', line=None, lvl=0, account=None):
            cells = ['', '', '', '', label, dr, cr, balance]
            if line:
                cells[:5] = [fields.Date.to_string(line.date), line.journal_id.code, line.move_id.name,
                             line.partner_id.name or '', line.move_id.ref or line.name or '']
            rows.append({'cells': cells, 'cls': cls, 'lvl': lvl, 'move_id': line.move_id.id if line else False,
                         'account_id': account.id if account else False})
        total_open = sum(opening.values())
        total_debit, total_credit = sum(lines.mapped('debit')), sum(lines.mapped('credit'))
        if kind == 'cash_book':
            table['title'] = {'cash': _('Cash Book'), 'bank': _('Bank Book')}.get(f.get('book_type'), _('Day Book — Cash & Bank'))
            names = ', '.join(accounts.mapped('name'))
            table['scope'] = names or _('No matching cash/bank accounts')
            balance = total_open
            add(_('Opening Balance'), balance=balance, cls='subtotal')
            for line in lines:
                balance += line.balance
                add('', line.debit, line.credit, balance, line=line)
            add(_('Period movement'), total_debit, total_credit, total_debit-total_credit, cls='subtotal')
            add(_('Closing Balance'), balance=balance, cls='total')
        else:
            mode = f.get('group_by') or 'layer'
            categories = dict(self.env['account.account']._fields['account_type']._description_selection(self.env))
            by_acc = defaultdict(list)
            for line in lines:
                by_acc[line.account_id.id].append(line)
            buckets = defaultdict(list)
            for account in accounts:
                if not f['show_zero'] and not by_acc[account.id] and abs(opening.get(account.id, 0)) < .005:
                    continue
                if mode == 'category':
                    group = categories.get(account.account_type, _('Other'))
                elif mode == 'group':
                    group = account.group_id.display_name or _('Ungrouped accounts')
                elif mode == 'account':
                    group = _('Accounts')
                else:
                    group = account.dsl_layer_id.display_name or _('Unmapped reporting layer')
                buckets[group].append(account)
            for group, group_accounts in sorted(buckets.items()):
                add(group, cls='group')
                gd = gc = gb = 0.0
                for account in group_accounts:
                    balance = opening.get(account.id, 0.0)
                    add('%s %s' % (account.code, account.name), cls='layer', account=account)
                    add(_('Opening Balance'), balance=balance, cls='subtotal', lvl=1)
                    dr = cr = 0.0
                    for line in by_acc[account.id]:
                        dr += line.debit; cr += line.credit; balance += line.balance
                        if f.get('detail') != 'summary':
                            add('', line.debit, line.credit, balance, line=line, lvl=1)
                    add(_('Closing Balance'), dr, cr, balance, cls='subtotal', lvl=1)
                    gd += dr; gc += cr; gb += balance
                add(_('Group Total'), gd, gc, gb, cls='total')
            add(_('Grand Total'), total_debit, total_credit, total_open+total_debit-total_credit, cls='total')
        table['summary'] = {'opening': total_open, 'debit': total_debit, 'credit': total_credit,
                            'closing': total_open+total_debit-total_credit}
        return table
