# -*- coding: utf-8 -*-
"""Report engine of the DSL Hall Financial Reports.

Every statement is produced the same way:

1. one SQL aggregation per period (account level, hall filtered),
2. accounts are attached to their reporting layer (``dsl.coa.layer``),
3. amounts are rolled up the layer tree in Python,
4. the tree is flattened into a JSON "envelope" consumed by the OWL panel, the PDF and the XLSX export.

Nothing is stored; all statements are computed live from posted journal items.
"""
from collections import defaultdict
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

ZERO = 0.005  # amounts below half a cent are treated as zero
BIG_DEPTH = 99

KINDS = {
    'pl': 'Profit & Loss',
    'bs': 'Balance Sheet',
    'cf': 'Cash Flow Statement',
    'equity': 'Statement of Changes in Equity',
    'tb': 'Trial Balance',
    'gl': 'General Ledger',
}


def _nature_of_type(account_type):
    if not account_type:
        return False
    if account_type.startswith('asset'):
        return 'asset'
    if account_type.startswith('liability'):
        return 'liability'
    if account_type.startswith('equity'):
        return 'equity'
    if account_type.startswith('income'):
        return 'income'
    if account_type.startswith('expense'):
        return 'expense'
    return False  # off balance


def _sign(nature):
    """Multiplier turning (debit - credit) into the natural, positive-looking amount."""
    return 1.0 if nature in ('asset', 'expense') else -1.0


def _to_date(value):
    if not value:
        return False
    return value if isinstance(value, date) else fields.Date.to_date(value)


def _pct(change, prev):
    if prev is None or abs(prev) < ZERO:
        return None
    return round(change / abs(prev) * 100.0, 2)


