# -*- coding: utf-8 -*-
"""Data service of the "Bills & Budget" panel in the Accountant Command Center.

The panel never re-implements the approval workflow: it aggregates with SQL, lists records and hands
over to the existing form views / methods, so approval limits and notifications keep working as before.
"""
from odoo import _, api, fields, models
from odoo.exceptions import AccessError

# kind -> table, alias columns used by the generic lister
KINDS = {
    'budgets': {
        'model': 'job.summary', 'label': 'Budget',
        'sql': """
            SELECT x.id, x.name AS name, c.name AS center, NULL::varchar AS vendor, x.state,
                   x.subtotal AS proposed, x.app_total AS approved, p.name AS assignee,
                   x.create_date::date AS date, c.hall_id, h.name AS hall,
                   (x.forward_to_user_id = %(uid)s AND x.state = 'forwarded') AS waiting_me
              FROM job_summary x
         LEFT JOIN job_center c ON c.id = x.cost_center_id
         LEFT JOIN dsl_sl h ON h.id = c.hall_id
         LEFT JOIN res_users u ON u.id = x.user_id
         LEFT JOIN res_partner p ON p.id = u.partner_id""",
        'search': "x.name",
    },
    'advances': {
        'model': 'cost.advance', 'label': 'Advance',
        'sql': """
            SELECT x.id, COALESCE(x.advance_display_name, x.advance_number, '#' || x.id) AS name, c.name AS center,
                   v.name AS vendor, x.state, x.advance_amount AS proposed, x.advance_approve AS approved,
                   p.name AS assignee, x.create_date::date AS date, c.hall_id, h.name AS hall,
                   ((x.state = 'forwarded' AND x.forward_to_user_id = %(uid)s)
                    OR (x.state = 'accounts' AND (
                        x.forward_to_user_id = %(uid)s
                        OR EXISTS (SELECT 1 FROM accounts_team_user_rel rel WHERE rel.team_id = x.accounts_team_id AND rel.user_id = %(uid)s)
                        OR EXISTS (SELECT 1 FROM accounts_team t WHERE t.id = x.accounts_team_id AND t.leader_id = %(uid)s)
                    ))) AS waiting_me
              FROM cost_advance x
         LEFT JOIN job_center c ON c.id = x.name_job_center
         LEFT JOIN dsl_sl h ON h.id = c.hall_id
         LEFT JOIN res_partner v ON v.id = x.vendor_name
         LEFT JOIN res_users u ON u.id = x.user_id
         LEFT JOIN res_partner p ON p.id = u.partner_id""",
        'search': "COALESCE(x.advance_display_name, x.advance_number, '')",
    },
    'bills': {
        'model': 'bill.adjustment', 'label': 'Bill',
        'sql': """
            SELECT x.id, x.name AS name, c.name AS center, v.name AS vendor, x.state,
                   COALESCE(NULLIF(x.payable_amount, 0), x.subtotal) AS proposed, COALESCE(NULLIF(x.approved_amount, 0), x.payable_amount) AS approved, p.name AS assignee,
                   x.create_date::date AS date, c.hall_id, h.name AS hall,
                   ((x.state = 'forwarded' AND x.forward_to_user_id = %(uid)s)
                    OR (x.state = 'accounts' AND (
                        x.forward_to_user_id = %(uid)s
                        OR EXISTS (SELECT 1 FROM accounts_team_user_rel rel WHERE rel.team_id = x.accounts_team_id AND rel.user_id = %(uid)s)
                        OR EXISTS (SELECT 1 FROM accounts_team t WHERE t.id = x.accounts_team_id AND t.leader_id = %(uid)s)
                    ))) AS waiting_me
              FROM bill_adjustment x
         LEFT JOIN job_center c ON c.id = x.job_center_id
         LEFT JOIN dsl_sl h ON h.id = c.hall_id
         LEFT JOIN res_partner v ON v.id = x.vendor_name
         LEFT JOIN res_users u ON u.id = x.user_id
         LEFT JOIN res_partner p ON p.id = u.partner_id""",
        'search': "x.name",
    },
}
STATES = ['draft', 'forwarded', 'approved', 'accounts', 'payment_ready', 'paid', 'rejected']


