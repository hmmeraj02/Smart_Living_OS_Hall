import calendar
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import formatLang


class AccountBudgetPost(models.Model):
    _name = "account.budget.post"
    _order = "name"
    _description = "Budgetary Position"
    _inherit = ['mail.thread']

    name = fields.Char('Name', required=True, tracking=True)
    code = fields.Char('Code', tracking=True)
    active = fields.Boolean('Active', default=True, tracking=True)
    budget_type = fields.Selection([
        ('income', 'Income'),
        ('expense', 'Expense'),
        ('profit_loss', 'Profit / Loss'),
    ], string='Budget Type', tracking=True,
        help="Categorize this budgetary position and enable one-click account auto-loading.")
    account_ids = fields.Many2many(
        'account.account', 'account_budget_rel', 'budget_id',
        'account_id', 'Accounts',
        domain=[('deprecated', '=', False)]
    )
    company_id = fields.Many2one(
        'res.company', 'Company', required=True,
        default=lambda self: self.env.company, tracking=True
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True
    )
    description = fields.Text('Notes')
    budget_line_ids = fields.One2many(
        'crossovered.budget.lines', 'general_budget_id', string='Budget Lines'
    )
    account_plan_ids = fields.One2many(
        'account.budget.post.account.plan', 'budget_post_id', string='Account-Wise Planned Amounts'
    )

    account_count = fields.Integer(
        string='Accounts', compute='_compute_account_stats'
    )
    journal_item_count = fields.Integer(
        string='Journal Items', compute='_compute_account_stats'
    )
    current_ledger_balance = fields.Monetary(
        string='Current Ledger Balance', currency_field='currency_id',
        compute='_compute_account_stats',
        help="Total posted ledger balance (Debit - Credit) across all mapped accounts."
    )

    budget_line_count = fields.Integer(
        string='Budget Lines', compute='_compute_budget_totals'
    )
    total_planned_amount = fields.Monetary(
        string='Planned Amount', currency_field='currency_id',
        compute='_compute_budget_totals',
        help="Total planned amount from all non-cancelled budget lines using this budgetary position."
    )
    total_practical_amount = fields.Monetary(
        string='Practical Amount', currency_field='currency_id',
        compute='_compute_budget_totals',
        help="Total practical (actual) amount from all non-cancelled budget lines using this budgetary position."
    )
    total_variance_amount = fields.Monetary(
        string='Variance', currency_field='currency_id',
        compute='_compute_budget_totals',
        help="Difference between actual and planned amount. Positive is favorable, negative is unfavorable."
    )
    achievement_percentage = fields.Float(
        string='Achievement', compute='_compute_budget_totals',
        help="Overall achievement ratio (Practical / Planned) across non-cancelled budget lines."
    )

    @api.depends('account_ids', 'company_id')
    def _compute_account_stats(self):
        all_account_ids = self.mapped('account_ids').ids
        company_ids = self.mapped('company_id').ids or [self.env.company.id]
        balance_map = {}
        count_map = {}
        if all_account_ids:
            groups = self.env['account.move.line']._read_group(
                domain=[
                    ('account_id', 'in', all_account_ids),
                    ('parent_state', '=', 'posted'),
                    ('company_id', 'in', company_ids),
                ],
                groupby=['company_id', 'account_id'],
                aggregates=['balance:sum', '__count'],
            )
            for company, account, balance, count in groups:
                balance_map[(company.id, account.id)] = balance or 0.0
                count_map[(company.id, account.id)] = count or 0

        for rec in self:
            cid = rec.company_id.id or self.env.company.id
            acc_ids = rec.account_ids.ids
            rec.account_count = len(acc_ids)
            rec.current_ledger_balance = sum(balance_map.get((cid, aid), 0.0) for aid in acc_ids)
            rec.journal_item_count = sum(count_map.get((cid, aid), 0) for aid in acc_ids)

    @api.depends(
        'budget_type',
        'budget_line_ids',
        'budget_line_ids.planned_amount',
        'budget_line_ids.crossovered_budget_state',
        'budget_line_ids.type',
        'budget_line_ids.date_from',
        'budget_line_ids.date_to',
        'account_plan_ids',
        'account_plan_ids.planned_amount',
        'account_ids',
    )
    def _compute_budget_totals(self):
        for rec in self:
            lines = rec.budget_line_ids.filtered(
                lambda l: l.crossovered_budget_state != 'cancel'
            )
            rec.budget_line_count = len(lines)
            if lines:
                planned = sum(lines.mapped('planned_amount'))
            else:
                planned = sum(rec.account_plan_ids.mapped('planned_amount'))
            practical = sum(lines.mapped('practical_amount'))
            rec.total_planned_amount = planned
            rec.total_practical_amount = practical

            is_expense = (
                rec.budget_type == 'expense'
                or (not rec.budget_type and lines and all(l.type == 'expense' for l in lines))
            )
            if is_expense and planned >= 0:
                # Planned expense is stored positive while practical expense (credit - debit) is negative
                rec.total_variance_amount = planned + practical
            else:
                rec.total_variance_amount = practical - planned

            rec.achievement_percentage = float(practical / planned) if planned else 0.0

    def _get_accounts_for_budget_type(self, budget_type, company):
        type_map = {
            'income': ['income', 'income_other'],
            'expense': ['expense', 'expense_depreciation', 'expense_direct_cost'],
            'profit_loss': [
                'income', 'income_other',
                'expense', 'expense_depreciation', 'expense_direct_cost',
            ],
        }
        account_types = type_map.get(budget_type)
        if not account_types:
            return self.env['account.account']
        return self.env['account.account'].with_company(company).search([
            ('deprecated', '=', False),
            ('account_type', 'in', account_types),
            ('company_ids', 'in', [company.id]),
        ])

    @api.onchange('budget_type')
    def _onchange_budget_type(self):
        for rec in self:
            if rec.budget_type and not rec.account_ids:
                company = rec.company_id or self.env.company
                accounts = self._get_accounts_for_budget_type(rec.budget_type, company)
                if accounts:
                    rec.account_ids = accounts

    def action_auto_load_accounts(self):
        for rec in self:
            if not rec.budget_type:
                raise UserError(_('Please select a Budget Type before auto-loading accounts.'))
            accounts = self._get_accounts_for_budget_type(rec.budget_type, rec.company_id)
            if not accounts:
                raise UserError(_('No active accounts found for the selected Budget Type.'))
            rec.account_ids = [(6, 0, accounts.ids)]
        return True

    def action_view_budget_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'om_account_budget.act_crossovered_budget_lines_view'
        )
        action['domain'] = [('general_budget_id', '=', self.id)]
        action['context'] = {
            'default_general_budget_id': self.id,
            'search_default_filter_not_cancelled': True,
        }
        return action

    def action_view_journal_items(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'account.action_account_moves_all_a'
        )
        action['domain'] = [
            ('account_id', 'in', self.account_ids.ids),
            ('parent_state', '=', 'posted'),
            ('company_id', '=', self.company_id.id),
        ]
        return action

    @api.model
    def _build_period_options_for_budget(self, budget, post=None):
        """Return deduplicated period options (monthly lines + months in budget range) for UI dropdown."""
        options = []
        seen = set()

        # 1. Prefer periods from existing budget lines (matching this post first, then any line in the budget)
        lines = budget.crossovered_budget_line.sorted(key=lambda l: (l.date_from or fields.Date.today(), l.id))
        if post:
            post_lines = lines.filtered(lambda l: l.general_budget_id == post)
            ordered_lines = post_lines + (lines - post_lines)
        else:
            ordered_lines = lines

        for line in ordered_lines:
            if not line.date_from or not line.date_to:
                continue
            key = (str(line.date_from), str(line.date_to))
            if key in seen:
                continue
            seen.add(key)
            if line.date_from.day == 1 and line.date_from.month == line.date_to.month and line.date_from.year == line.date_to.year:
                label = f"{line.date_from.strftime('%b %Y')} ({line.date_from.strftime('%d/%m/%Y')} – {line.date_to.strftime('%d/%m/%Y')})"
            else:
                label = f"{line.date_from.strftime('%d/%m/%Y')} – {line.date_to.strftime('%d/%m/%Y')}"
            options.append({
                'key': f"{key[0]}|{key[1]}",
                'date_from': key[0],
                'date_to': key[1],
                'label': label,
            })

        # 2. Fill monthly periods inside budget.date_from .. budget.date_to if missing
        if budget.date_from and budget.date_to and budget.date_from <= budget.date_to:
            current = budget.date_from.replace(day=1)
            while current <= budget.date_to:
                last_day = calendar.monthrange(current.year, current.month)[1]
                ms = max(budget.date_from, current)
                me = min(budget.date_to, current.replace(day=last_day))
                key = (str(ms), str(me))
                if key not in seen:
                    seen.add(key)
                    options.append({
                        'key': f"{key[0]}|{key[1]}",
                        'date_from': key[0],
                        'date_to': key[1],
                        'label': f"{ms.strftime('%b %Y')} ({ms.strftime('%d/%m/%Y')} – {me.strftime('%d/%m/%Y')})",
                    })
                current += relativedelta(months=1)

            # Also offer Full Budget Period if multi-month
            full_key = (str(budget.date_from), str(budget.date_to))
            if full_key not in seen:
                seen.add(full_key)
                options.append({
                    'key': f"{full_key[0]}|{full_key[1]}",
                    'date_from': full_key[0],
                    'date_to': full_key[1],
                    'label': f"Full Period ({budget.date_from.strftime('%d/%m/%Y')} – {budget.date_to.strftime('%d/%m/%Y')})",
                })

        options.sort(key=lambda o: (o['date_from'], o['date_to']))
        return options

    @api.model
    def get_accounts_grouped_by_layer(self, account_ids, company_id=False, post_id=False, date_from=False, date_to=False):
        """Return mapped accounts grouped by Reporting Layer (dsl_layer_id) with duration-based Planned Amounts & Actuals."""
        Account = self.env['account.account']
        has_layers = 'dsl_layer_id' in Account._fields
        company = self.env['res.company'].browse(company_id) if company_id else self.env.company
        if not company.exists():
            company = self.env.company
        currency = company.currency_id
        fmt = lambda amt: formatLang(self.env, amt or 0.0, currency_obj=currency)

        post = self.browse(post_id).exists() if post_id else self.env['account.budget.post']
        clean_ids = [int(aid) for aid in (account_ids or []) if isinstance(aid, int) and not isinstance(aid, bool)]

        # Active budgets for target sync dropdown
        budgets = self.env['crossovered.budget'].search([
            ('state', '!=', 'cancel'),
            ('company_id', '=', company.id),
        ], order='date_from desc, id desc')

        default_budget = False
        if post and budgets:
            used_budgets = post.budget_line_ids.filtered(
                lambda l: l.crossovered_budget_state != 'cancel' and l.crossovered_budget_id in budgets
            ).mapped('crossovered_budget_id')
            default_budget = used_budgets[:1] or budgets[:1]
        elif budgets:
            default_budget = budgets[:1]

        budget_options = []
        for b in budgets:
            budget_options.append({
                'id': b.id,
                'name': b.name,
                'state': b.state,
                'date_from': str(b.date_from) if b.date_from else '',
                'date_to': str(b.date_to) if b.date_to else '',
                'periods': self._build_period_options_for_budget(b, post=post),
            })

        # Existing saved head-wise plan periods on this Budgetary Position
        saved_periods = []
        saved_period_keys = set()
        if post:
            plans_all = self.env['account.budget.post.account.plan'].search([
                ('budget_post_id', '=', post.id),
            ])
            period_totals = {}
            for pl in plans_all:
                pk = (pl.date_from, pl.date_to)
                entry = period_totals.setdefault(pk, {'total': 0.0, 'count': 0})
                entry['total'] += pl.planned_amount or 0.0
                entry['count'] += 1
            for (pdf, pdt), info in sorted(period_totals.items()):
                key_str = f"{pdf}|{pdt}"
                saved_period_keys.add(key_str)
                saved_periods.append({
                    'key': key_str,
                    'date_from': str(pdf),
                    'date_to': str(pdt),
                    'label': f"{pdf.strftime('%d/%m/%Y')} – {pdt.strftime('%d/%m/%Y')}",
                    'total_fmt': fmt(info['total']),
                    'count': info['count'],
                })

        # Resolve effective duration (df, dt)
        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False
        if not df or not dt:
            today = fields.Date.context_today(self)
            first_day = today.replace(day=1)
            last_day = today.replace(day=calendar.monthrange(today.year, today.month)[1])
            chosen = None
            if default_budget:
                b_periods = self._build_period_options_for_budget(default_budget, post=post)
                # Prefer period covering today, else first saved period, else first period of budget
                for opt in b_periods:
                    if opt['date_from'] <= str(today) <= opt['date_to']:
                        chosen = (fields.Date.to_date(opt['date_from']), fields.Date.to_date(opt['date_to']))
                        break
                if not chosen and saved_periods:
                    chosen = (fields.Date.to_date(saved_periods[0]['date_from']), fields.Date.to_date(saved_periods[0]['date_to']))
                if not chosen and b_periods:
                    chosen = (fields.Date.to_date(b_periods[0]['date_from']), fields.Date.to_date(b_periods[0]['date_to']))
            elif saved_periods:
                chosen = (fields.Date.to_date(saved_periods[0]['date_from']), fields.Date.to_date(saved_periods[0]['date_to']))
            if chosen:
                df, dt = chosen
            else:
                df, dt = first_day, last_day

        base_meta = {
            'has_layers': has_layers,
            'post_id': post.id if post else False,
            'budget_type': post.budget_type if post else False,
            'date_from': str(df) if df else '',
            'date_to': str(dt) if dt else '',
            'budgets': budget_options,
            'default_budget_id': default_budget.id if default_budget else False,
            'saved_periods': saved_periods,
            'saved_period_keys': list(saved_period_keys),
            'currency_symbol': currency.symbol or '',
            'currency_position': currency.position or 'after',
        }

        if not clean_ids:
            return {
                **base_meta,
                'groups': [],
                'total_accounts': 0,
                'total_layers': 0,
                'grand_total_planned': 0.0,
                'grand_total_planned_fmt': fmt(0.0),
                'grand_total_period_actual': 0.0,
                'grand_total_period_actual_fmt': fmt(0.0),
                'grand_total_balance': 0.0,
                'grand_total_balance_fmt': fmt(0.0),
            }

        accounts = Account.with_company(company).browse(clean_ids).exists()

        # 1. Cumulative current balance (Debit - Credit)
        balance_map = {}
        groups_bal = self.env['account.move.line']._read_group(
            domain=[
                ('account_id', 'in', accounts.ids),
                ('parent_state', '=', 'posted'),
                ('company_id', '=', company.id),
            ],
            groupby=['account_id'],
            aggregates=['balance:sum'],
        )
        for account, balance in groups_bal:
            balance_map[account.id] = balance or 0.0

        # 2. Period actual (Credit - Debit) matching Budget Line Practical Amount
        period_actual_map = {}
        if df and dt and df <= dt:
            groups_period = self.env['account.move.line']._read_group(
                domain=[
                    ('account_id', 'in', accounts.ids),
                    ('parent_state', '=', 'posted'),
                    ('company_id', '=', company.id),
                    ('date', '>=', df),
                    ('date', '<=', dt),
                ],
                groupby=['account_id'],
                aggregates=['credit:sum', 'debit:sum'],
            )
            for account, credit, debit in groups_period:
                period_actual_map[account.id] = (credit or 0.0) - (debit or 0.0)

        # 3. Saved head-wise planned amounts for this (post, df, dt)
        planned_map = {}
        if post and df and dt:
            plan_recs = self.env['account.budget.post.account.plan'].search([
                ('budget_post_id', '=', post.id),
                ('account_id', 'in', accounts.ids),
                ('date_from', '=', df),
                ('date_to', '=', dt),
            ])
            for pl in plan_recs:
                planned_map[pl.account_id.id] = pl.planned_amount or 0.0

        type_selection = dict(Account._fields['account_type']._description_selection(self.env))
        income_types = {'income', 'income_other'}
        expense_types = {'expense', 'expense_depreciation', 'expense_direct_cost'}

        layer_buckets = {}
        grand_total_bal = 0.0
        grand_total_planned = 0.0
        grand_total_period = 0.0

        for acc in accounts.sorted(key=lambda a: (a.code or '', a.name or '')):
            layer = acc.dsl_layer_id if has_layers else False
            if layer:
                key = str(layer.id)
                if key not in layer_buckets:
                    parent_label = layer.parent_id.display_name if layer.parent_id else ''
                    layer_buckets[key] = {
                        'layer_key': key,
                        'layer_id': layer.id,
                        'layer_code': layer.code or '',
                        'layer_name': layer.name or '',
                        'layer_display': layer.display_name or layer.name or '',
                        'parent_label': parent_label,
                        'is_unmapped': False,
                        '_sort': (0, layer.sequence or 0, layer.code or '', layer.name or ''),
                        'total_planned': 0.0,
                        'total_period_actual': 0.0,
                        'total_balance': 0.0,
                        'accounts': [],
                    }
            else:
                key = 'all' if not has_layers else 'unmapped'
                if key not in layer_buckets:
                    layer_buckets[key] = {
                        'layer_key': key,
                        'layer_id': False,
                        'layer_code': '',
                        'layer_name': _('All Mapped Accounts') if not has_layers else _('Unmapped Accounts'),
                        'layer_display': _('All Mapped Accounts') if not has_layers else _('Unmapped / No Reporting Layer'),
                        'parent_label': '',
                        'is_unmapped': bool(has_layers),
                        '_sort': (1, 999999, 'ZZZZ', ''),
                        'total_planned': 0.0,
                        'total_period_actual': 0.0,
                        'total_balance': 0.0,
                        'accounts': [],
                    }

            bal = balance_map.get(acc.id, 0.0)
            p_act = period_actual_map.get(acc.id, 0.0)
            plan_val = planned_map.get(acc.id, 0.0)

            grand_total_bal += bal
            grand_total_period += p_act
            grand_total_planned += plan_val

            layer_buckets[key]['total_balance'] += bal
            layer_buckets[key]['total_period_actual'] += p_act
            layer_buckets[key]['total_planned'] += plan_val

            atype = acc.account_type or ''
            if atype in income_types:
                badge = 'success'
            elif atype in expense_types:
                badge = 'danger'
            else:
                badge = 'info'

            layer_buckets[key]['accounts'].append({
                'id': acc.id,
                'code': acc.code or '',
                'name': acc.name or '',
                'layer_code': layer.code if layer else '',
                'layer_name': layer.name if layer else (_('Unmapped') if has_layers else ''),
                'account_type': atype,
                'type_label': type_selection.get(atype, atype),
                'type_badge': badge,
                'planned': plan_val,
                'planned_fmt': fmt(plan_val),
                'period_actual': p_act,
                'period_actual_fmt': fmt(p_act),
                'balance': bal,
                'balance_fmt': fmt(bal),
            })

        ordered_groups = sorted(layer_buckets.values(), key=lambda g: g['_sort'])
        for grp in ordered_groups:
            grp.pop('_sort', None)
            grp['account_count'] = len(grp['accounts'])
            grp['planned_count'] = len([a for a in grp['accounts'] if a['planned']])
            grp['total_planned_fmt'] = fmt(grp['total_planned'])
            grp['total_period_actual_fmt'] = fmt(grp['total_period_actual'])
            grp['total_balance_fmt'] = fmt(grp['total_balance'])

        return {
            **base_meta,
            'groups': ordered_groups,
            'total_accounts': len(accounts),
            'total_layers': len(ordered_groups),
            'grand_total_planned': grand_total_planned,
            'grand_total_planned_fmt': fmt(grand_total_planned),
            'grand_total_period_actual': grand_total_period,
            'grand_total_period_actual_fmt': fmt(grand_total_period),
            'grand_total_balance': grand_total_bal,
            'grand_total_balance_fmt': fmt(grand_total_bal),
        }

    def _get_planned_total_for_period(self, date_from, date_to):
        """Return saved head-wise planned total for (self, date_from, date_to).
        Checks exact duration match first; if a broader saved plan spans [date_from, date_to],
        pro-rates evenly by covered calendar months.
        """
        self.ensure_one()
        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False
        if not df or not dt:
            return 0.0
        currency = self.currency_id or self.env.company.currency_id
        Plan = self.env['account.budget.post.account.plan']

        exact = Plan.search([
            ('budget_post_id', '=', self.id),
            ('account_id', 'in', self.account_ids.ids),
            ('date_from', '=', df),
            ('date_to', '=', dt),
        ])
        if exact:
            return currency.round(sum(exact.mapped('planned_amount')))

        # Fallback: check if a broader saved plan completely covers [df, dt]
        covering = Plan.search([
            ('budget_post_id', '=', self.id),
            ('account_id', 'in', self.account_ids.ids),
            ('date_from', '<=', df),
            ('date_to', '>=', dt),
        ])
        if not covering:
            return 0.0

        # Group covering plans by their (date_from, date_to) and pick the narrowest covering duration
        by_period = {}
        for pl in covering:
            pk = (pl.date_from, pl.date_to)
            by_period[pk] = by_period.get(pk, 0.0) + (pl.planned_amount or 0.0)

        best_period, best_total = min(by_period.items(), key=lambda kv: (kv[0][1] - kv[0][0]).days)
        p_from, p_to = best_period
        months_span = (p_to.year - p_from.year) * 12 + (p_to.month - p_from.month) + 1
        target_months = (dt.year - df.year) * 12 + (dt.month - df.month) + 1
        if months_span > 0 and target_months > 0:
            return currency.round(best_total * (target_months / months_span))
        return currency.round(best_total)

    @api.model
    def save_account_plans_and_sync(self, post_id, date_from, date_to, amounts_by_account, budget_id=False):
        """Save head-wise planned amounts for a duration and automatically sync to matching active Budget(s)."""
        post = self.browse(post_id).exists()
        if not post:
            raise UserError(_('Please save this Budgetary Position first before setting head-wise planned amounts.'))

        df = fields.Date.to_date(date_from) if date_from else False
        dt = fields.Date.to_date(date_to) if date_to else False
        if not df or not dt:
            raise UserError(_('Please select both Start Date and End Date.'))
        if dt < df:
            raise UserError(_('End Date cannot be earlier than Start Date.'))

        currency = post.currency_id or self.env.company.currency_id
        fmt = lambda amt: formatLang(self.env, amt or 0.0, currency_obj=currency)
        Plan = self.env['account.budget.post.account.plan']

        mapped_ids = set(post.account_ids.ids)
        existing_plans = Plan.search([
            ('budget_post_id', '=', post.id),
            ('date_from', '=', df),
            ('date_to', '=', dt),
        ])
        existing_by_acc = {pl.account_id.id: pl for pl in existing_plans}

        for acc_key, raw_val in (amounts_by_account or {}).items():
            try:
                acc_id = int(acc_key)
            except (TypeError, ValueError):
                continue
            if acc_id not in mapped_ids:
                continue
            try:
                amt = float(raw_val or 0.0)
            except (TypeError, ValueError):
                amt = 0.0
            if post.budget_type in ('income', 'expense') and amt < 0:
                amt = abs(amt)
            amt = currency.round(amt)

            existing = existing_by_acc.get(acc_id)
            if amt == 0.0:
                if existing:
                    existing.unlink()
            elif existing:
                if existing.planned_amount != amt:
                    existing.planned_amount = amt
            else:
                Plan.create({
                    'budget_post_id': post.id,
                    'account_id': acc_id,
                    'date_from': df,
                    'date_to': dt,
                    'planned_amount': amt,
                })

        # Compute authoritative total planned across mapped accounts for this duration
        final_plans = Plan.search([
            ('budget_post_id', '=', post.id),
            ('account_id', 'in', list(mapped_ids)),
            ('date_from', '=', df),
            ('date_to', '=', dt),
        ])
        total_planned = currency.round(sum(final_plans.mapped('planned_amount')))

        # Determine target budget(s) automatically (or use explicitly passed budget_id)
        Budget = self.env['crossovered.budget']
        BudgetLine = self.env['crossovered.budget.lines']
        if budget_id:
            target_budgets = Budget.browse(int(budget_id)).exists().filtered(lambda b: b.state != 'cancel')
        else:
            target_budgets = Budget.search([
                ('state', '!=', 'cancel'),
                ('company_id', '=', post.company_id.id),
            ], order='date_from desc, id desc')

        synced_names = []
        synced_budget = False

        for budget in target_budgets:
            updated_periods = []
            exact_lines = budget.crossovered_budget_line.filtered(
                lambda l: l.general_budget_id == post and l.date_from == df and l.date_to == dt
            )
            if exact_lines:
                exact_lines[:1].write({'planned_amount': total_planned})
                updated_periods.append((df, dt))
            else:
                sub_lines = budget.crossovered_budget_line.filtered(
                    lambda l: l.general_budget_id == post
                    and l.date_from and l.date_to
                    and l.date_from >= df and l.date_to <= dt
                ).sorted(key=lambda l: (l.date_from, l.id))

                if sub_lines:
                    count = len(sub_lines)
                    per_line = currency.round(total_planned / count)
                    allocated = 0.0
                    for idx, line in enumerate(sub_lines):
                        val = currency.round(total_planned - allocated) if idx == count - 1 else per_line
                        line.write({'planned_amount': val})
                        allocated += val
                        updated_periods.append((line.date_from, line.date_to))
                elif budget.date_from and budget.date_to and budget.date_from <= df and dt <= budget.date_to:
                    BudgetLine.create({
                        'crossovered_budget_id': budget.id,
                        'general_budget_id': post.id,
                        'type': post.budget_type or 'income',
                        'date_from': df,
                        'date_to': dt,
                        'planned_amount': total_planned,
                    })
                    updated_periods.append((df, dt))

            if updated_periods:
                synced_budget = True
                synced_names.append(budget.name)
                # Auto-sync Net Profit/Loss planned amount (= Income - Expense) for updated periods
                if post.budget_type in ('income', 'expense'):
                    for p_from, p_to in set(updated_periods):
                        pnl_lines = budget.crossovered_budget_line.filtered(
                            lambda l, pf=p_from, pt=p_to: l.type == 'profit_loss' and l.date_from == pf and l.date_to == pt
                        )
                        if pnl_lines:
                            inc_sum = sum(budget.crossovered_budget_line.filtered(
                                lambda l, pf=p_from, pt=p_to: l.type == 'income' and l.date_from == pf and l.date_to == pt
                            ).mapped('planned_amount'))
                            exp_sum = sum(budget.crossovered_budget_line.filtered(
                                lambda l, pf=p_from, pt=p_to: l.type == 'expense' and l.date_from == pf and l.date_to == pt
                            ).mapped('planned_amount'))
                            pnl_lines[:1].write({'planned_amount': currency.round(inc_sum - exp_sum)})

        if synced_names:
            synced_message = _(
                'Saved %(amount)s and synced to Budget: %(budgets)s (%(start)s – %(end)s).'
            ) % {
                'amount': fmt(total_planned),
                'budgets': ', '.join(synced_names),
                'start': df.strftime('%d/%m/%Y'),
                'end': dt.strftime('%d/%m/%Y'),
            }
        else:
            synced_message = _(
                'Saved %(amount)s for %(start)s – %(end)s. It will auto-load when a Budget is created for this period.'
            ) % {
                'amount': fmt(total_planned),
                'start': df.strftime('%d/%m/%Y'),
                'end': dt.strftime('%d/%m/%Y'),
            }

        return {
            'success': True,
            'total_planned': total_planned,
            'total_planned_fmt': fmt(total_planned),
            'synced_budget': synced_budget,
            'synced_message': synced_message,
            'warning_message': '',
        }

    @api.model
    def copy_previous_period_plans(self, post_id, target_date_from, target_date_to):
        """Return head-wise planned amounts from the previous saved period to pre-fill the current duration."""
        post = self.browse(post_id).exists()
        if not post:
            return {'found': False, 'amounts': {}}

        df = fields.Date.to_date(target_date_from) if target_date_from else False
        dt = fields.Date.to_date(target_date_to) if target_date_to else False
        Plan = self.env['account.budget.post.account.plan']

        source_plans = Plan
        # 1. Try exact previous calendar month first
        if df:
            prev_month_start = (df.replace(day=1) - relativedelta(months=1))
            prev_month_end = prev_month_start.replace(
                day=calendar.monthrange(prev_month_start.year, prev_month_start.month)[1]
            )
            source_plans = Plan.search([
                ('budget_post_id', '=', post.id),
                ('date_from', '=', prev_month_start),
                ('date_to', '=', prev_month_end),
            ])

        # 2. Otherwise fall back to the latest saved period before target_date_from
        if not source_plans and df:
            latest = Plan.search([
                ('budget_post_id', '=', post.id),
                ('date_from', '<', df),
            ], order='date_from desc, date_to desc', limit=1)
            if latest:
                source_plans = Plan.search([
                    ('budget_post_id', '=', post.id),
                    ('date_from', '=', latest.date_from),
                    ('date_to', '=', latest.date_to),
                ])

        # 3. Otherwise fall back to any saved period different from current
        if not source_plans:
            domain = [('budget_post_id', '=', post.id)]
            if df and dt:
                domain += ['|', ('date_from', '!=', df), ('date_to', '!=', dt)]
            latest_any = Plan.search(domain, order='date_from desc, date_to desc', limit=1)
            if latest_any:
                source_plans = Plan.search([
                    ('budget_post_id', '=', post.id),
                    ('date_from', '=', latest_any.date_from),
                    ('date_to', '=', latest_any.date_to),
                ])

        if not source_plans:
            return {'found': False, 'amounts': {}}

        src_from = source_plans[0].date_from
        src_to = source_plans[0].date_to
        return {
            'found': True,
            'source_label': f"{src_from.strftime('%d/%m/%Y')} – {src_to.strftime('%d/%m/%Y')}",
            'amounts': {str(pl.account_id.id): pl.planned_amount for pl in source_plans},
        }

    def _check_account_ids(self, vals):
        # Raise an error to prevent the account.budget.post to have not specified account_ids.
        # This check is done on create because require=True doesn't work on Many2many fields.
        if not self:
            account_ids = self.new({'account_ids': vals.get('account_ids', [])}).account_ids
            if not account_ids:
                raise ValidationError(_('The budget must have at least one account.'))
            return
        for rec in self:
            if 'account_ids' in vals:
                account_ids = rec.new({'account_ids': vals['account_ids']}, origin=rec).account_ids
            else:
                account_ids = rec.account_ids
            if not account_ids:
                raise ValidationError(_('The budget must have at least one account.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('budget_type') and not self.new({'account_ids': vals.get('account_ids', [])}).account_ids:
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                accounts = self._get_accounts_for_budget_type(vals['budget_type'], company)
                if accounts:
                    vals['account_ids'] = [(6, 0, accounts.ids)]
            self._check_account_ids(vals)
        return super(AccountBudgetPost, self).create(vals_list)

    @api.model
    def _reparent_budget_menu_if_dsl_accounting(self):
        """Attach top-level Budget menu under dsl_accounting.menu_accounting when installed."""
        dsl_menu = self.env.ref('dsl_accounting.menu_accounting', raise_if_not_found=False)
        budget_menu = self.env.ref('om_account_budget.menu_accounting_budget_root', raise_if_not_found=False)
        if dsl_menu and budget_menu and budget_menu.parent_id != dsl_menu:
            budget_menu.sudo().write({'parent_id': dsl_menu.id})

    def write(self, vals):
        self._check_account_ids(vals)
        return super(AccountBudgetPost, self).write(vals)


class AccountBudgetPostAccountPlan(models.Model):
    _name = "account.budget.post.account.plan"
    _description = "Budgetary Position Account-Wise Planned Amount"
    _order = "date_from desc, account_id"

    budget_post_id = fields.Many2one(
        'account.budget.post', string='Budgetary Position',
        required=True, ondelete='cascade', index=True
    )
    account_id = fields.Many2one(
        'account.account', string='Account',
        required=True, ondelete='cascade', index=True
    )
    date_from = fields.Date('Start Date', required=True, index=True)
    date_to = fields.Date('End Date', required=True, index=True)
    planned_amount = fields.Monetary('Planned Amount', currency_field='currency_id', default=0.0)
    company_id = fields.Many2one(
        'res.company', related='budget_post_id.company_id', store=True, readonly=True, index=True
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True
    )

    _sql_constraints = [
        (
            'unique_post_account_period',
            'unique(budget_post_id, account_id, date_from, date_to)',
            'Only one planned amount per account and duration is allowed for a budgetary position.',
        ),
    ]


class CrossoveredBudget(models.Model):
    _name = "crossovered.budget"
    _description = "Budget"
    _inherit = ['mail.thread']
    _order = "date_from desc, id desc"

    name = fields.Char('Budget Name', required=True, tracking=True)
    user_id = fields.Many2one('res.users', 'Responsible', default=lambda self: self.env.user, tracking=True)
    date_from = fields.Date('Start Date', required=True, tracking=True)
    date_to = fields.Date('End Date', required=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('cancel', 'Cancelled'),
        ('confirm', 'Confirmed'),
        ('validate', 'Validated'),
        ('done', 'Done')
        ], 'Status', default='draft', index=True, required=True, readonly=True, copy=False, tracking=True)
    crossovered_budget_line = fields.One2many(
        'crossovered.budget.lines', 'crossovered_budget_id',
        'Budget Lines', copy=True
    )
    company_id = fields.Many2one('res.company', 'Company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    notes = fields.Text('Notes')

    line_count = fields.Integer(string='Budget Lines', compute='_compute_budget_summary')
    total_income_planned = fields.Monetary(
        string='Income Planned', currency_field='currency_id', compute='_compute_budget_summary'
    )
    total_income_practical = fields.Monetary(
        string='Income Actual', currency_field='currency_id', compute='_compute_budget_summary'
    )
    income_achievement = fields.Float(
        string='Income Achievement', compute='_compute_budget_summary'
    )
    total_expense_planned = fields.Monetary(
        string='Expense Planned', currency_field='currency_id', compute='_compute_budget_summary'
    )
    total_expense_practical = fields.Monetary(
        string='Expense Actual', currency_field='currency_id', compute='_compute_budget_summary'
    )
    expense_achievement = fields.Float(
        string='Expense Achievement', compute='_compute_budget_summary'
    )
    total_pnl_planned = fields.Monetary(
        string='Net P/L Planned', currency_field='currency_id', compute='_compute_budget_summary'
    )
    total_pnl_practical = fields.Monetary(
        string='Net P/L Actual', currency_field='currency_id', compute='_compute_budget_summary'
    )
    pnl_achievement = fields.Float(
        string='Net P/L Achievement', compute='_compute_budget_summary'
    )

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError(_('End Date cannot be earlier than Start Date.'))

    @api.depends(
        'crossovered_budget_line',
        'crossovered_budget_line.type',
        'crossovered_budget_line.planned_amount',
        'crossovered_budget_line.date_from',
        'crossovered_budget_line.date_to',
        'crossovered_budget_line.general_budget_id',
        'crossovered_budget_line.analytic_account_id',
    )
    def _compute_budget_summary(self):
        for rec in self:
            lines = rec.crossovered_budget_line
            rec.line_count = len(lines)

            inc_lines = lines.filtered(lambda l: l.type == 'income')
            exp_lines = lines.filtered(lambda l: l.type == 'expense')
            pnl_lines = lines.filtered(lambda l: l.type == 'profit_loss')

            inc_planned = sum(inc_lines.mapped('planned_amount'))
            inc_practical = sum(inc_lines.mapped('practical_amount'))
            exp_planned = sum(exp_lines.mapped('planned_amount'))
            exp_practical = sum(exp_lines.mapped('practical_amount'))

            if pnl_lines:
                pnl_planned = sum(pnl_lines.mapped('planned_amount'))
                pnl_practical = sum(pnl_lines.mapped('practical_amount'))
            else:
                pnl_planned = inc_planned - exp_planned
                pnl_practical = inc_practical + exp_practical

            rec.total_income_planned = inc_planned
            rec.total_income_practical = inc_practical
            rec.income_achievement = float(inc_practical / inc_planned) if inc_planned else 0.0

            rec.total_expense_planned = exp_planned
            rec.total_expense_practical = exp_practical
            rec.expense_achievement = float(exp_practical / exp_planned) if exp_planned else 0.0

            rec.total_pnl_planned = pnl_planned
            rec.total_pnl_practical = pnl_practical
            rec.pnl_achievement = float(pnl_practical / pnl_planned) if pnl_planned else 0.0

    def action_generate_monthly_lines(self):
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('Monthly lines can only be generated while the budget is in Draft status.'))
        if not self.date_from or not self.date_to:
            raise UserError(_('Please set both Start Date and End Date before generating monthly lines.'))
        if self.date_to < self.date_from:
            raise UserError(_('End Date cannot be earlier than Start Date.'))

        posts = self.env['account.budget.post'].search([
            ('budget_type', 'in', ('income', 'expense', 'profit_loss')),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ])
        posts_by_type = {
            btype: posts.filtered(lambda p, bt=btype: p.budget_type == bt)
            for btype in ('income', 'expense', 'profit_loss')
        }
        if not any(posts_by_type.values()):
            raise UserError(_(
                'No Budgetary Positions with a Budget Type (Income, Expense, or Profit / Loss) were found. '
                'Please configure at least one Budgetary Position with a Budget Type first.'
            ))

        existing_keys = {
            (line.type, line.date_from, line.date_to)
            for line in self.crossovered_budget_line
        }

        lines_to_create = []
        current = self.date_from.replace(day=1)
        while current <= self.date_to:
            last_day = calendar.monthrange(current.year, current.month)[1]
            month_start = max(self.date_from, current)
            month_end = min(self.date_to, current.replace(day=last_day))
            month_full = current.strftime('%B').lower()
            month_short = current.strftime('%b').lower()
            year_str = str(current.year)

            month_planned = {}
            for btype in ('income', 'expense', 'profit_loss'):
                candidates = posts_by_type[btype]
                if not candidates or (btype, month_start, month_end) in existing_keys:
                    continue

                # Prefer a monthly budgetary position matching month & year if one exists, otherwise use the first one
                chosen = candidates.filtered(
                    lambda p, mf=month_full, ys=year_str: mf in (p.name or '').lower() and ys in (p.name or '').lower()
                )[:1]
                if not chosen:
                    chosen = candidates.filtered(
                        lambda p, ms=month_short, ys=year_str: ms in (p.name or '').lower() and ys in (p.name or '').lower()
                    )[:1]
                if not chosen:
                    chosen = candidates[:1]

                planned_val = chosen._get_planned_total_for_period(month_start, month_end)
                if btype == 'profit_loss' and not planned_val and ('income' in month_planned or 'expense' in month_planned):
                    planned_val = self.currency_id.round(
                        month_planned.get('income', 0.0) - month_planned.get('expense', 0.0)
                    )
                month_planned[btype] = planned_val

                lines_to_create.append({
                    'crossovered_budget_id': self.id,
                    'general_budget_id': chosen.id,
                    'type': btype,
                    'date_from': month_start,
                    'date_to': month_end,
                    'planned_amount': planned_val,
                })
                existing_keys.add((btype, month_start, month_end))

            current += relativedelta(months=1)

        if not lines_to_create:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No New Lines Created'),
                    'message': _('All monthly budget lines for this period already exist.'),
                    'type': 'info',
                    'sticky': False,
                },
            }

        self.env['crossovered.budget.lines'].create(lines_to_create)
        return True

    def action_view_budget_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'om_account_budget.act_crossovered_budget_lines_view'
        )
        action['domain'] = [('crossovered_budget_id', '=', self.id)]
        action['context'] = {
            'default_crossovered_budget_id': self.id,
            'search_default_filter_not_cancelled': False,
        }
        return action

    def action_view_budget_analysis(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'om_account_budget.act_crossovered_budget_lines_view'
        )
        action['view_mode'] = 'pivot,graph,list'
        action['domain'] = [('crossovered_budget_id', '=', self.id)]
        action['context'] = {
            'default_crossovered_budget_id': self.id,
        }
        return action

    def action_budget_confirm(self):
        self.write({'state': 'confirm'})

    def action_budget_draft(self):
        self.write({'state': 'draft'})

    def action_budget_validate(self):
        self.write({'state': 'validate'})

    def action_budget_cancel(self):
        self.write({'state': 'cancel'})

    def action_budget_done(self):
        self.write({'state': 'done'})


