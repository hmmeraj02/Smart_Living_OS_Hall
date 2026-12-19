from odoo import api, fields, models, _


class BudgetLineBreakdownWizard(models.TransientModel):
    _name = "budget.line.breakdown.wizard"
    _description = "Budget Line Account Breakdown"

    budget_line_id = fields.Many2one(
        'crossovered.budget.lines', string='Budget Line', required=True, readonly=True
    )
    budget_id = fields.Many2one(
        related='budget_line_id.crossovered_budget_id', string='Budget', readonly=True
    )
    general_budget_id = fields.Many2one(
        related='budget_line_id.general_budget_id', string='Budgetary Position', readonly=True
    )
    analytic_account_id = fields.Many2one(
        related='budget_line_id.analytic_account_id', string='Analytic Account', readonly=True
    )
    type = fields.Selection(
        related='budget_line_id.type', string='Type', readonly=True
    )
    date_from = fields.Date(
        related='budget_line_id.date_from', string='Start Date', readonly=True
    )
    date_to = fields.Date(
        related='budget_line_id.date_to', string='End Date', readonly=True
    )
    currency_id = fields.Many2one(
        related='budget_line_id.currency_id', readonly=True
    )
    planned_amount = fields.Monetary(
        related='budget_line_id.planned_amount', string='Planned Amount', readonly=True
    )
    practical_amount = fields.Monetary(
        related='budget_line_id.practical_amount', string='Practical Amount', readonly=True
    )
    variance_amount = fields.Monetary(
        related='budget_line_id.variance_amount', string='Variance', readonly=True
    )
    percentage = fields.Float(
        related='budget_line_id.percentage', string='Achievement', readonly=True
    )
    show_zero_accounts = fields.Boolean(
        string='Show Zero-Activity Accounts', default=False,
        help="Enable to also display mapped accounts with no postings during this period."
    )
    line_ids = fields.One2many(
        'budget.line.breakdown.line', 'wizard_id', string='Account Breakdown'
    )

    @api.model
    def _prepare_breakdown_commands(self, budget_line, show_zero=False):
        commands = [(5, 0, 0)]
        if not budget_line or not budget_line.date_from or not budget_line.date_to:
            return commands

        acc_ids = budget_line.general_budget_id.account_ids.ids
        date_from = budget_line.date_from
        date_to = budget_line.date_to
        company_id = budget_line.company_id.id

        stats_by_account = {}
        if budget_line.analytic_account_id:
            domain = [
                ('account_id', '=', budget_line.analytic_account_id.id),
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

        if show_zero and acc_ids:
            accounts = self.env['account.account'].browse(acc_ids)
        else:
            accounts = self.env['account.account'].browse(list(stats_by_account.keys()))

        rows = []
        for acc in accounts:
            info = stats_by_account.get(acc.id, {'debit': 0.0, 'credit': 0.0, 'practical': 0.0, 'count': 0})
            if not show_zero and info['count'] == 0 and info['practical'] == 0.0:
                continue
            rows.append({
                'account_id': acc.id,
                'entry_count': info['count'],
                'debit': info['debit'],
                'credit': info['credit'],
                'practical_amount': info['practical'],
                '_sort_key': (-abs(info['practical']), acc.code or '', acc.name or ''),
            })

        rows.sort(key=lambda r: r['_sort_key'])
        for row in rows:
            row.pop('_sort_key', None)
            commands.append((0, 0, row))

        return commands

    @api.onchange('show_zero_accounts')
    def _onchange_show_zero_accounts(self):
        for rec in self:
            if rec.budget_line_id:
                rec.line_ids = self._prepare_breakdown_commands(
                    rec.budget_line_id, show_zero=rec.show_zero_accounts
                )


class BudgetLineBreakdownLine(models.TransientModel):
    _name = "budget.line.breakdown.line"
    _description = "Budget Line Account Breakdown Line"

    wizard_id = fields.Many2one(
        'budget.line.breakdown.wizard', string='Wizard', ondelete='cascade', required=True
    )
    account_id = fields.Many2one('account.account', string='Account', readonly=True)
    account_code = fields.Char(related='account_id.code', string='Code', readonly=True)
    account_name = fields.Char(related='account_id.name', string='Account Name', readonly=True)
    account_type = fields.Selection(related='account_id.account_type', string='Type', readonly=True)
    currency_id = fields.Many2one(related='wizard_id.currency_id', readonly=True)
    entry_count = fields.Integer(string='Entries', readonly=True)
    debit = fields.Monetary(string='Debit', currency_field='currency_id', readonly=True)
    credit = fields.Monetary(string='Credit', currency_field='currency_id', readonly=True)
    practical_amount = fields.Monetary(
        string='Practical Amount', currency_field='currency_id', readonly=True
    )

    def action_open_account_entries(self):
        self.ensure_one()
        line = self.wizard_id.budget_line_id
        if line.analytic_account_id:
            action = self.env['ir.actions.act_window']._for_xml_id(
                'analytic.account_analytic_line_action_entries'
            )
            action['domain'] = [
                ('account_id', '=', line.analytic_account_id.id),
                ('general_account_id', '=', self.account_id.id),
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
                ('account_id', '=', self.account_id.id),
                ('parent_state', '=', 'posted'),
                ('date', '>=', line.date_from),
                ('date', '<=', line.date_to),
            ]
            if line.company_id:
                action['domain'].append(('company_id', '=', line.company_id.id))
        action['name'] = _('%s — %s to %s') % (
            self.account_id.display_name, line.date_from, line.date_to
        )
        return action