class DslFinReport(models.AbstractModel):
    _name = 'dsl.fin.report'
    _description = 'DSL Hall Financial Report Engine'

    # ------------------------------------------------------------------
    # Access / filters
    # ------------------------------------------------------------------
    def _check_access_rights_fin(self):
        if not (self.env.user.has_group('dsl_financial_reports.group_dsl_fin_reports')
                or self.env.user.has_group('account.group_account_user')):
            raise AccessError(_("You are not allowed to open the hall financial reports."))

    def _fiscal_range(self, ref_date):
        company = self.env.company
        dates = company.compute_fiscalyear_dates(ref_date)
        return dates['date_from'], dates['date_to']

    def _normalize_filters(self, f):
        """Fill defaults and return a clean filter dict (dates as ``date``)."""
        f = dict(f or {})
        today = fields.Date.context_today(self)
        date_to = _to_date(f.get('date_to')) or today
        fy_start, _fy_end = self._fiscal_range(date_to)
        date_from = _to_date(f.get('date_from')) or fy_start
        if date_from > date_to:
            date_from, date_to = date_to, date_from
        hall_ids = [int(h) for h in (f.get('hall_ids') or []) if h]
        return {
            'date_from': date_from,
            'date_to': date_to,
            'compare': f.get('compare') or 'none',
            'hall_ids': hall_ids,
            'include_unassigned': bool(f.get('include_unassigned', True)),
            'posted_only': bool(f.get('posted_only', True)),
            'show_zero': bool(f.get('show_zero', False)),
            'opening_bf': bool(f.get('opening_bf', True)),
            'company_ids': self.env.companies.ids,
        }

    def _periods(self, kind, f):
        """Columns of time: list of dicts ``{key, label, date_from, date_to}`` (current first)."""
        d_from, d_to = f['date_from'], f['date_to']
        as_of = kind in ('bs',)
        fmt = lambda d: fields.Date.to_string(d)
        label = (_("As of %s") % d_to.strftime('%d %b %Y')) if as_of else \
            "%s – %s" % (d_from.strftime('%d %b %Y'), d_to.strftime('%d %b %Y'))
        periods = [{'key': 'p0', 'label': label, 'date_from': None if as_of else d_from, 'date_to': d_to}]
        mode = f['compare']
        if mode != 'none' and kind not in ('tb', 'gl', 'equity'):
            if mode == 'prev_year':
                p_from, p_to = d_from - relativedelta(years=1), d_to - relativedelta(years=1)
                # keep month-ends aligned (e.g. 28 Feb -> 29 Feb)
                if d_to == d_to + relativedelta(day=31):
                    p_to = p_to + relativedelta(day=31)
            else:
                days = (d_to - d_from).days + 1
                p_to, p_from = d_from - timedelta(days=1), d_from - timedelta(days=days)
                if d_from == d_from + relativedelta(day=1) and d_to == d_to + relativedelta(day=31):
                    months = (d_to.year - d_from.year) * 12 + d_to.month - d_from.month + 1
                    p_from = d_from - relativedelta(months=months)
                    p_to = d_from - timedelta(days=1)
            plabel = (_("As of %s") % p_to.strftime('%d %b %Y')) if as_of else \
                "%s – %s" % (p_from.strftime('%d %b %Y'), p_to.strftime('%d %b %Y'))
            periods.append({'key': 'p1', 'label': plabel, 'date_from': None if as_of else p_from, 'date_to': p_to})
        for p in periods:
            p['date_from_s'] = fmt(p['date_from']) if p['date_from'] else False
            p['date_to_s'] = fmt(p['date_to'])
        return periods

    # ------------------------------------------------------------------
    # SQL helpers
    # ------------------------------------------------------------------
    def _opening_journal_ids(self):
        return self.env['account.journal'].sudo().search([('dsl_is_opening', '=', True)]).ids

    def _where(self, f, date_from, date_to, alias='l', move_alias='m', opening='all'):
        clauses = ["%s.company_id = ANY(%%s)" % alias]
        params = [f['company_ids']]
        states = ['posted'] if f['posted_only'] else ['posted', 'draft']
        clauses.append("%s.state = ANY(%%s)" % move_alias)
        params.append(states)
        if date_to:
            clauses.append("%s.date <= %%s" % alias)
            params.append(date_to)
        if date_from:
            clauses.append("%s.date >= %%s" % alias)
            params.append(date_from)
        if opening != 'all':
            ids = self._opening_journal_ids()
            if opening == 'exclude' and ids:
                clauses.append("NOT (%s.journal_id = ANY(%%s))" % move_alias)
                params.append(ids)
            elif opening == 'only':
                if ids:
                    clauses.append("%s.journal_id = ANY(%%s)" % move_alias)
                    params.append(ids)
                else:
                    clauses.append("FALSE")
        clauses.append(self._hall_clause(f, alias, params))
        return " AND ".join(c for c in clauses if c), params

    def _hall_clause(self, f, alias, params):
        halls = f['hall_ids']
        if not halls:
            return ""
        if f['include_unassigned']:
            params.append(halls)
            return "(%s.dsl_hall_id = ANY(%%s) OR %s.dsl_hall_id IS NULL)" % (alias, alias)
        params.append(halls)
        return "%s.dsl_hall_id = ANY(%%s)" % alias

    def _account_sums(self, f, date_from, date_to, opening='all', account_ids=None):
        """account_id -> (debit, credit) in company currency."""
        where, params = self._where(f, date_from, date_to, opening=opening)
        if account_ids is not None:
            where += " AND l.account_id = ANY(%s)"
            params = params + [account_ids]
        self.env['account.move.line'].flush_model(['debit', 'credit', 'date', 'account_id', 'company_id', 'dsl_hall_id'])
        self.env['account.move'].flush_model(['state'])
        self.env.cr.execute("""
            SELECT l.account_id, COALESCE(SUM(l.debit), 0), COALESCE(SUM(l.credit), 0)
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE %s
          GROUP BY l.account_id
        """ % where, params)
        return {acc: (d, c) for acc, d, c in self.env.cr.fetchall()}

    def _flow_sums(self, f, date_from, date_to, account_ids=None):
        """Movements of the period. Opening-balance journals are brought forward, not period activity."""
        return self._account_sums(f, date_from, date_to, 'exclude' if f['opening_bf'] else 'all', account_ids)

    def _before_sums(self, f, date_from, date_to, account_ids=None):
        """Balances at the start of the period, plus opening-balance journals dated inside it."""
        if not date_from:
            return {}
        res = self._account_sums(f, None, date_from - timedelta(days=1), 'all', account_ids)
        if f['opening_bf']:
            extra = self._account_sums(f, date_from, date_to, 'only', account_ids)
            merged = dict(res)
            for acc, (d, c) in extra.items():
                d0, c0 = merged.get(acc, (0.0, 0.0))
                merged[acc] = (d0 + d, c0 + c)
            return merged
        return res

    # ------------------------------------------------------------------
    # Metadata (accounts / layers)
    # ------------------------------------------------------------------
    def _accounts_meta(self):
        accounts = self.env['account.account'].sudo().with_context(active_test=False).search([])
        meta = {}
        for acc in accounts:
            nature = _nature_of_type(acc.account_type)
            meta[acc.id] = {
                'id': acc.id, 'code': acc.code or '', 'name': acc.name or '',
                'account_type': acc.account_type, 'nature': nature, 'layer_id': acc.dsl_layer_id.id or False,
            }
        return meta

    def _layers_meta(self):
        layers = self.env['dsl.coa.layer'].sudo().search([
            '|', ('company_id', '=', False), ('company_id', 'in', self.env.companies.ids)])
        meta = {}
        for l in layers:
            meta[l.id] = {
                'id': l.id, 'code': l.code, 'name': l.name, 'parent_id': l.parent_id.id or False,
                'level': l.level, 'nature': l.nature, 'cf': l.cf_activity_eff or 'operating',
                'sequence': l.sequence, 'pl_sequence': l.pl_sequence, 'pl_sub': l.pl_subtotal_label or '',
            }
        return meta

    # ------------------------------------------------------------------
    # Tree machinery
    # ------------------------------------------------------------------
    def _build_tree(self, leaves, layers, ncols):
        """Attach ``leaves`` to the layer tree and roll amounts up.

        leaves: list of dicts {key, code, name, vec, layer_id, nature, account_id}
        Returns ``nodes`` {key: node}, where node = {key, type, id, code, name, parent, children, vec, level, ...}
        """
        nodes = {}
        roots_by_nature = {}
        for lid, l in layers.items():
            nodes['L%d' % lid] = {
                'key': 'L%d' % lid, 'type': 'layer', 'layer_id': lid, 'code': l['code'], 'name': l['name'],
                'parent': ('L%d' % l['parent_id']) if l['parent_id'] in layers else None,
                'children': [], 'vec': [0.0] * ncols, 'level': l['level'], 'nature': l['nature'],
                'sequence': l['sequence'], 'cf': l['cf'], 'pl_sequence': l['pl_sequence'], 'pl_sub': l['pl_sub'],
                'account_id': False,
            }
            if not l['parent_id'] and l['nature']:
                roots_by_nature.setdefault(l['nature'], 'L%d' % lid)
        for node in nodes.values():
            if node['parent']:
                nodes[node['parent']]['children'].append(node['key'])

        for leaf in leaves:
            vec = leaf['vec']
            if not leaf.get('force') and all(abs(v) < ZERO for v in vec):
                continue
            parent = ('L%d' % leaf['layer_id']) if leaf.get('layer_id') in layers else None
            if not parent:
                nat = leaf.get('nature')
                ukey = 'U%s' % nat
                if ukey not in nodes:
                    root = roots_by_nature.get(nat)
                    nodes[ukey] = {
                        'key': ukey, 'type': 'layer', 'layer_id': False, 'code': '', 'name': _('Unclassified accounts'),
                        'parent': root, 'children': [], 'vec': [0.0] * ncols,
                        'level': (nodes[root]['level'] + 1) if root else 1, 'nature': nat, 'sequence': 9999,
                        'cf': 'operating', 'pl_sequence': 9999, 'pl_sub': '', 'account_id': False,
                    }
                    if root:
                        nodes[root]['children'].append(ukey)
                parent = ukey
            parent_node = nodes[parent]
            nodes[leaf['key']] = {
                'key': leaf['key'], 'type': 'account', 'layer_id': False, 'code': leaf.get('code', ''),
                'name': leaf['name'], 'parent': parent, 'children': [], 'vec': list(vec),
                'level': parent_node['level'] + 1, 'nature': leaf.get('nature'), 'sequence': 0,
                'account_id': leaf.get('account_id') or False, 'cf': parent_node['cf'],
                'pl_sequence': 0, 'pl_sub': '',
            }
            parent_node['children'].append(leaf['key'])

        # roll up: deepest first
        for node in sorted((n for n in nodes.values() if n['type'] == 'layer'), key=lambda n: -n['level']):
            if node['children']:
                acc = [0.0] * ncols
                for ck in node['children']:
                    child_vec = nodes[ck]['vec']
                    for i in range(ncols):
                        acc[i] += child_vec[i]
                node['vec'] = acc
        return nodes

    def _node_visible(self, nodes, node, show_zero):
        if node['type'] == 'account':
            return True
        if show_zero:
            return True
        if any(abs(v) >= ZERO for v in node['vec']):
            return True
        return any(self._node_visible(nodes, nodes[c], show_zero) for c in node['children'])

    def _emit(self, nodes, key, rows, post, lvl=0, parent=None, show_zero=False):
        """Depth-first flatten of ``key`` into envelope rows."""
        node = nodes[key]
        if not self._node_visible(nodes, node, show_zero):
            return
        kids = [c for c in node['children'] if self._node_visible(nodes, nodes[c], show_zero)]
        kids.sort(key=lambda c: (nodes[c]['type'] == 'account', nodes[c]['sequence'], nodes[c]['code'], nodes[c]['name']))
        rows.append({
            'key': key, 'parent': parent, 'lvl': lvl, 'type': node['type'], 'code': node['code'],
            'name': node['name'], 'values': post(node['vec']), 'account_id': node['account_id'],
            'layer_id': node['layer_id'], 'has_children': bool(kids),
        })
        for c in kids:
            self._emit(nodes, c, rows, post, lvl + 1, key, show_zero)

    def _post_fn(self, ncols_periods, kind_amounts=True):
        """Append change / % columns when two periods are compared."""
        if ncols_periods < 2:
            return lambda vec: [round(v, 2) for v in vec[:1]]

        def post(vec):
            cur, prev = vec[0], vec[1]
            change = cur - prev
            return [round(cur, 2), round(prev, 2), round(change, 2), _pct(change, prev)]
        return post

    def _amount_columns(self, periods):
        cols = [{'key': p['key'], 'label': p['label'], 'type': 'amount'} for p in periods]
        if len(periods) > 1:
            cols += [{'key': 'change', 'label': _('Change'), 'type': 'amount'},
                     {'key': 'pct', 'label': _('Change %'), 'type': 'pct'}]
        return cols

    def _vec_row(self, key, name, vec, post, lvl=0, rtype='total', parent=None, code=''):
        return {'key': key, 'parent': parent, 'lvl': lvl, 'type': rtype, 'code': code, 'name': name,
                'values': post(vec), 'account_id': False, 'layer_id': False, 'has_children': False}

    # ------------------------------------------------------------------
    # Envelope
    # ------------------------------------------------------------------
    def _envelope(self, kind, f, periods, columns, rows, extra=None):
        company = self.env.company
        halls = self.env['dsl.sl'].browse(f['hall_ids']).mapped('name') if f['hall_ids'] else []
        hall_text = _("All halls")
        if halls:
            hall_text = ", ".join(halls)
            if f['include_unassigned']:
                hall_text += " + " + _("Unassigned")
        env = {
            'kind': kind,
            'title': KINDS.get(kind, kind),
            'company': company.name,
            'currency': company.currency_id.symbol or '',
            'currency_name': company.currency_id.name or '',
            'currency_decimals': company.currency_id.decimal_places,
            'periods': [{k: p[k] for k in ('key', 'label', 'date_from_s', 'date_to_s')} for p in periods],
            'subtitle': periods[0]['label'],
            'halls_text': hall_text,
            'posted_only': f['posted_only'],
            'columns': columns,
            'rows': rows,
        }
        if extra:
            env.update(extra)
        return env

    # ==================================================================
    # PUBLIC API
    # ==================================================================
    @api.model
    def get_options(self):
        self._check_access_rights_fin()
        company = self.env.company
        today = fields.Date.context_today(self)
        fy_start, fy_end = self._fiscal_range(today)
        halls = self.env['dsl.sl'].sudo().with_context(active_test=False).search_read(
            [('active', 'in', [True, False])], ['name', 'code', 'active'], order='name')
        return {
            'halls': [{'id': h['id'], 'name': h['name'], 'code': h['code'] or '', 'active': h['active']} for h in halls],
            'currency': company.currency_id.symbol or '',
            'currency_decimals': company.currency_id.decimal_places,
            'company': company.name,
            'today': fields.Date.to_string(today),
            'fy_start': fields.Date.to_string(fy_start),
            'fy_end': fields.Date.to_string(fy_end),
            'can_configure': self.env.user.has_group('dsl_financial_reports.group_dsl_fin_layer_manager'),
        }

    @api.model
    def get_statement(self, kind, filters=None):
        self._check_access_rights_fin()
        f = self._normalize_filters(filters)
        handler = getattr(self, '_stmt_%s' % kind, None)
        if not handler:
            raise UserError(_("Unknown report: %s", kind))
        return handler(f)

    # ------------------------------------------------------------------
    # Profit & Loss
    # ------------------------------------------------------------------
    def _pl_vectors(self, f, periods, accounts):
        """Leaves for income & expense accounts: vec = natural amount per period."""
        sums = [self._flow_sums(f, p['date_from'], p['date_to']) for p in periods]
        leaves = []
        for acc_id, acc in accounts.items():
            if acc['nature'] not in ('income', 'expense'):
                continue
            sign = _sign(acc['nature'])
            vec = []
            for s in sums:
                d, c = s.get(acc_id, (0.0, 0.0))
                vec.append((d - c) * sign)
            leaves.append({'key': 'A%d' % acc_id, 'code': acc['code'], 'name': acc['name'], 'vec': vec,
                           'layer_id': acc['layer_id'], 'nature': acc['nature'], 'account_id': acc_id})
        return leaves

    def _stmt_pl(self, f):
        periods = self._periods('pl', f)
        n = len(periods)
        accounts, layers = self._accounts_meta(), self._layers_meta()
        nodes = self._build_tree(self._pl_vectors(f, periods, accounts), layers, n)
        post = self._post_fn(n)
        rows = []
        sections = [nd for nd in nodes.values()
                    if nd['type'] == 'layer' and nd['nature'] in ('income', 'expense')
                    and nd['level'] == 2]
        sections.sort(key=lambda nd: (nd['pl_sequence'] or 500, nd['sequence']))
        running = [0.0] * n
        for sec in sections:
            before = len(rows)
            self._emit(nodes, sec['key'], rows, post, 0, None, f['show_zero'])
            if len(rows) == before:
                continue
            sign = 1.0 if sec['nature'] == 'income' else -1.0
            running = [running[i] + sign * sec['vec'][i] for i in range(n)]
            if sec['pl_sub']:
                rows.append(self._vec_row('sub%s' % sec['key'], sec['pl_sub'], running, post, 0, 'subtotal'))
        rows.append(self._vec_row('net', _("Net Surplus / (Deficit)"), running, post, 0, 'total'))
        total_income = sum(nd['vec'][0] for nd in nodes.values() if nd['type'] == 'layer' and nd['level'] == 1 and nd['nature'] == 'income')
        return self._envelope('pl', f, periods, self._amount_columns(periods), rows,
                              {'net': round(running[0], 2), 'income': round(total_income, 2)})

    # ------------------------------------------------------------------
    # Balance Sheet
    # ------------------------------------------------------------------
    def _stmt_bs(self, f):
        periods = self._periods('bs', f)
        n = len(periods)
        accounts, layers = self._accounts_meta(), self._layers_meta()
        sums = [self._account_sums(f, None, p['date_to']) for p in periods]
        leaves = []
        surplus = [0.0] * n
        for acc_id, acc in accounts.items():
            nature = acc['nature']
            if not nature:
                continue
            vec = []
            for i, s in enumerate(sums):
                d, c = s.get(acc_id, (0.0, 0.0))
                if nature in ('income', 'expense'):
                    surplus[i] += (c - d)  # accumulated, still-unclosed result
                    vec.append(0.0)
                else:
                    vec.append((d - c) * _sign(nature))
            if nature in ('asset', 'liability', 'equity'):
                leaves.append({'key': 'A%d' % acc_id, 'code': acc['code'], 'name': acc['name'], 'vec': vec,
                               'layer_id': acc['layer_id'], 'nature': nature, 'account_id': acc_id})
        equity_root = next((l['id'] for l in layers.values() if not l['parent_id'] and l['nature'] == 'equity'), False)
        if any(abs(v) >= ZERO for v in surplus):
            leaves.append({'key': 'SURPLUS', 'code': '', 'name': _("Accumulated surplus / (deficit) – unclosed result"),
                           'vec': surplus, 'layer_id': equity_root, 'nature': 'equity', 'account_id': False})
        nodes = self._build_tree(leaves, layers, n)
        post = self._post_fn(n)
        rows, totals = [], {}
        for nat in ('asset', 'liability', 'equity'):
            for nd in sorted((x for x in nodes.values() if x['type'] == 'layer' and x['level'] == 1 and x['nature'] == nat),
                             key=lambda x: x['sequence']):
                self._emit(nodes, nd['key'], rows, post, 0, None, f['show_zero'])
                totals[nat] = [totals.get(nat, [0.0] * n)[i] + nd['vec'][i] for i in range(n)]
        assets = totals.get('asset', [0.0] * n)
        le = [totals.get('liability', [0.0] * n)[i] + totals.get('equity', [0.0] * n)[i] for i in range(n)]
        rows.append(self._vec_row('tle', _("Total Liabilities & Equity"), le, post, 0, 'total'))
        diff = [assets[i] - le[i] for i in range(n)]
        if any(abs(v) >= ZERO for v in diff):
            rows.append(self._vec_row('diff', _("Out of balance (check)"), diff, post, 0, 'subtotal'))
        return self._envelope('bs', f, periods, self._amount_columns(periods), rows,
                              {'total_assets': round(assets[0], 2), 'balanced': all(abs(v) < ZERO for v in diff)})

    # ------------------------------------------------------------------
    # Cash Flow (indirect method – always reconciles to the cash accounts)
    # ------------------------------------------------------------------
    def _cf_period(self, f, p, accounts, layers):
        """Return {'surplus', 'effects': {account_id: effect}, 'open', 'close'} for one period."""
        d_from, d_to = p['date_from'], p['date_to']
        flow = self._flow_sums(f, d_from, d_to)
        before = self._before_sums(f, d_from, d_to)
        surplus, effects, cash_open, cash_close = 0.0, {}, 0.0, 0.0
        for acc_id, acc in accounts.items():
            nature = acc['nature']
            if not nature:
                continue
            d, c = flow.get(acc_id, (0.0, 0.0))
            if nature in ('income', 'expense'):
                surplus += (c - d)
                continue
            bd, bc = before.get(acc_id, (0.0, 0.0))
            layer = layers.get(acc['layer_id'])
            is_cash = acc['account_type'] == 'asset_cash' or (layer and layer['cf'] == 'cash')
            if is_cash:
                cash_open += bd - bc
                cash_close += (bd - bc) + (d - c)
                continue
            effect = -((d - c))  # -(change in debit balance)
            if abs(effect) >= ZERO:
                effects[acc_id] = effect
        return {'surplus': surplus, 'effects': effects, 'open': cash_open, 'close': cash_close}

    def _stmt_cf(self, f):
        periods = self._periods('cf', f)
        n = len(periods)
        accounts, layers = self._accounts_meta(), self._layers_meta()
        data = [self._cf_period(f, p, accounts, layers) for p in periods]
        post = self._post_fn(n)
        activity_titles = [
            ('operating', _("Cash flows from operating activities")),
            ('investing', _("Cash flows from investing activities")),
            ('financing', _("Cash flows from financing activities")),
        ]
        rows = []
        net_total = [0.0] * n
        # group accounts per activity -> layer tree restricted to that activity
        for activity, title in activity_titles:
            leaves = []
            for acc_id in set().union(*[set(d['effects']) for d in data]):
                acc = accounts[acc_id]
                layer = layers.get(acc['layer_id'])
                act = (layer['cf'] if layer else 'operating')
                if act != activity:
                    continue
                vec = [d['effects'].get(acc_id, 0.0) for d in data]
                leaves.append({'key': 'A%d' % acc_id, 'code': acc['code'], 'name': acc['name'], 'vec': vec,
                               'layer_id': acc['layer_id'], 'nature': acc['nature'], 'account_id': acc_id})
            nodes = self._build_tree(leaves, layers, n)
            sec_key = 'sec_%s' % activity
            act_vec = [0.0] * n
            body = []
            if activity == 'operating':
                surplus_vec = [d['surplus'] for d in data]
                body.append(self._vec_row('surplus', _("Net surplus / (deficit) for the period"), surplus_vec, post, 1, 'account', sec_key))
                act_vec = [act_vec[i] + surplus_vec[i] for i in range(n)]
            # top-most nodes holding this activity's leaves (L3-ish): emit every layer that has leaves directly
            tops = [nd for nd in nodes.values() if nd['type'] == 'layer' and nd['children']
                    and any(nodes[c]['type'] == 'account' for c in nd['children'])]
            tops.sort(key=lambda nd: (nd['sequence'], nd['code']))
            top_keys = {nd['key'] for nd in tops}

            def has_top_ancestor(nd):
                parent = nd['parent']
                while parent:
                    if parent in top_keys:
                        return True
                    parent = nodes[parent]['parent']
                return False
            tops = [nd for nd in tops if not has_top_ancestor(nd)]
            for nd in tops:
                sub = []
                self._emit(nodes, nd['key'], sub, post, 1, sec_key, f['show_zero'])
                if sub:
                    # re-parent first emitted row under the section
                    body.extend(sub)
                    act_vec = [act_vec[i] + nd['vec'][i] for i in range(n)]
            if not body:
                continue
            rows.append({'key': sec_key, 'parent': None, 'lvl': 0, 'type': 'layer', 'code': '', 'name': title,
                         'values': post(act_vec), 'account_id': False, 'layer_id': False, 'has_children': True})
            rows.extend(body)
            rows.append(self._vec_row('net_%s' % activity, _("Net cash from %s activities", activity), act_vec, post, 0, 'subtotal'))
            net_total = [net_total[i] + act_vec[i] for i in range(n)]
        rows.append(self._vec_row('net_change', _("Net increase / (decrease) in cash"), net_total, post, 0, 'total'))
        opening = [d['open'] for d in data]
        closing = [d['close'] for d in data]
        rows.append(self._vec_row('cash_open', _("Cash & bank at beginning of period"), opening, post, 0, 'subtotal'))
        rows.append(self._vec_row('cash_close', _("Cash & bank at end of period"), closing, post, 0, 'total'))
        diff = [opening[i] + net_total[i] - closing[i] for i in range(n)]
        if any(abs(v) >= ZERO for v in diff):
            rows.append(self._vec_row('cf_diff', _("Unreconciled difference (check)"), diff, post, 0, 'subtotal'))
        return self._envelope('cf', f, periods, self._amount_columns(periods), rows,
                              {'net_change': round(net_total[0], 2), 'balanced': all(abs(v) < ZERO for v in diff)})

    # ------------------------------------------------------------------
    # Statement of Changes in Equity
    # ------------------------------------------------------------------
    def _stmt_equity(self, f):
        periods = self._periods('equity', f)
        p = periods[0]
        accounts, layers = self._accounts_meta(), self._layers_meta()
        flow = self._flow_sums(f, p['date_from'], p['date_to'])
        before = self._before_sums(f, p['date_from'], p['date_to'])
        # columns: capital & reserves | accumulated surplus | total
        cap_open = cap_move = sur_open = sur_move = 0.0
        eq_leaves = []
        for acc_id, acc in accounts.items():
            nature = acc['nature']
            if not nature:
                continue
            d, c = flow.get(acc_id, (0.0, 0.0))
            bd, bc = before.get(acc_id, (0.0, 0.0))
            if nature in ('income', 'expense'):
                sur_open += (bc - bd)
                sur_move += (c - d)
            elif nature == 'equity':
                opening, move = (bc - bd), (c - d)
                if acc['account_type'] == 'equity_unaffected':
                    sur_open += opening
                    sur_move += move
                    col = 1
                else:
                    cap_open += opening
                    cap_move += move
                    col = 0
                if abs(opening) >= ZERO or abs(move) >= ZERO:
                    vec = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                    vec[col] = opening
                    vec[2 + col] = move
                    vec[4 + col] = opening + move
                    eq_leaves.append({'key': 'A%d' % acc_id, 'code': acc['code'], 'name': acc['name'], 'vec': vec,
                                      'layer_id': acc['layer_id'], 'nature': 'equity', 'account_id': acc_id})
        # the per-account detail is exposed through the layer tree on 6 hidden sub-columns
        cols = [{'key': 'cap', 'label': _("Capital & Reserves"), 'type': 'amount'},
                {'key': 'sur', 'label': _("Accumulated Surplus"), 'type': 'amount'},
                {'key': 'tot', 'label': _("Total Equity"), 'type': 'amount'}]
        total = lambda a, b: round(a + b, 2)
        r = lambda v: round(v, 2)
        rows = [
            {'key': 'open', 'parent': None, 'lvl': 0, 'type': 'subtotal', 'code': '',
             'name': _("Balance at %s", (p['date_from'] - timedelta(days=1)).strftime('%d %b %Y')),
             'values': [r(cap_open), r(sur_open), total(cap_open, sur_open)], 'account_id': False, 'layer_id': False, 'has_children': False},
            {'key': 'surplus', 'parent': None, 'lvl': 0, 'type': 'account', 'code': '',
             'name': _("Net surplus / (deficit) for the period"),
             'values': [0.0, r(sur_move), r(sur_move)], 'account_id': False, 'layer_id': False, 'has_children': False},
        ]
        # capital movements per account (e.g. owner's capital introduced, withdrawals)
        for lf in sorted(eq_leaves, key=lambda x: x['code']):
            move_cap, move_sur = lf['vec'][2], lf['vec'][3]
            if lf['account_id'] and accounts[lf['account_id']]['account_type'] == 'equity_unaffected':
                continue
            if abs(move_cap) >= ZERO:
                rows.append({'key': 'mv%s' % lf['key'], 'parent': None, 'lvl': 1, 'type': 'account', 'code': lf['code'],
                             'name': lf['name'], 'values': [r(move_cap), 0.0, r(move_cap)],
                             'account_id': lf['account_id'], 'layer_id': False, 'has_children': False})
        cap_close, sur_close = cap_open + cap_move, sur_open + sur_move
        rows.append({'key': 'close', 'parent': None, 'lvl': 0, 'type': 'total', 'code': '',
                     'name': _("Balance at %s", p['date_to'].strftime('%d %b %Y')),
                     'values': [r(cap_close), r(sur_close), total(cap_close, sur_close)],
                     'account_id': False, 'layer_id': False, 'has_children': False})
        return self._envelope('equity', f, periods, cols, rows, {'closing_equity': total(cap_close, sur_close)})

    # ------------------------------------------------------------------
    # Trial Balance / General Ledger summary
    # ------------------------------------------------------------------
    def _tb_leaves(self, f, periods):
        p = periods[0]
        flow = self._flow_sums(f, p['date_from'], p['date_to'])
        before = self._before_sums(f, p['date_from'], p['date_to'])
        accounts = self._accounts_meta()
        leaves = []
        for acc_id, acc in accounts.items():
            if not acc['nature']:
                continue
            bd, bc = before.get(acc_id, (0.0, 0.0))
            d, c = flow.get(acc_id, (0.0, 0.0))
            opening = bd - bc
            vec = [opening, d, c, opening + d - c]
            leaves.append({'key': 'A%d' % acc_id, 'code': acc['code'], 'name': acc['name'], 'vec': vec,
                           'layer_id': acc['layer_id'], 'nature': acc['nature'], 'account_id': acc_id})
        return leaves

    def _stmt_tb(self, f, kind='tb'):
        periods = self._periods(kind, f)
        layers = self._layers_meta()
        nodes = self._build_tree(self._tb_leaves(f, periods), layers, 4)
        post = lambda vec: [round(v, 2) for v in vec]
        rows = []
        roots = sorted((nd for nd in nodes.values() if nd['type'] == 'layer' and nd['level'] == 1), key=lambda x: x['sequence'])
        grand = [0.0] * 4
        for nd in roots:
            self._emit(nodes, nd['key'], rows, post, 0, None, f['show_zero'])
            grand = [grand[i] + nd['vec'][i] for i in range(4)]
        rows.append(self._vec_row('grand', _("Total"), grand, post, 0, 'total'))
        cols = [{'key': 'opening', 'label': _("Opening (Dr / Cr)"), 'type': 'amount'},
                {'key': 'debit', 'label': _("Debit"), 'type': 'amount'},
                {'key': 'credit', 'label': _("Credit"), 'type': 'amount'},
                {'key': 'closing', 'label': _("Closing (Dr / Cr)"), 'type': 'amount'}]
        return self._envelope(kind, f, periods, cols, rows,
                              {'balanced': abs(grand[1] - grand[2]) < ZERO and abs(grand[3]) < ZERO})

    def _stmt_gl(self, f):
        return self._stmt_tb(dict(f, opening_bf=False), kind='gl')

    # ------------------------------------------------------------------
    # Ledger lines (drawer + GL export)
    # ------------------------------------------------------------------
    @api.model
    def get_ledger(self, account_id, filters=None, offset=0, limit=80):
        self._check_access_rights_fin()
        f = self._normalize_filters(filters)
        f['opening_bf'] = False  # chronological opening: strictly before date_from
        account = self.env['account.account'].sudo().browse(int(account_id))
        if not account.exists():
            raise UserError(_("Account not found."))
        d_from, d_to = f['date_from'], f['date_to']
        company_ids = f['company_ids']
        # opening balance
        before = self._before_sums(f, d_from, d_to, [account.id])
        opening = before.get(account.id, (0.0, 0.0))
        opening_bal = opening[0] - opening[1]
        where, params = self._where(f, d_from, d_to, opening='exclude' if f['opening_bf'] else 'all')
        where += " AND l.account_id = %s"
        params = params + [account.id]
        self.env['account.move.line'].flush_model()
        self.env['account.move'].flush_model()
        self.env.cr.execute("""
            SELECT COUNT(*), COALESCE(SUM(l.debit),0), COALESCE(SUM(l.credit),0)
              FROM account_move_line l JOIN account_move m ON m.id = l.move_id WHERE %s""" % where, params)
        count, tot_d, tot_c = self.env.cr.fetchone()
        self.env.cr.execute("""
            SELECT * FROM (
              SELECT l.id, l.date, m.id AS move_id, m.name AS move_name, j.code AS journal, l.name AS label,
                     p.name AS partner, h.name AS hall, l.debit, l.credit,
                     %%s + SUM(l.debit - l.credit) OVER (ORDER BY l.date, l.id) AS running
                FROM account_move_line l
                JOIN account_move m ON m.id = l.move_id
                JOIN account_journal j ON j.id = m.journal_id
           LEFT JOIN res_partner p ON p.id = l.partner_id
           LEFT JOIN dsl_sl h ON h.id = l.dsl_hall_id
               WHERE %s) t
            ORDER BY t.date, t.id OFFSET %%s LIMIT %%s""" % where,
            [opening_bal] + params + [int(offset), int(limit)])
        cols = [d.name for d in self.env.cr.description]
        lines = []
        for rec in self.env.cr.fetchall():
            r = dict(zip(cols, rec))
            r['date'] = fields.Date.to_string(r['date'])
            for k in ('debit', 'credit', 'running'):
                r[k] = round(r[k] or 0.0, 2)
            lines.append(r)
        return {
            'account': {'id': account.id, 'code': account.code, 'name': account.name},
            'opening': round(opening_bal, 2),
            'total_debit': round(tot_d, 2), 'total_credit': round(tot_c, 2),
            'closing': round(opening_bal + tot_d - tot_c, 2),
            'count': count, 'offset': int(offset), 'limit': int(limit), 'lines': lines,
            'period': "%s – %s" % (d_from.strftime('%d %b %Y'), d_to.strftime('%d %b %Y')),
        }

    @api.model
    def get_ledger_export(self, filters=None):
        """Complete general ledger (all accounts that moved) for XLSX / PDF."""
        self._check_access_rights_fin()
        f = self._normalize_filters(filters)
        f['opening_bf'] = False  # chronological opening: strictly before date_from
        d_from, d_to = f['date_from'], f['date_to']
        where, params = self._where(f, d_from, d_to, opening='exclude' if f['opening_bf'] else 'all')
        self.env['account.move.line'].flush_model()
        self.env['account.move'].flush_model()
        self.env.cr.execute("""
            SELECT l.account_id, l.date, m.name, j.code, p.name, l.name, h.name, l.debit, l.credit
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_journal j ON j.id = m.journal_id
         LEFT JOIN res_partner p ON p.id = l.partner_id
         LEFT JOIN dsl_sl h ON h.id = l.dsl_hall_id
             WHERE %s ORDER BY l.account_id, l.date, l.id""" % where, params)
        by_acc = defaultdict(list)
        for acc, dt, mv, jr, partner, label, hall, dr, cr in self.env.cr.fetchall():
            by_acc[acc].append({'date': fields.Date.to_string(dt), 'move': mv, 'journal': jr, 'partner': partner or '',
                                'label': label or '', 'hall': hall or '', 'debit': dr, 'credit': cr})
        before = self._before_sums(f, d_from, d_to)
        accounts = self._accounts_meta()
        out = []
        for acc_id in sorted(set(by_acc) | {a for a, (d, c) in before.items() if abs(d - c) >= ZERO},
                             key=lambda a: accounts.get(a, {}).get('code', '')):
            meta = accounts.get(acc_id)
            if not meta:
                continue
            bd, bc = before.get(acc_id, (0.0, 0.0))
            out.append({'code': meta['code'], 'name': meta['name'], 'opening': bd - bc, 'lines': by_acc.get(acc_id, [])})
        return out

    # ------------------------------------------------------------------
    # Aged receivables / payables
    # ------------------------------------------------------------------
    @api.model
    def get_aged(self, filters=None, kind='receivable'):
        self._check_access_rights_fin()
        f = self._normalize_filters(filters)
        as_of = f['date_to']
        acc_type = 'asset_receivable' if kind == 'receivable' else 'liability_payable'
        where, params = self._where(f, None, as_of)
        where += " AND a.account_type = %s AND l.reconciled IS NOT TRUE AND ABS(l.amount_residual) > 0.004"
        params = params + [acc_type]
        self.env['account.move.line'].flush_model()
        self.env['account.move'].flush_model()
        self.env.cr.execute("""
            SELECT l.partner_id, COALESCE(p.name, '(No partner)'),
                   SUM(CASE WHEN d <= 0 THEN l.amount_residual ELSE 0 END),
                   SUM(CASE WHEN d BETWEEN 1 AND 30 THEN l.amount_residual ELSE 0 END),
                   SUM(CASE WHEN d BETWEEN 31 AND 60 THEN l.amount_residual ELSE 0 END),
                   SUM(CASE WHEN d BETWEEN 61 AND 90 THEN l.amount_residual ELSE 0 END),
                   SUM(CASE WHEN d > 90 THEN l.amount_residual ELSE 0 END),
                   SUM(l.amount_residual),
                   MIN(l.date_maturity)
              FROM (SELECT l.*, (%%s::date - COALESCE(l.date_maturity, l.date)) AS d
                      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
                      JOIN account_account a ON a.id = l.account_id
                     WHERE %s) l
         LEFT JOIN res_partner p ON p.id = l.partner_id
          GROUP BY l.partner_id, p.name
            HAVING ABS(SUM(l.amount_residual)) > 0.004
          ORDER BY SUM(l.amount_residual) %s""" % (where, 'DESC' if kind == 'receivable' else 'ASC'),
            [as_of] + params)
        sign = 1.0 if kind == 'receivable' else -1.0
        rows, totals = [], [0.0] * 6
        for pid, name, cur, b1, b2, b3, b4, tot, oldest in self.env.cr.fetchall():
            vals = [x * sign for x in (cur, b1, b2, b3, b4, tot)]
            totals = [totals[i] + vals[i] for i in range(6)]
            rows.append({'partner_id': pid, 'name': name, 'values': [round(v, 2) for v in vals],
                         'oldest': fields.Date.to_string(oldest) if oldest else ''})
        cols = [_("Not due"), _("1–30"), _("31–60"), _("61–90"), _("90+"), _("Total")]
        return {
            'kind': kind, 'as_of': fields.Date.to_string(as_of), 'columns': cols, 'rows': rows,
            'totals': [round(t, 2) for t in totals], 'count': len(rows),
            'halls_text': self._envelope('tb', f, self._periods('tb', f), [], [])['halls_text'],
        }

    # ------------------------------------------------------------------
    # Overview (KPIs + trend)
    # ------------------------------------------------------------------
    @api.model
    def get_overview(self, filters=None):
        self._check_access_rights_fin()
        f = self._normalize_filters(filters)
        pl = self._stmt_pl(dict(f, compare=f['compare'] if f['compare'] != 'none' else 'prev_period'))
        bs = self._stmt_bs(dict(f, compare='none'))

        def row(rows, key):
            return next((r for r in rows if r['key'] == key), None)
        net = row(pl['rows'], 'net')
        income = expense = [0.0, 0.0]
        layers = self._layers_meta()
        for r in pl['rows']:
            if r['type'] == 'layer' and r['lvl'] == 0:
                nat = layers[r['layer_id']]['nature'] if r['layer_id'] in layers else None
                if nat == 'income':
                    income = [income[0] + r['values'][0], income[1] + r['values'][1]]
                elif nat == 'expense':
                    expense = [expense[0] + r['values'][0], expense[1] + r['values'][1]]
        # balance sheet figures
        total_assets = bs['total_assets']
        liabilities = equity = 0.0
        for r in bs['rows']:
            if r['lvl'] == 0 and r['type'] == 'layer' and r['layer_id'] in layers:
                nat = layers[r['layer_id']]['nature']
                if nat == 'liability':
                    liabilities += r['values'][0]
                elif nat == 'equity':
                    equity += r['values'][0]
        # cash & receivable balances
        accounts = self._accounts_meta()
        sums = self._account_sums(f, None, f['date_to'])
        cash = sum(sums.get(a, (0, 0))[0] - sums.get(a, (0, 0))[1] for a, m in accounts.items() if m['account_type'] == 'asset_cash')
        recv = sum(sums.get(a, (0, 0))[0] - sums.get(a, (0, 0))[1] for a, m in accounts.items() if m['account_type'] == 'asset_receivable')
        return {
            'revenue': income, 'expenses': expense,
            'surplus': net['values'][:2] if net else [0, 0],
            'compare_label': pl['periods'][1]['label'] if len(pl['periods']) > 1 else '',
            'total_assets': round(total_assets, 2), 'liabilities': round(liabilities, 2), 'equity': round(equity, 2),
            'cash': round(cash, 2), 'receivables': round(recv, 2),
            'trend': self._trend(f),
            'currency': pl['currency'], 'balanced': bs['balanced'],
        }

    _PL_TYPES = ('income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost')

    def _trend(self, f, months=12):
        end = f['date_to'] + relativedelta(day=1)
        start = end - relativedelta(months=months - 1)
        where, params = self._where(f, start, f['date_to'], opening='exclude' if f['opening_bf'] else 'all')
        self.env['account.move.line'].flush_model()
        self.env['account.move'].flush_model()
        self.env.cr.execute("""
            SELECT to_char(date_trunc('month', l.date), 'YYYY-MM'), a.account_type, SUM(l.credit - l.debit)
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE %s AND a.account_type IN %%s
          GROUP BY 1, 2 ORDER BY 1""" % where, params + [self._PL_TYPES])
        data = defaultdict(lambda: [0.0, 0.0])
        for month, acc_type, amt in self.env.cr.fetchall():
            if acc_type.startswith('income'):
                data[month][0] += amt
            else:
                data[month][1] += -amt
        out = []
        cursor = start
        while cursor <= end:
            key = cursor.strftime('%Y-%m')
            out.append({'month': cursor.strftime('%b %y'), 'income': round(data[key][0], 2), 'expense': round(data[key][1], 2)})
            cursor += relativedelta(months=1)
        return out