class DslBbPanel(models.AbstractModel):
    _name = 'dsl.bb.panel'
    _description = 'Bills & Budget panel service'

    # ------------------------------------------------------------------
    def _check_access_bb(self):
        if not self.env.user.has_group('dsl_bill_and_budget.bill_and_budget_user'):
            raise AccessError(_("You need the Bill & Budget user right to open this panel."))

    def _norm(self, f):
        f = dict(f or {})
        return {
            'hall_ids': [int(h) for h in (f.get('hall_ids') or []) if h],
            'date_from': f.get('date_from') or False,
            'date_to': f.get('date_to') or False,
            'state': f.get('state') or False,
            'mine': bool(f.get('mine')),
            'search': (f.get('search') or '').strip(),
        }

    def _where(self, f, params, with_state=True):
        """Common predicates on the aliased lister query (alias ``q``)."""
        w = ["TRUE"]
        if f['hall_ids']:
            w.append("(q.hall_id = ANY(%(halls)s) OR q.hall_id IS NULL)")
            params['halls'] = f['hall_ids']
        if f['date_from']:
            w.append("q.date >= %(dfrom)s")
            params['dfrom'] = f['date_from']
        if f['date_to']:
            w.append("q.date <= %(dto)s")
            params['dto'] = f['date_to']
        if with_state and f['state']:
            w.append("q.state = %(state)s")
            params['state'] = f['state']
        if f['mine']:
            w.append("q.assignee_id = %(uid)s")
        if f['search']:
            w.append("(LOWER(q.name) LIKE %(like)s OR LOWER(COALESCE(q.center, '')) LIKE %(like)s OR LOWER(COALESCE(q.vendor, '')) LIKE %(like)s)")
            params['like'] = '%' + f['search'].lower() + '%'
        return " AND ".join(w)

    def _query(self, kind, f, tail="", extra_params=None, with_state=True):
        spec = KINDS[kind]
        params = {'uid': self.env.uid}
        where = self._where(f, params, with_state)
        params.update(extra_params or {})
        base = spec['sql'].replace("SELECT x.id,", "SELECT x.id, x.user_id AS assignee_id,", 1)
        sql = "SELECT * FROM (%s) q WHERE %s %s" % (base, where, tail)
        self.env.cr.execute(sql, params)
        return self.env.cr.dictfetchall()

    # ------------------------------------------------------------------
    @api.model
    def get_options(self):
        self._check_access_bb()
        halls = self.env['dsl.sl'].sudo().search_read([], ['name'], order='name')
        return {
            'halls': halls,
            'currency': self.env.company.currency_id.symbol or '',
            'is_manager': self.env.user.has_group('dsl_bill_and_budget.bill_and_budget_manager'),
            'uid': self.env.uid,
        }

    @api.model
    def get_home(self, filters=None):
        """Counters per document type/state plus the work queues of the current user."""
        self._check_access_bb()
        f = self._norm(filters)
        out = {'types': {}, 'queues': {}}
        for kind, spec in KINDS.items():
            rows = self._query(kind, dict(f, state=False), tail="", with_state=False)
            by_state = {s: {'count': 0, 'proposed': 0.0, 'approved': 0.0} for s in STATES}
            for r in rows:
                b = by_state.setdefault(r['state'], {'count': 0, 'proposed': 0.0, 'approved': 0.0})
                b['count'] += 1
                b['proposed'] += r['proposed'] or 0.0
                b['approved'] += r['approved'] or 0.0
            out['types'][kind] = {
                'label': spec['label'], 'model': spec['model'], 'states': by_state,
                'total': len(rows),
                'amount': round(sum(b['approved'] or b['proposed'] for b in by_state.values()), 2),
                'waiting_me': sum(1 for r in rows if r['waiting_me']),
            }
        out['queues'] = self._queues(f)
        out['vs'] = self.get_budget_vs_actual(filters)
        return out

    def _queues(self, f):
        """Rows that need something from the current user (kept small: the full lists live behind the cards)."""
        waiting, drafts, ready = [], [], []
        for kind, spec in KINDS.items():
            rows = self._query(kind, dict(f, state=False), tail="ORDER BY q.date DESC, q.id DESC LIMIT 200",
                               with_state=False)
            for r in rows:
                item = {'kind': kind, 'model': spec['model'], 'id': r['id'], 'name': r['name'], 'center': r['center'],
                        'hall': r['hall'], 'amount': r['proposed'], 'state': r['state'], 'date': str(r['date'])}
                if r['waiting_me']:
                    waiting.append(item)
                elif r['state'] == 'draft' and r['assignee_id'] == self.env.uid:
                    drafts.append(item)
                elif r['state'] == 'approved' and kind in ('advances', 'bills'):
                    item['amount'] = r['approved'] or r['proposed']
                    ready.append(item)
        # approved advances / bills that still have no accounting bill
        invoiced = {}
        for kind, model in (('advances', 'cost.advance'), ('bills', 'bill.adjustment')):
            ids = [i['id'] for i in ready if i['kind'] == kind]
            if ids:
                invoiced[kind] = set(self.env[model].sudo().search([('id', 'in', ids), ('invoice_id', '!=', False)]).ids)
        ready = [i for i in ready if i['id'] not in invoiced.get(i['kind'], set())]
        return {'waiting': waiting[:30], 'drafts': drafts[:30], 'ready': ready[:30]}

    @api.model
    def get_list(self, kind, filters=None, offset=0, limit=40):
        self._check_access_bb()
        if kind == 'centers':
            return self._centers(self._norm(filters), offset, limit)
        if kind not in KINDS:
            return {'rows': [], 'total': 0}
        f = self._norm(filters)
        full = self._query(kind, f, tail="ORDER BY q.date DESC, q.id DESC")
        total = len(full)
        page = full[int(offset):int(offset) + int(limit)]
        for r in page:
            r['date'] = str(r['date'])
            r['model'] = KINDS[kind]['model']
        sums = {'proposed': round(sum(r['proposed'] or 0 for r in full), 2),
                'approved': round(sum(r['approved'] or 0 for r in full), 2)}
        return {'rows': page, 'total': total, 'sums': sums, 'model': KINDS[kind]['model']}

    def _centers(self, f, offset, limit):
        rows = self.get_budget_vs_actual(f)
        if f['search']:
            q = f['search'].lower()
            rows = [r for r in rows if q in (r['name'] or '').lower()]
        return {'rows': rows[int(offset):int(offset) + int(limit)], 'total': len(rows), 'model': 'job.center'}

    @api.model
    def get_budget_vs_actual(self, filters=None):
        """Per cost center: approved budget, advances, bills and what is left."""
        self._check_access_bb()
        f = self._norm(filters)
        params = {}
        hall_sql = ""
        if f['hall_ids']:
            hall_sql = "WHERE (c.hall_id = ANY(%(halls)s) OR c.hall_id IS NULL)"
            params['halls'] = f['hall_ids']
        self.env.cr.execute("""
            SELECT c.id, c.name, c.hall_id, h.name AS hall,
                   COALESCE((SELECT SUM(js.app_total) FROM job_summary js
                              WHERE js.cost_center_id = c.id AND js.state = 'approved'), 0) AS budget,
                   COALESCE((SELECT SUM(ca.advance_approve) FROM cost_advance ca
                              WHERE ca.name_job_center = c.id AND ca.state IN ('approved', 'accounts', 'payment_ready', 'paid')), 0) AS advance,
                   COALESCE((SELECT SUM(COALESCE(NULLIF(ba.approved_amount, 0), ba.payable_amount)) FROM bill_adjustment ba
                              WHERE ba.job_center_id = c.id AND ba.state IN ('approved', 'accounts', 'payment_ready', 'paid')), 0) AS bills
              FROM job_center c
         LEFT JOIN dsl_sl h ON h.id = c.hall_id
              %s
          ORDER BY c.name""" % hall_sql, params)
        out = []
        for r in self.env.cr.dictfetchall():
            budget, advance, bills = r['budget'], r['advance'], r['bills']
            spent = max(advance, bills)  # an advance is later adjusted by its bill
            out.append({
                'id': r['id'], 'name': r['name'], 'hall': r['hall'] or '', 'budget': round(budget, 2),
                'advance': round(advance, 2), 'bills': round(bills, 2), 'balance': round(budget - spent, 2),
                'used_pct': round(spent / budget * 100, 1) if budget else None,
            })
        return out

    # ------------------------------------------------------------------
    @api.model
    def action_quick_reject(self, model, res_id):
        """Reject straight from the panel (same rule as the form button: draft / forwarded only)."""
        self._check_access_bb()
        if model not in {spec['model'] for spec in KINDS.values()}:
            raise AccessError(_("Unsupported record."))
        self.env[model].browse(int(res_id)).action_reject()
        return True

    @api.model
    def action_open_bill(self, model, res_id):
        """Open (creating if needed) the accounting bill of an approved advance / bill adjustment."""
        self._check_access_bb()
        rec = self.env[model].browse(int(res_id))
        if model == 'cost.advance':
            return rec.open_bill_form()
        if model == 'bill.adjustment':
            return rec.open_invoice_form()
        raise AccessError(_("Unsupported record."))