class CrossoveredBudgetLines(models.Model):
    _name = "crossovered.budget.lines"
    _description = "Budget Line"

    name = fields.Char(compute='_compute_line_name')
    crossovered_budget_id = fields.Many2one('crossovered.budget', 'Budget', ondelete='cascade', index=True, required=True)
    analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account')
    analytic_plan_id = fields.Many2one('account.analytic.plan', 'Analytic Plan', related='analytic_account_id.plan_id', readonly=True)
    general_budget_id = fields.Many2one('account.budget.post', 'Budgetary Position')
    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    type = fields.Selection([
        ('income', 'Income'),
        ('expense', 'Expense'),
        ('profit_loss', 'Profit / Loss'),
    ], string="Type", required=True)
    paid_date = fields.Date('Paid Date')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    planned_amount = fields.Monetary(
        'Planned Amount', required=True,
        help="Amount you plan to earn or spend for this budget line.")
    practical_amount = fields.Monetary(
        compute='_compute_practical_amount', string='Practical Amount', help="Amount really earned/spent.")
    theoritical_amount = fields.Monetary(
        compute='_compute_theoritical_amount', string='Theoretical Amount',
        help="Amount you are supposed to have earned/spent at this date.")
    variance_amount = fields.Monetary(
        compute='_compute_variance_amount', string='Variance',
        help="Difference between actual and planned amount. Positive is favorable, negative is unfavorable.")
    percentage = fields.Float(
        compute='_compute_percentage', string='Achievement',
        help="Comparison between practical and theoretical amount. This measure tells you if you are below or over budget.")
    company_id = fields.Many2one(related='crossovered_budget_id.company_id', comodel_name='res.company',
        string='Company', store=True, readonly=True)
    is_above_budget = fields.Boolean(compute='_is_above_budget')
    crossovered_budget_state = fields.Selection(related='crossovered_budget_id.state', string='Budget State', store=True, readonly=True)

    @api.model
    def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
        # overrides the default read_group in order to compute the computed fields manually for the group
        fields_list = {'practical_amount', 'theoritical_amount', 'variance_amount', 'percentage'}
        fields = {field.split(':', 1)[0] if field.split(':', 1)[0] in fields_list else field for field in fields}
        result = super(CrossoveredBudgetLines, self).read_group(domain, fields, groupby, offset=offset, limit=limit,
                                                                orderby=orderby, lazy=lazy)
        if any(x in fields for x in fields_list):
            for group_line in result:

                # initialise fields to compute to 0 if they are requested
                if 'practical_amount' in fields:
                    group_line['practical_amount'] = 0.0
                if 'theoritical_amount' in fields:
                    group_line['theoritical_amount'] = 0.0
                if 'variance_amount' in fields:
                    group_line['variance_amount'] = 0.0
                if 'percentage' in fields:
                    group_line['percentage'] = 0.0
                    group_line['practical_amount'] = 0.0
                    group_line['theoritical_amount'] = 0.0

                if group_line.get('__domain'):
                    all_budget_lines_that_compose_group = self.search(group_line['__domain'])
                else:
                    all_budget_lines_that_compose_group = self.search([])
                for budget_line_of_group in all_budget_lines_that_compose_group:
                    if 'practical_amount' in fields or 'percentage' in fields:
                        group_line['practical_amount'] += budget_line_of_group.practical_amount

                    if 'theoritical_amount' in fields or 'percentage' in fields:
                        group_line['theoritical_amount'] += budget_line_of_group.theoritical_amount

                    if 'variance_amount' in fields:
                        group_line['variance_amount'] += budget_line_of_group.variance_amount

                if 'percentage' in fields and group_line['theoritical_amount']:
                    # weighted average ratio (widget="percentage" multiplies by 100 on display)
                    group_line['percentage'] = float(
                        (group_line['practical_amount'] or 0.0) / group_line['theoritical_amount']
                    )

        return result

    @api.onchange('general_budget_id', 'date_from', 'date_to')
    def _onchange_general_budget_id(self):
        for rec in self:
            if rec.general_budget_id and rec.general_budget_id.budget_type:
                rec.type = rec.general_budget_id.budget_type
            if rec.general_budget_id and rec.date_from and rec.date_to and not rec.planned_amount:
                saved_total = rec.general_budget_id._get_planned_total_for_period(rec.date_from, rec.date_to)
                if saved_total:
                    rec.planned_amount = saved_total

    @api.model_create_multi
    def create(self, vals_list):
        BudgetPost = self.env['account.budget.post']
        for vals in vals_list:
            if not vals.get('planned_amount') and vals.get('general_budget_id') and vals.get('date_from') and vals.get('date_to'):
                post = BudgetPost.browse(vals['general_budget_id']).exists()
                if post:
                    saved_total = post._get_planned_total_for_period(vals['date_from'], vals['date_to'])
                    if saved_total:
                        vals['planned_amount'] = saved_total
        return super(CrossoveredBudgetLines, self).create(vals_list)

    @api.onchange('type', 'planned_amount')
    def _onchange_type_amount(self):
        for rec in self:
            if rec.type == 'expense' and rec.planned_amount < 0:
                rec.planned_amount = abs(rec.planned_amount)
            elif rec.type == 'income' and rec.planned_amount < 0:
                rec.planned_amount = abs(rec.planned_amount)

    def _compute_variance_amount(self):
        for line in self:
            if line.type == 'expense' and line.planned_amount >= 0:
                line.variance_amount = line.planned_amount + line.practical_amount
            else:
                line.variance_amount = line.practical_amount - line.planned_amount

    def _is_above_budget(self):
        for line in self:
            if line.type == 'expense' and line.theoritical_amount >= 0:
                line.is_above_budget = abs(line.practical_amount) > line.theoritical_amount
            elif line.theoritical_amount >= 0:
                line.is_above_budget = line.practical_amount > line.theoritical_amount
            else:
                line.is_above_budget = line.practical_amount < line.theoritical_amount

    def _compute_line_name(self):
        #just in case someone opens the budget line in form view
        for line in self:
            computed_name = line.crossovered_budget_id.name
            if line.general_budget_id:
                computed_name += ' - ' + line.general_budget_id.name
            if line.analytic_account_id:
                computed_name += ' - ' + line.analytic_account_id.name
            line.name = computed_name

    def _compute_practical_amount(self):
        for line in self:
            acc_ids = line.general_budget_id.account_ids.ids
            date_to = line.date_to
            date_from = line.date_from
            if not date_from or not date_to:
                line.practical_amount = 0.0
                continue
            if line.analytic_account_id.id:
                analytic_line_obj = self.env['account.analytic.line']
                domain = [('account_id', '=', line.analytic_account_id.id),
                          ('date', '>=', date_from),
                          ('date', '<=', date_to),
                          ]
                if line.company_id:
                    domain += [('company_id', '=', line.company_id.id)]
                if acc_ids:
                    domain += [('general_account_id', 'in', acc_ids)]

                where_query = analytic_line_obj._where_calc(domain)
                analytic_line_obj._apply_ir_rules(where_query, 'read')
                from_string, from_params = where_query.from_clause
                where_string, where_params = where_query.where_clause
                from_clause, where_clause, where_clause_params = from_string, where_string, from_params + where_params

                select = "SELECT SUM(amount) from " + from_clause + " where " + where_clause

            else:
                if not acc_ids:
                    line.practical_amount = 0.0
                    continue
                aml_obj = self.env['account.move.line']
                domain = [('account_id', 'in', acc_ids),
                          ('parent_state', '=', 'posted'),
                          ('date', '>=', date_from),
                          ('date', '<=', date_to),
                          ]
                if line.company_id:
                    domain += [('company_id', '=', line.company_id.id)]
                where_query = aml_obj._where_calc(domain)
                aml_obj._apply_ir_rules(where_query, 'read')
                from_string, from_params = where_query.from_clause
                where_string, where_params = where_query.where_clause
                from_clause, where_clause, where_clause_params = from_string, where_string, from_params + where_params

                select = "SELECT sum(credit)-sum(debit) from " + from_clause + " where " + where_clause

            self.env.cr.execute(select, where_clause_params)
            line.practical_amount = self.env.cr.fetchone()[0] or 0.0

    def _compute_theoritical_amount(self):
        # beware: 'today' variable is mocked in the python tests and thus, its implementation matter
        today = fields.Date.today()
        for line in self:
            if not line.date_from or not line.date_to:
                line.theoritical_amount = 0.00
                continue
            if line.paid_date:
                if today <= line.paid_date:
                    theo_amt = 0.00
                else:
                    theo_amt = line.planned_amount
            else:
                line_timedelta = line.date_to - line.date_from
                elapsed_timedelta = today - line.date_from

                if elapsed_timedelta.days < 0:
                    # If the budget line has not started yet, theoretical amount should be zero
                    theo_amt = 0.00
                elif line_timedelta.days > 0 and today < line.date_to:
                    # If today is between the budget line date_from and date_to
                    theo_amt = (elapsed_timedelta.total_seconds() / line_timedelta.total_seconds()) * line.planned_amount
                else:
                    theo_amt = line.planned_amount
            line.theoritical_amount = theo_amt

    def _compute_percentage(self):
        for line in self:
            if line.theoritical_amount != 0.00:
                line.percentage = float((line.practical_amount or 0.0) / line.theoritical_amount)
            else:
                line.percentage = 0.00

    @api.constrains('general_budget_id', 'analytic_account_id')
    def _must_have_analytical_or_budgetary_or_both(self):
        for rec in self:
            if not rec.analytic_account_id and not rec.general_budget_id:
                raise ValidationError(
                    _("You have to enter at least a budgetary position or analytic account on a budget line."))

    @api.model
    def get_account_breakdown_data(self, line_id, show_zero=False):
        line = self.browse(line_id).exists()
        if not line:
            return {'rows': [], 'total_entries': 0}

        currency = line.currency_id or self.env.company.currency_id
        fmt = lambda amt: formatLang(self.env, amt or 0.0, currency_obj=currency)

        acc_ids = line.general_budget_id.account_ids.ids
        date_from = line.date_from
        date_to = line.date_to
        company_id = line.company_id.id

        stats_by_account = {}
        if date_from and date_to:
            if line.analytic_account_id:
                domain = [
                    ('account_id', '=', line.analytic_account_id.id),
                    ('date', '>=', date_from),
                    ('date', '<=', date_to),
                ]
                if company_id:
                    domain.append(('company_id', '=', company_id))
                if acc_ids:
                    domain.append(('general_account_id', 'in', acc_ids))

                groups = self.env['account.analytic.line']._read_group(
                    domain=domain,
                    groupby=['general_account_id'],
                    aggregates=['amount:sum', '__count'],
                )
                for account, amount, count in groups:
                    if not account:
                        continue
                    amt = amount or 0.0
                    stats_by_account[account.id] = {
                        'debit': abs(amt) if amt < 0 else 0.0,
                        'credit': amt if amt > 0 else 0.0,
                        'practical': amt,
                        'count': count or 0,
                    }
            elif acc_ids:
                domain = [
                    ('account_id', 'in', acc_ids),
                    ('parent_state', '=', 'posted'),
                    ('date', '>=', date_from),
                    ('date', '<=', date_to),
                ]
                if company_id:
                    domain.append(('company_id', '=', company_id))

                groups = self.env['account.move.line']._read_group(
                    domain=domain,
                    groupby=['account_id'],
                    aggregates=['debit:sum', 'credit:sum', '__count'],
                )
                for account, debit, credit, count in groups:
                    if not account:
                        continue
                    d_val = debit or 0.0
                    c_val = credit or 0.0
                    stats_by_account[account.id] = {
                        'debit': d_val,
                        'credit': c_val,
                        'practical': c_val - d_val,
                        'count': count or 0,
                    }

        planned_by_account = {}
        if line.general_budget_id and date_from and date_to:
            plan_recs = self.env['account.budget.post.account.plan'].search([
                ('budget_post_id', '=', line.general_budget_id.id),
                ('date_from', '=', date_from),
                ('date_to', '=', date_to),
            ])
            for pl in plan_recs:
                if pl.planned_amount:
                    planned_by_account[pl.account_id.id] = pl.planned_amount
        has_planned = bool(planned_by_account)

        type_labels = dict(self.env['account.account']._fields['account_type']._description_selection(self.env))
        if show_zero and acc_ids:
            accounts = self.env['account.account'].browse(acc_ids)
        else:
            active_ids = list(set(stats_by_account.keys()) | set(planned_by_account.keys()))
            accounts = self.env['account.account'].browse(active_ids)

        rows = []
        total_entries = 0
        total_debit = 0.0
        total_credit = 0.0
        total_practical = 0.0
        total_planned = 0.0
        total_variance = 0.0

        for acc in accounts:
            info = stats_by_account.get(acc.id, {'debit': 0.0, 'credit': 0.0, 'practical': 0.0, 'count': 0})
            planned_amt = planned_by_account.get(acc.id, 0.0)
            if not show_zero and info['count'] == 0 and info['practical'] == 0.0 and planned_amt == 0.0:
                continue

            if acc.account_type in ('income', 'income_other'):
                badge = 'income'
            elif acc.account_type in ('expense', 'expense_depreciation', 'expense_direct_cost'):
                badge = 'expense'
            else:
                badge = 'other'

            if line.type == 'expense' and planned_amt >= 0:
                variance_amt = planned_amt + info['practical']
            else:
                variance_amt = info['practical'] - planned_amt

            total_entries += info['count']
            total_debit += info['debit']
            total_credit += info['credit']
            total_practical += info['practical']
            total_planned += planned_amt
            total_variance += variance_amt

            rows.append({
                'account_id': acc.id,
                'code': acc.code or '',
                'name': acc.name or '',
                'type_label': type_labels.get(acc.account_type, acc.account_type or ''),
                'type_badge': badge,
                'entry_count': info['count'],
                'planned_fmt': fmt(planned_amt),
                'debit_fmt': fmt(info['debit']),
                'credit_fmt': fmt(info['credit']),
                'practical_fmt': fmt(info['practical']),
                'variance_fmt': fmt(variance_amt),
                'variance_positive': variance_amt > 0,
                'variance_negative': variance_amt < 0,
                'is_negative': info['practical'] < 0,
                '_sort_key': (-max(abs(info['practical']), abs(planned_amt)), acc.code or '', acc.name or ''),
            })

        rows.sort(key=lambda r: r['_sort_key'])
        for r in rows:
            r.pop('_sort_key', None)

        return {
            'line_id': line.id,
            'period': f"{date_from.strftime('%d/%m/%Y')} – {date_to.strftime('%d/%m/%Y')}" if date_from and date_to else '',
            'total_mapped': len(acc_ids),
            'active_count': len([
                aid for aid in (set(stats_by_account.keys()) | set(planned_by_account.keys()))
                if stats_by_account.get(aid, {}).get('count', 0) > 0
                or stats_by_account.get(aid, {}).get('practical', 0.0) != 0.0
                or planned_by_account.get(aid, 0.0) != 0.0
            ]),
            'has_planned': has_planned,
            'rows': rows,
            'total_entries': total_entries,
            'total_planned_fmt': fmt(total_planned),
            'total_debit_fmt': fmt(total_debit),
            'total_credit_fmt': fmt(total_credit),
            'total_practical_fmt': fmt(total_practical),
            'total_variance_fmt': fmt(total_variance),
            'total_variance_positive': total_variance > 0,
            'total_variance_negative': total_variance < 0,
            'total_is_negative': total_practical < 0,
        }

    @api.model
    def action_open_line_account_entries(self, line_id, account_id):
        line = self.browse(line_id).exists()
        account = self.env['account.account'].browse(account_id).exists()
        if not line or not account:
            return False
        if line.analytic_account_id:
            action = self.env['ir.actions.act_window']._for_xml_id(
                'analytic.account_analytic_line_action_entries'
            )
            action['domain'] = [
                ('account_id', '=', line.analytic_account_id.id),
                ('general_account_id', '=', account.id),
                ('date', '>=', line.date_from),
                ('date', '<=', line.date_to),
            ]
            if line.company_id:
                action['domain'].append(('company_id', '=', line.company_id.id))
        else:
            action = self.env['ir.actions.act_window']._for_xml_id(
                'account.action_account_moves_all_a'
            )
            action['domain'] = [
                ('account_id', '=', account.id),
                ('parent_state', '=', 'posted'),
                ('date', '>=', line.date_from),
                ('date', '<=', line.date_to),
            ]
            if line.company_id:
                action['domain'].append(('company_id', '=', line.company_id.id))
        action['name'] = _('%s (%s to %s)') % (account.display_name, line.date_from, line.date_to)
        return action

    def action_open_account_breakdown(self):
        self.ensure_one()
        Wizard = self.env['budget.line.breakdown.wizard']
        wizard = Wizard.create({
            'budget_line_id': self.id,
            'line_ids': Wizard._prepare_breakdown_commands(self, show_zero=False),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Account Breakdown — %s') % (self.general_budget_id.name or self.name or _('Budget Line')),
            'res_model': 'budget.line.breakdown.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'view_id': self.env.ref('om_account_budget.view_budget_line_breakdown_wizard_form').id,
            'target': 'new',
        }

    def action_open_budget_entries(self):
        self.ensure_one()
        if self.analytic_account_id:
            # if there is an analytic account, then the analytic items are loaded
            action = self.env['ir.actions.act_window']._for_xml_id('analytic.account_analytic_line_action_entries')
            action['domain'] = [('account_id', '=', self.analytic_account_id.id),
                                ('date', '>=', self.date_from),
                                ('date', '<=', self.date_to),
                                ]
            if self.company_id:
                action['domain'] += [('company_id', '=', self.company_id.id)]
            if self.general_budget_id:
                action['domain'] += [('general_account_id', 'in', self.general_budget_id.account_ids.ids)]
        else:
            # otherwise the journal entries booked on the accounts of the budgetary position are opened
            action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_moves_all_a')
            action['domain'] = [('account_id', 'in',
                                 self.general_budget_id.account_ids.ids),
                                ('parent_state', '=', 'posted'),
                                ('date', '>=', self.date_from),
                                ('date', '<=', self.date_to),
                                ]
            if self.company_id:
                action['domain'] += [('company_id', '=', self.company_id.id)]
        return action

    @api.constrains('date_from', 'date_to')
    def _line_dates_between_budget_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError(_('"End Date" of the budget line cannot be earlier than "Start Date".'))
            budget_date_from = rec.crossovered_budget_id.date_from
            budget_date_to = rec.crossovered_budget_id.date_to
            if rec.date_from and budget_date_from and budget_date_to:
                date_from = rec.date_from
                if date_from < budget_date_from or date_from > budget_date_to:
                    raise ValidationError(_('"Start Date" of the budget line should be included in the Period of the budget'))
            if rec.date_to and budget_date_from and budget_date_to:
                date_to = rec.date_to
                if date_to < budget_date_from or date_to > budget_date_to:
                    raise ValidationError(_('"End Date" of the budget line should be included in the Period of the budget'))
