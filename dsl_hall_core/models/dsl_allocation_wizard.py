# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date
from html import escape


class DslAllocationWizard(models.TransientModel):
    _name = 'dsl.allocation.wizard'
    _description = 'Allocation Action Wizard'

    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Allocation')
    renew_id = fields.Many2one('dsl.sl.allocation.renew', string='Renewal')
    cancel_id = fields.Many2one('dsl.sl.allocation.cancel', string='Cancellation')

    target_model = fields.Char(string='Target Model')
    target_ids_str = fields.Char(string='Target IDs')

    action_type = fields.Selection([
        ('sl_recommend', 'Hall Recommend'),
        ('accounts_recommend', 'Accounts Recommend'),
        ('provost_approve', 'Provost Approve')
    ], string='Action Type', required=True)
    note = fields.Text(string='Note')

    require_payment_confirm = fields.Boolean(string='Require Payment Confirmation', default=False)
    payment_confirmed = fields.Boolean(string='Payment Confirmed', default=False)
    payment_warning_html = fields.Html(string='Payment Warning', readonly=True, sanitize=False)

    @api.model
    def _build_payment_warning_html(self, unpaid_rows, total_count):
        unpaid_count = len(unpaid_rows)
        if total_count == 1:
            r = unpaid_rows[0]
            return (
                '<div class="alert alert-warning mb-0" role="alert">'
                '<h5 class="alert-heading mb-2">'
                '<i class="fa fa-exclamation-triangle me-2"></i>Payment Pending Confirmation'
                '</h5>'
                f'<p class="mb-2">Payment is not yet completed for <strong>{escape(r["name"])}</strong> '
                f'({escape(r["student"])}):</p>'
                '<ul class="mb-2">'
                f'<li><strong>Total Payable:</strong> {escape(r["payable"])}</li>'
                f'<li><strong>Total Paid:</strong> {escape(r["paid"])}</li>'
                f'<li><strong>Remaining Due:</strong> <span class="text-danger fw-bold">{escape(r["due"])}</span> '
                f'({escape(r["status"])})</li>'
                '</ul>'
                '<p class="mb-0 fw-bold">Do you want to proceed with Accounts Recommendation anyway?</p>'
                '</div>'
            )

        rows_html = ''
        display_rows = unpaid_rows[:15]
        for r in display_rows:
            rows_html += (
                '<tr>'
                f'<td>{escape(r["name"])}</td>'
                f'<td>{escape(r["student"])}</td>'
                f'<td class="text-end">{escape(r["payable"])}</td>'
                f'<td class="text-end">{escape(r["paid"])}</td>'
                f'<td class="text-end text-danger fw-bold">{escape(r["due"])}</td>'
                f'<td class="text-center">{escape(r["status"])}</td>'
                '</tr>'
            )
        more_html = ''
        if unpaid_count > 15:
            more_html = f'<p class="text-muted small mb-2">...and {unpaid_count - 15} more record(s) with pending payment.</p>'

        return (
            '<div class="alert alert-warning mb-0" role="alert">'
            '<h5 class="alert-heading mb-2">'
            '<i class="fa fa-exclamation-triangle me-2"></i>Payment Pending Confirmation'
            '</h5>'
            f'<p class="mb-2">Out of <strong>{total_count}</strong> selected record(s), '
            f'<strong>{unpaid_count}</strong> record(s) still have pending payment:</p>'
            '<div style="max-height: 220px; overflow-y: auto;" class="mb-2">'
            '<table class="table table-sm table-bordered mb-0 bg-white">'
            '<thead><tr>'
            '<th>Reference</th><th>Student</th>'
            '<th class="text-end">Payable</th><th class="text-end">Paid</th>'
            '<th class="text-end">Due</th><th class="text-center">Status</th>'
            '</tr></thead>'
            f'<tbody>{rows_html}</tbody>'
            '</table>'
            '</div>'
            f'{more_html}'
            '<p class="mb-0 fw-bold">Do you want to proceed with Accounts Recommendation anyway?</p>'
            '</div>'
        )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        action_type = res.get('action_type') or ctx.get('default_action_type')

        target_model = False
        target_ids = []
        if res.get('allocation_id') or ctx.get('default_allocation_id'):
            target_model = 'dsl.sl.allocation.request'
            target_ids = [res.get('allocation_id') or ctx.get('default_allocation_id')]
        elif res.get('renew_id') or ctx.get('default_renew_id'):
            target_model = 'dsl.sl.allocation.renew'
            target_ids = [res.get('renew_id') or ctx.get('default_renew_id')]
        elif res.get('cancel_id') or ctx.get('default_cancel_id'):
            target_model = 'dsl.sl.allocation.cancel'
            target_ids = [res.get('cancel_id') or ctx.get('default_cancel_id')]
        elif ctx.get('active_model') and ctx.get('active_ids'):
            target_model = ctx.get('active_model')
            target_ids = ctx.get('active_ids', [])

        if target_model and target_ids:
            res['target_model'] = target_model
            res['target_ids_str'] = ','.join(str(i) for i in target_ids)
            targets = self.env[target_model].browse(target_ids)

            if action_type == 'accounts_recommend':
                for t in targets:
                    if t.state != 'sl_recommended':
                        raise UserError('All selected records must be in "Hall Recommended" state for Accounts Approval.')

                unpaid_rows = []
                for t in targets:
                    if target_model in ('dsl.sl.allocation.request', 'dsl.sl.allocation.renew'):
                        required_amount = t.allowed_amount if t.allowed_amount > 0 else t.total_payable
                        if t.payment_status != 'paid' or t.total_paid < required_amount or t.total_due > 0:
                            status_label = dict(t._fields['payment_status'].selection).get(t.payment_status, 'Unpaid')
                            unpaid_rows.append({
                                'name': t.name or '',
                                'student': t.student_id.display_name or '',
                                'payable': f"{t.total_payable:,.2f}",
                                'paid': f"{t.total_paid:,.2f}",
                                'due': f"{t.total_due:,.2f}",
                                'status': status_label,
                            })
                    elif target_model == 'dsl.sl.allocation.cancel':
                        if t.total_due > 0:
                            unpaid_rows.append({
                                'name': t.name or '',
                                'student': t.student_id.display_name or '',
                                'payable': '-',
                                'paid': '-',
                                'due': f"{t.total_due:,.2f}",
                                'status': 'Due',
                            })

                if unpaid_rows:
                    res['require_payment_confirm'] = True
                    res['payment_confirmed'] = False
                    res['payment_warning_html'] = self._build_payment_warning_html(unpaid_rows, len(targets))
                else:
                    res['require_payment_confirm'] = False
                    res['payment_confirmed'] = True
        return res

    def _get_target_record(self):
        if self.allocation_id: return self.allocation_id
        if self.renew_id: return self.renew_id
        if self.cancel_id: return self.cancel_id
        return False

    def _get_targets(self):
        targets = []
        if self.allocation_id:
            targets.append(self.allocation_id)
        elif self.renew_id:
            targets.append(self.renew_id)
        elif self.cancel_id:
            targets.append(self.cancel_id)

        if not targets and self.target_model and self.target_ids_str:
            ids = [int(x) for x in self.target_ids_str.split(',') if x.strip().isdigit()]
            if ids:
                targets = self.env[self.target_model].browse(ids)

        if not targets:
            model = self.env.context.get('active_model')
            active_ids = self.env.context.get('active_ids', [])
            if active_ids and model and model != self._name:
                targets = self.env[model].browse(active_ids)
        return targets

    def action_proceed_payment_confirm(self):
        self.ensure_one()
        self.payment_confirmed = True
        return {
            'name': 'Provide Note',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': dict(self.env.context),
        }

    def action_confirm(self):
        self.ensure_one()
        targets = self._get_targets()
        if not targets:
            return

        for target in targets:
            if self.action_type == 'sl_recommend':
                if target.state != 'submitted':
                    raise UserError('All selected records must be in "Submitted" state for Hall Recommendation.')
                if target._name in ('dsl.sl.allocation.request', 'dsl.sl.allocation.renew') and not target.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
                    raise UserError(f'You must create an invoice for {target.name} before Hall Recommendation.')
                target.sl_recommend_note = self.note
                target.state = 'sl_recommended'
                target.sl_recommend_status = 'recommended'
                target.sl_recommend_date = date.today()
            elif self.action_type == 'accounts_recommend':
                if target.state != 'sl_recommended':
                    raise UserError('All selected records must be in "Hall Recommended" state for Accounts Approval.')
                if hasattr(target, 'action_accounts_recommend'):
                    target.action_accounts_recommend()
                target.state = 'accounts_recommended'
                target.accounts_recommend_note = self.note
                target.accounts_recommend_status = 'recommended'
                target.accounts_recommend_date = date.today()
            elif self.action_type == 'provost_approve':
                if target.state != 'accounts_recommended':
                    raise UserError('All selected records must be in "Accounts Recommended" state for Provost Approval.')
                if hasattr(target, 'action_provost_approve'):
                    target.action_provost_approve()
                target.state = 'provost_approved'
                target.provost_approve_note = self.note
                target.provost_approve_status = 'approved'
                target.provost_approve_date = date.today()

    def action_reject(self):
        self.ensure_one()
        targets = self._get_targets()
        if not targets:
            return

        for target in targets:
            if self.action_type == 'sl_recommend':
                target.sl_recommend_note = self.note
                target.sl_recommend_status = 'rejected'
                target.sl_recommend_date = date.today()
            elif self.action_type == 'accounts_recommend':
                target.accounts_recommend_note = self.note
                target.accounts_recommend_status = 'rejected'
                target.accounts_recommend_date = date.today()
            elif self.action_type == 'provost_approve':
                target.provost_approve_note = self.note
                target.provost_approve_status = 'rejected'
                target.provost_approve_date = date.today()
            target.state = 'cancelled'
