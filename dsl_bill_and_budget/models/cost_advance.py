# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)


class CostAdvance(models.Model):
    _name = 'cost.advance'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Cost Advance'
    _rec_name = 'advance_display_name'

    def _default_supervisor(self):
        user = self.env.user
        employee = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)
        if employee and employee.parent_id and employee.parent_id.user_id:
            return employee.parent_id.user_id.id
        return False

    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Assign To',
        store=True,
        default=lambda self: self.env.uid
    )
    vendor_name = fields.Many2one(
        comodel_name="res.partner",
        string='Vendor Name',
        store=True,
    )
    note = fields.Text('Note')
    ref_no = fields.Char('Reference No', copy=False, default='New')
    work_order_number = fields.Many2one(
        'work.order',
        string='Work Order Number',
        domain="[('job_create_id', '=', name_job_create)]"
    )
    date = fields.Date('Date')
    items = fields.One2many('cost.advance.items', 'summary_id', string='Items')
    subtotal = fields.Float('Subtotal', compute='_compute_subtotal', store=True)
    vat_rate = fields.Float(string='VAT (%)', default=0.0)
    is_vat_excluded = fields.Boolean(string='VAT Excluded', default=False)
    vat_type = fields.Selection([
        ('included', 'Included'),
        ('excluded', '+ Add Extra'),
    ], string='VAT Type', default='included', store=True, compute='_compute_vat_type', inverse='_inverse_vat_type')
    vat_amount = fields.Float(string='VAT Amount', compute='_compute_tax_amounts', store=True)
    ait_rate = fields.Float(string='AIT (%)', default=0.0)
    is_ait_excluded = fields.Boolean(string='AIT Excluded', default=False)
    ait_type = fields.Selection([
        ('included', 'Included'),
        ('excluded', '+ Add Extra'),
    ], string='AIT Type', default='included', store=True, compute='_compute_ait_type', inverse='_inverse_ait_type')
    ait_amount = fields.Float(string='AIT Amount', compute='_compute_tax_amounts', store=True)
    total_tax_amount = fields.Float(string='Total Tax', compute='_compute_tax_amounts', store=True)
    subtotal_label = fields.Char(string='Subtotal Label', compute='_compute_tax_summary_labels', store=True)
    tax_excluded_label = fields.Char(string='Tax Excluded Label', compute='_compute_tax_summary_labels', store=True)
    tax_excluded_amount = fields.Float(string='Tax Excluded Amount', compute='_compute_tax_summary_labels', store=True)
    has_tax_excluded = fields.Boolean(string='Has Tax Excluded', compute='_compute_tax_summary_labels', store=True)
    tax_totals_summary_html = fields.Html('Tax and Total Summary', compute='_compute_tax_totals_summary_html', sanitize=False)
    name_job_center = fields.Many2one('job.center', string='Cost Center')
    name_job_create = fields.Many2one(
        'job.create',
        string='Job Name',
        domain="[('job_center_id', '=', name_job_center)]"
    )
    budget_name = fields.Char(
        string='Budget Name',
        compute='_compute_budget_name',
        store=True,
        readonly=False,
    )
    super_visor = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Supervisor',
        readonly=True,
        store=True,
        default=_default_supervisor
    )
    t_budget_from_job_summary = fields.Float('Budget from Job Summary', readonly=True)
    advance_amount = fields.Float(
        string='Advance Request Amount',
        compute='_compute_advance_amount',
        store=True,
        readonly=False,
    )
    advance_approve = fields.Float(
        string='Advance Approve Amount',
        compute='_compute_advance_approve_amount',
        store=True,
        readonly=False,
    )
    is_percentage = fields.Boolean(
        string='Percentage',
        default=False,
    )
    advance_number = fields.Char('Advance Name', required=True)
    advance_display_name = fields.Char(
        string='Advance Name',
        compute='_compute_tree_overview',
        store=True,
    )
    forward_to_user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Forward To',
        compute='_compute_tree_overview',
        store=True,
    )
    advance_status_label = fields.Char(
        string='Status',
        compute='_compute_tree_overview',
        store=True,
    )
    approver = fields.One2many('cost.advance.approver', 'approver_id', string='Approver')
    accounts_team_id = fields.Many2one(
        'accounts.team',
        string='Accounts Team',
        tracking=True,
        copy=False,
    )
    accounts_user_id = fields.Many2one(
        'res.users',
        string='Accounts Responsible',
        domain=[('share', '=', False)],
        tracking=True,
        copy=False,
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('forwarded', 'Forwarded'),
        ('approved', 'Approved'),
        ('accounts', 'Accounts'),
        ('payment_ready', 'Payment Ready'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
    ], string='State', default='draft', readonly=True, copy=False, tracking=True)

    input_performance_type = fields.Selection([
        ('recommendation', 'Forwarded'),
        ('approve', 'Approved'),
        ('reject', 'Rejected')
    ], string='Performance Type')
    input_forward_to_user_id = fields.Many2one('res.users', string='Forward To', domain=[('share', '=', False)])
    input_note = fields.Text(string='Note')
    can_approve_or_forward = fields.Boolean(compute='_compute_can_approve_or_forward')
    app_amount = fields.Float('Budget Approved Amount', compute='_compute_app_amount', store=True, readonly=True)
    total_advance_approve = fields.Float(
        'Total Advance Paid',
        compute='_compute_total_advance_approve',
        store=True,
        readonly=True
    )
    invoice_id = fields.Many2one('account.move', string='Invoice', readonly=True, copy=False)

    @api.depends(
        'state',
        'user_id',
        'create_uid',
        'forward_to_user_id',
        'approver.option',
        'approver.recommended_user_id',
    )
    def _compute_can_approve_or_forward(self):
        uid = self.env.uid
        for record in self:
            if record.state == 'draft':
                record.can_approve_or_forward = (
                    not record.id
                    or not record.user_id
                    or record.user_id.id == uid
                    or (record.create_uid and record.create_uid.id == uid)
                )
            elif record.state == 'forwarded':
                record.can_approve_or_forward = bool(
                    record.forward_to_user_id and record.forward_to_user_id.id == uid
                )
            else:
                record.can_approve_or_forward = False

    @api.onchange('user_id')
    def _onchange_user_id(self):
        new_supervisor = False
        if self.user_id:
            employee = self.env['hr.employee'].search([('user_id', '=', self.user_id.id)], limit=1)
            if employee and employee.parent_id and employee.parent_id.user_id:
                new_supervisor = employee.parent_id.user_id
        if self.super_visor != new_supervisor:
            self.super_visor = new_supervisor

    @api.onchange('name_job_center')
    def _onchange_name_job_center(self):
        if self.name_job_center and self.name_job_create and self.name_job_create.job_center_id != self.name_job_center:
            self.name_job_create = False

    @api.onchange('name_job_create')
    def _onchange_name_job_create(self):
        if self.name_job_create:
            if self.name_job_create.job_center_id and not self.name_job_center:
                self.name_job_center = self.name_job_create.job_center_id
            self.user_id = self.name_job_create.user_id
            self.super_visor = self.name_job_create.super_visor
            job_summary = self.env['job.summary'].search(
                [('job_create_id', '=', self.name_job_create.id), ('state', '=', 'approved')],
                limit=1
            )
            if not job_summary:
                job_summary = self.env['job.summary'].search(
                    [('job_create_id', '=', self.name_job_create.id)],
                    limit=1
                )
            if job_summary and job_summary.budget_name:
                self.budget_name = job_summary.budget_name
            elif job_summary and job_summary.name:
                self.budget_name = job_summary.name
            else:
                self.budget_name = False
            return {
                'domain': {
                    'work_order_number': [('job_create_id', '=', self.name_job_create.id)]
                }
            }
        return {
            'domain': {
                'work_order_number': []
            }
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('advance_number') and not vals.get('name_job_create') and not vals.get('items'):
                raise ValidationError(_("Cannot save an empty Advance Request. Please enter an Advance Name."))
            if not vals.get('ref_no') or vals.get('ref_no') in ['/', 'New']:
                vals['ref_no'] = self.env['bill.budget.ref.mixin']._get_ref_code(
                    'dsl.cost.advance.ref', 'ADV', date_val=vals.get('date') or fields.Date.today()
                )
        return super().create(vals_list)

    @api.depends('is_vat_excluded')
    def _compute_vat_type(self):
        for record in self:
            record.vat_type = 'excluded' if record.is_vat_excluded else 'included'

    def _inverse_vat_type(self):
        for record in self:
            record.is_vat_excluded = (record.vat_type == 'excluded')

    @api.depends('is_ait_excluded')
    def _compute_ait_type(self):
        for record in self:
            record.ait_type = 'excluded' if record.is_ait_excluded else 'included'

    def _inverse_ait_type(self):
        for record in self:
            record.is_ait_excluded = (record.ait_type == 'excluded')

    @api.depends('items.total')
    def _compute_subtotal(self):
        for record in self:
            record.subtotal = sum(record.items.mapped('total'))

    @api.depends('subtotal', 'vat_rate', 'is_vat_excluded', 'vat_type', 'ait_rate', 'is_ait_excluded', 'ait_type')
    def _compute_tax_amounts(self):
        for record in self:
            s = record.subtotal or 0.0
            v_rate = record.vat_rate or 0.0
            a_rate = record.ait_rate or 0.0

            record.vat_amount = round(s * (v_rate / 100.0), 2) if v_rate else 0.0
            record.ait_amount = round(s * (a_rate / 100.0), 2) if a_rate else 0.0
            record.total_tax_amount = record.vat_amount + record.ait_amount

    @api.depends('vat_rate', 'is_vat_excluded', 'vat_type', 'ait_rate', 'is_ait_excluded', 'ait_type', 'vat_amount', 'ait_amount')
    def _compute_tax_summary_labels(self):
        for record in self:
            vat_rate = record.vat_rate or 0.0
            ait_rate = record.ait_rate or 0.0
            is_vat_excluded = record.is_vat_excluded or (record.vat_type == 'excluded')
            is_ait_excluded = record.is_ait_excluded or (record.ait_type == 'excluded')
            vat_amt = record.vat_amount or 0.0
            ait_amt = record.ait_amount or 0.0

            def fmt_rate(r):
                return f"{int(r)}%" if float(r).is_integer() else f"{r}%"

            included_parts = []
            if vat_rate > 0 and not is_vat_excluded:
                included_parts.append(f"VAT {fmt_rate(vat_rate)}")
            if ait_rate > 0 and not is_ait_excluded:
                included_parts.append(f"AIT {fmt_rate(ait_rate)}")

            if included_parts:
                record.subtotal_label = f"Subtotal (Including {' & '.join(included_parts)})"
            else:
                record.subtotal_label = "Subtotal"

            excluded_parts = []
            excluded_amt = 0.0
            if vat_rate > 0 and is_vat_excluded:
                excluded_parts.append(f"VAT {fmt_rate(vat_rate)}")
                excluded_amt += vat_amt
            if ait_rate > 0 and is_ait_excluded:
                excluded_parts.append(f"AIT {fmt_rate(ait_rate)}")
                excluded_amt += ait_amt

            record.tax_excluded_label = f"{' & '.join(excluded_parts)}" if excluded_parts else ""
            record.tax_excluded_amount = excluded_amt
            record.has_tax_excluded = bool(excluded_parts)

    @api.depends(
        'items.total', 'subtotal', 'vat_amount', 'is_vat_excluded', 'vat_type',
        'ait_amount', 'is_ait_excluded', 'ait_type'
    )
    def _compute_advance_amount(self):
        for record in self:
            if record.items:
                s = record.subtotal or 0.0
                is_vat_exc = record.is_vat_excluded or (record.vat_type == 'excluded')
                is_ait_exc = record.is_ait_excluded or (record.ait_type == 'excluded')
                vat_add = record.vat_amount if is_vat_exc else 0.0
                ait_add = record.ait_amount if is_ait_exc else 0.0
                record.advance_amount = round(s + vat_add + ait_add, 2)
            elif not record.advance_amount:
                record.advance_amount = 0.0

    @api.depends('advance_amount', 'subtotal', 'items.total', 'tax_excluded_amount')
    def _compute_advance_approve_amount(self):
        for record in self:
            if record.state in ['draft', 'forwarded'] or not record.advance_approve:
                record.advance_approve = record.advance_amount or record.subtotal

    @api.depends(
        'subtotal', 'subtotal_label', 'tax_excluded_label', 'tax_excluded_amount',
        'has_tax_excluded', 'advance_amount'
    )
    def _compute_tax_totals_summary_html(self):
        for record in self:
            subtotal = record.subtotal or 0.0
            total_advance = record.advance_amount or subtotal
            subtotal_label = f"{record.subtotal_label or 'Subtotal'}:"
            has_tax_excluded = record.has_tax_excluded
            tax_excluded_label = f"{record.tax_excluded_label}:" if record.tax_excluded_label else ""
            tax_excluded_amt = record.tax_excluded_amount or 0.0

            def fmt_amt(val):
                return f"{val:,.2f}"

            rows = []
            rows.append(f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                        {subtotal_label}
                    </td>
                    <td style="text-align: right; padding: 5px 0; width: 130px; white-space: nowrap; font-weight: 600; color: #212529;">
                        {fmt_amt(subtotal)}
                    </td>
                </tr>
            """)

            if has_tax_excluded:
                rows.append(f"""
                    <tr style="border-bottom: 1px solid #dee2e6;">
                        <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                            {tax_excluded_label}
                        </td>
                        <td style="text-align: right; padding: 5px 0; width: 130px; white-space: nowrap; color: #212529;">
                            {fmt_amt(tax_excluded_amt)}
                        </td>
                    </tr>
                """)

            rows.append(f"""
                <tr style="border-top: 2px solid #212529;">
                    <td style="text-align: right; padding: 9px 16px 5px 0; font-size: 15px; font-weight: 700; color: #212529; white-space: nowrap;">
                        Total Advance:
                    </td>
                    <td style="text-align: right; padding: 9px 0 5px 0; width: 130px; font-size: 16px; font-weight: 700; color: #0d6efd; white-space: nowrap;">
                        {fmt_amt(total_advance)}
                    </td>
                </tr>
            """)

            record.tax_totals_summary_html = f"""
                <div style="display: flex; justify-content: flex-end; width: 100%;">
                    <table style="min-width: 360px; border-collapse: collapse; font-size: 13.5px; font-family: inherit;">
                        <tbody>
                            {''.join(rows)}
                        </tbody>
                    </table>
                </div>
            """

    @api.onchange('vat_rate', 'vat_type', 'is_vat_excluded', 'ait_rate', 'ait_type', 'is_ait_excluded')
    def _onchange_tax_rates(self):
        if self.vat_type:
            self.is_vat_excluded = (self.vat_type == 'excluded')
        if self.ait_type:
            self.is_ait_excluded = (self.ait_type == 'excluded')
        self._compute_tax_amounts()
        self._compute_tax_summary_labels()
        self._compute_advance_amount()
        self._compute_advance_approve_amount()
        self._compute_tax_totals_summary_html()

    @api.onchange('items', 'subtotal', 'advance_amount')
    def _onchange_items_sync_advance_amount(self):
        self._compute_tax_amounts()
        self._compute_tax_summary_labels()
        if self.items:
            self._compute_advance_amount()
        if self.state in ['draft', 'forwarded']:
            self.advance_approve = self.advance_amount or self.subtotal
        self._compute_tax_totals_summary_html()

    @api.onchange('is_percentage')
    def _onchange_is_percentage(self):
        for item in self.items:
            item._compute_total()
        self._compute_subtotal()
        self._compute_tax_amounts()
        self._compute_tax_summary_labels()
        if self.items:
            self._compute_advance_amount()
        if self.state in ['draft', 'forwarded']:
            self.advance_approve = self.advance_amount or self.subtotal
        self._compute_tax_totals_summary_html()

    def write(self, vals):
        res = super(CostAdvance, self).write(vals)
        tax_or_pct_fields = {
            'is_percentage', 'vat_rate', 'vat_type', 'is_vat_excluded',
            'ait_rate', 'ait_type', 'is_ait_excluded',
        }
        if tax_or_pct_fields.intersection(vals.keys()):
            for record in self:
                if 'is_percentage' in vals:
                    record.items._compute_total()
                record._compute_subtotal()
                record._compute_tax_amounts()
                record._compute_tax_summary_labels()
                if record.items:
                    record._compute_advance_amount()
                if 'advance_approve' not in vals and record.state in ['draft', 'forwarded']:
                    record.advance_approve = record.advance_amount or record.subtotal
        return res

    def action_to_accounts(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_("Only approved requests can be sent to accounts."))
        if not self.accounts_team_id and not self.accounts_user_id:
            raise ValidationError(_("Please select an Accounts Team before proceeding to Accounts."))

        self.state = 'accounts'
        recipients = self.env['res.users']
        if self.accounts_team_id:
            recipients = self.accounts_team_id.member_ids
            if self.accounts_team_id.leader_id:
                recipients |= self.accounts_team_id.leader_id
            primary_user = self.accounts_team_id.leader_id or (self.accounts_team_id.member_ids and self.accounts_team_id.member_ids[0]) or False
            self.forward_to_user_id = primary_user
            if not self.accounts_user_id and primary_user:
                self.accounts_user_id = primary_user
        elif self.accounts_user_id:
            recipients = self.accounts_user_id
            self.forward_to_user_id = self.accounts_user_id

        for user in recipients:
            self._send_forward_notification(user)

        try:
            email_from = self.env.user.email_formatted or self.env.company.email_formatted or 'noreply@localhost'
            target_name = self.accounts_team_id.name if self.accounts_team_id else (self.accounts_user_id.name if self.accounts_user_id else '')
            self.message_post(
                body=_("Advance request forwarded to Accounts Team '%s' by %s.") % (target_name, self.env.user.name),
                email_from=email_from,
            )
        except Exception as e:
            _logger.warning("Failed to post accounts forward message: %s", str(e))

    def action_payment_ready(self):
        self.ensure_one()
        if self.state != 'accounts':
            raise UserError(_("Request must be in Accounts stage to mark as Payment Ready."))
        self.state = 'payment_ready'
        try:
            email_from = self.env.user.email_formatted or self.env.company.email_formatted or 'noreply@localhost'
            self.message_post(
                body=_("Advance request marked as Payment Ready by %s.") % self.env.user.name,
                email_from=email_from,
            )
        except Exception as e:
            _logger.warning("Failed to post payment ready message: %s", str(e))

    def mark_as_paid(self):
        self.ensure_one()
        if self.state in ['payment_ready', 'approved', 'accounts']:
            self.state = 'paid'
            try:
                email_from = self.env.user.email_formatted or self.env.company.email_formatted or 'noreply@localhost'
                self.message_post(
                    body=_("Advance request marked as Paid by %s.") % self.env.user.name,
                    email_from=email_from,
                )
            except Exception as e:
                _logger.warning("Failed to post paid message: %s", str(e))

    @api.depends('name_job_create')
    def _compute_app_amount(self):
        for advance in self:
            if advance.name_job_create:
                job_summary = self.env['job.summary'].search(
                    [('job_create_id', '=', advance.name_job_create.id), ('state', '=', 'approved')],
                    limit=1
                )
                if not job_summary:
                    job_summary = self.env['job.summary'].search(
                        [('job_create_id', '=', advance.name_job_create.id)],
                        limit=1
                    )
                if job_summary and job_summary.state == 'approved':
                    advance.app_amount = (job_summary.app_total or 0.0) + (job_summary.apptotal or 0.0)
                else:
                    advance.app_amount = 0.0
            else:
                advance.app_amount = 0.0

    @api.depends('work_order_number', 'advance_approve')
    def _compute_total_advance_approve(self):
        for advance in self:
            if advance.work_order_number:
                advance_records = self.search([
                    ('work_order_number', '=', advance.work_order_number.id),
                    ('state', 'in', ['approved', 'accounts', 'payment_ready', 'paid'])
                ])
                total_advance_approve = sum(advance_records.mapped('advance_approve'))
                advance.total_advance_approve = total_advance_approve
            else:
                advance.total_advance_approve = 0.0

    @api.depends('name_job_create')
    def _compute_budget_name(self):
        for advance in self:
            if advance.name_job_create:
                job_summary = self.env['job.summary'].search(
                    [('job_create_id', '=', advance.name_job_create.id), ('state', '=', 'approved')],
                    limit=1
                )
                if not job_summary:
                    job_summary = self.env['job.summary'].search(
                        [('job_create_id', '=', advance.name_job_create.id)],
                        limit=1
                    )
                if job_summary and job_summary.budget_name:
                    advance.budget_name = job_summary.budget_name
                elif job_summary and job_summary.name:
                    advance.budget_name = job_summary.name
                else:
                    advance.budget_name = False
            else:
                advance.budget_name = False

    @api.depends(
        'state',
        'advance_number',
        'name_job_create.name',
        'approver.option',
        'approver.recommended_user_id',
        'approver.time_of_approval',
        'accounts_team_id',
        'accounts_team_id.leader_id',
        'accounts_team_id.member_ids',
        'accounts_user_id',
    )
    def _compute_tree_overview(self):
        for advance in self:
            advance.advance_display_name = advance.advance_number or (f"Advance #{advance.id}" if advance.id else '') or (advance.name_job_create.name if advance.name_job_create else '')

            if advance.state == 'accounts':
                if advance.accounts_team_id:
                    advance.forward_to_user_id = advance.accounts_team_id.leader_id or (advance.accounts_team_id.member_ids and advance.accounts_team_id.member_ids[0]) or advance.accounts_user_id
                elif advance.accounts_user_id:
                    advance.forward_to_user_id = advance.accounts_user_id
                else:
                    advance.forward_to_user_id = False
            else:
                recommendation_lines = advance.approver.filtered(
                    lambda line: line.option == 'recommendation' and line.recommended_user_id
                )
                if recommendation_lines:
                    recommendation_lines = recommendation_lines.sorted(
                        key=lambda line: (line.time_of_approval or fields.Datetime.now(), line.id),
                        reverse=True,
                    )
                    advance.forward_to_user_id = recommendation_lines[0].recommended_user_id
                else:
                    advance.forward_to_user_id = False

            if advance.state == 'paid':
                advance.advance_status_label = 'Paid'
            elif advance.state == 'approved':
                advance.advance_status_label = 'Approved'
            elif advance.state == 'accounts':
                advance.advance_status_label = 'Accounts'
            elif advance.state == 'payment_ready':
                advance.advance_status_label = 'Payment Ready'
            elif advance.state == 'rejected':
                advance.advance_status_label = 'Rejected'
            elif advance.forward_to_user_id:
                advance.advance_status_label = 'Forwarded'
            else:
                advance.advance_status_label = 'Draft'

    def action_approve(self):
        self.ensure_one()
        approved = False

        for line in self.approver:
            approve_user = line.user_id.id
            if line.option == 'approve':
                approved = True
                approvers = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', approve_user)])
                if not approvers:
                    raise ValidationError(_("Approver '%s' not found or has no approval rights.") % line.user_id.name)

                approve_target = self.advance_approve or self.advance_amount or self.subtotal
                for app_lim in approvers:
                    if app_lim.amount < approve_target:
                        raise ValidationError(
                            _("User '%s' has insufficient approval limit to approve the advance. Limit: %s, Required: %s")
                            % (app_lim.user_id.name, app_lim.amount, approve_target)
                        )

        if approved:
            self.state = 'approved'
            self._send_approval_notification()
        else:
            raise ValidationError(_('The flow has not been approved. State cannot be changed to approved.'))

        return True

    def action_reject(self):
        for record in self:
            if record.state in ['draft', 'forwarded']:
                record.state = 'rejected'
            else:
                raise ValidationError(_("You can only reject in draft or forwarded state."))

    def _send_forward_notification(self, forward_user):
        for record in self:
            forward_email = (forward_user.email or forward_user.login) if forward_user else False
            if not forward_email:
                continue
            adv_name = record.advance_number or record.advance_display_name or ''
            job_name = record.name_job_create.name if record.name_job_create else (record.name_job_center.name if record.name_job_center else '')
            subject = f"Forwarded Advance Request {adv_name or job_name}"
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
            menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""
            url = f"{base_url}/web?#id={record.id}&model=cost.advance&view_type=form{menu_id}"
            button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'
            purpose_text = "for accounts processing" if record.state == 'accounts' else "for approval"
            job_part = f" of {job_name}" if job_name else ""
            body = f"Dear {forward_user.name},<br/><br/>{self.env.user.name} has forwarded Advance Request ({adv_name}){job_part} to you {purpose_text}. Click the button below to view the details:<br/><br/>{button_html}"
            try:
                mail = self.env['mail.mail'].sudo().create({
                    'subject': subject,
                    'body_html': body,
                    'email_from': self.env.user.email or self.env.user.login,
                    'email_to': forward_email,
                    'auto_delete': True,
                })
                if mail:
                    mail.sudo().send()
                    record.message_post(body=f"Email sent successfully to {forward_user.name} for advance request forwarding.")
            except Exception as e:
                _logger.warning("Failed to send forward notification email: %s", str(e))

    def action_submit_approver(self):
        for record in self:
            if not record.can_approve_or_forward:
                raise ValidationError(_("Only the user to whom this request is currently assigned/forwarded can submit."))
            if not record.input_performance_type:
                raise ValidationError(_("Performance Type is required."))

            perf_type = record.input_performance_type
            forward_user = record.input_forward_to_user_id
            note = record.input_note

            if perf_type == 'recommendation':
                if not forward_user:
                    raise ValidationError(_("Forward To is required when Forwarded is selected."))

                approved_amt = record.advance_approve or record.advance_amount or record.subtotal
                self.env['cost.advance.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'recommendation',
                    'recommended_user_id': forward_user.id,
                    'note': note,
                    'approved_amount': approved_amt,
                })
                record.state = 'forwarded'
                record._send_forward_notification(forward_user)

            elif perf_type == 'approve':
                approver_limits = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', self.env.uid)])
                if not approver_limits:
                    raise ValidationError(_("User does not have access to approve amounts."))

                max_limit = max(approver_limits.mapped('amount')) if approver_limits else 0.0
                approve_target = record.advance_approve or record.advance_amount or record.subtotal
                if max_limit < approve_target:
                    raise ValidationError(_("User %s has insufficient approval limit (%s < %s).") % (
                        self.env.user.name, max_limit, approve_target
                    ))

                if not record.advance_approve:
                    record.advance_approve = record.advance_amount or record.subtotal

                self.env['cost.advance.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'approve',
                    'recommended_user_id': False,
                    'note': note,
                    'approved_amount': record.advance_approve,
                })
                record.state = 'approved'
                record._send_approval_notification()

            elif perf_type == 'reject':
                self.env['cost.advance.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'reject',
                    'recommended_user_id': False,
                    'note': note,
                    'approved_amount': 0.0,
                })
                record.state = 'rejected'

            record.write({
                'input_performance_type': False,
                'input_forward_to_user_id': False,
                'input_note': False,
            })

    def _send_approval_notification(self):
        for record in self:
            assign_to_email = (record.user_id.email or record.user_id.login) if record.user_id else False
            if not assign_to_email:
                continue

            name_val = record.advance_number or (record.name_job_create.name if record.name_job_create else '')
            subject = f"Advance for {name_val} Approved"
            user_name = record.user_id.name if record.user_id else 'User'
            body = f"Dear {user_name},<br/><br/>The advance '{name_val}' has been approved.<br/><br/>Best regards,<br/>{self.env.user.name}"

            mail_values = {
                'subject': subject,
                'body_html': body,
                'email_from': self.env.user.email or self.env.user.login,
                'email_to': assign_to_email,
                'auto_delete': True,
            }
            try:
                self.env['mail.mail'].sudo().create(mail_values).send()
                record.message_post(body=f"Approval notification email sent to {user_name}.")
            except Exception as e:
                _logger.warning("Failed to send approval notification email: %s", str(e))

    def _prepare_invoice_lines(self):
        self.ensure_one()
        target_amount = self.advance_approve or self.advance_amount or self.subtotal or 0.0
        invoice_lines = []

        if self.items:
            subtotal = self.subtotal or sum(self.items.mapped('total')) or 0.0
            is_vat_exc = self.is_vat_excluded or (self.vat_type == 'excluded')
            is_ait_exc = self.is_ait_excluded or (self.ait_type == 'excluded')
            vat_add = round(self.vat_amount, 2) if (is_vat_exc and self.vat_amount) else 0.0
            ait_add = round(self.ait_amount, 2) if (is_ait_exc and self.ait_amount) else 0.0
            gross_expected = round(subtotal + vat_add + ait_add, 2)
            ratio = (target_amount / gross_expected) if (gross_expected and target_amount) else 1.0
            has_tax_lines = bool(vat_add or ait_add)
            running_total = 0.0
            lines_count = len(self.items)

            # 1. Add item lines
            for idx, item in enumerate(self.items):
                desc = item.item_name or item.name or "Advance Payment Item"
                if item.unit:
                    desc = f"{desc} ({item.unit})"
                qty = item.quantity or 1.0

                if idx == lines_count - 1 and not has_tax_lines and abs(ratio - 1.0) > 0.0001:
                    line_total = round(target_amount - running_total, 2)
                elif hasattr(item, 'advance_approve_related') and item.advance_approve_related and abs(ratio - 1.0) > 0.0001:
                    line_total = round(item.advance_approve_related, 2)
                else:
                    line_total = round((item.total or (qty * item.unit_price)) * ratio, 2)

                running_total += line_total
                unit_price = round(line_total / qty, 2) if qty else line_total

                invoice_lines.append((0, 0, {
                    'name': desc,
                    'quantity': qty,
                    'price_unit': unit_price,
                }))

            # 2. Add tax lines if excluded (added to gross)
            if vat_add:
                vat_line_amt = round(target_amount - running_total, 2) if (not ait_add and abs(ratio - 1.0) > 0.0001) else round(vat_add * ratio, 2)
                running_total += vat_line_amt
                invoice_lines.append((0, 0, {
                    'name': f"VAT ({self.vat_rate}%)" if self.vat_rate else "VAT",
                    'quantity': 1.0,
                    'price_unit': vat_line_amt,
                }))
            if ait_add:
                ait_line_amt = round(target_amount - running_total, 2) if abs(ratio - 1.0) > 0.0001 else round(ait_add * ratio, 2)
                running_total += ait_line_amt
                invoice_lines.append((0, 0, {
                    'name': f"AIT ({self.ait_rate}%)" if self.ait_rate else "AIT",
                    'quantity': 1.0,
                    'price_unit': ait_line_amt,
                }))
        else:
            desc = f"Advance Payment - {self.name_job_create.name if self.name_job_create else (self.advance_number or 'Cost Advance')}"
            invoice_lines.append((0, 0, {
                'name': desc,
                'quantity': 1.0,
                'price_unit': round(target_amount, 2),
            }))

        return invoice_lines

    def open_bill_form(self):
        self.ensure_one()
        invoice_lines = self._prepare_invoice_lines()

        if not self.invoice_id:
            invoice_data = {
                'payment_reference': self.advance_number or (self.name_job_create.name if self.name_job_create else False),
                'ref': self.ref_no or self.advance_number or False,
                'partner_id': self.vendor_name.id if self.vendor_name else False,
                'invoice_date': self.date or fields.Date.today(),
                'cost_advance_id': self.id,
                'move_type': 'in_invoice',
                'invoice_line_ids': invoice_lines,
            }
            new_invoice = self.env['account.move'].create(invoice_data)
            self.env['account.move']._bb_tag_hall(new_invoice, self.name_job_center)
            self.invoice_id = new_invoice
        else:
            new_invoice = self.invoice_id
            vals_to_update = {}
            if not new_invoice.cost_advance_id:
                vals_to_update['cost_advance_id'] = self.id
            if new_invoice.state == 'draft' and not new_invoice.invoice_line_ids:
                vals_to_update['invoice_line_ids'] = invoice_lines
            if vals_to_update:
                new_invoice.write(vals_to_update)

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': new_invoice.id,
            'target': 'current',
        }

    def send_advance_email(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
        menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""

        for approver in self.approver:
            if not approver.recommended_user_id:
                continue
            recommending_email = approver.user_id.email or approver.user_id.login
            recommended_email = approver.recommended_user_id.email or approver.recommended_user_id.login
            center_name = self.name_job_center.name if self.name_job_center else ''
            subject = f"Forwarded Approve Request {center_name}"
            url = f"{base_url}/web?#id={self.id}&model=cost.advance&view_type=form{menu_id}"
            button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'
            body = f"Dear {approver.recommended_user_id.name},<br/><br/>{approver.user_id.name} has forwarded this to you for approval of Advance Request of {center_name}. Click the button below to view the details:<br/><br/>{button_html}"

            try:
                mail = self.env['mail.mail'].sudo().create({
                    'subject': subject,
                    'body_html': body,
                    'email_from': recommending_email,
                    'email_to': recommended_email,
                    'auto_delete': True,
                })
                if mail:
                    mail.sudo().send()
                    self.message_post(
                        body=f"Email sent successfully to {approver.recommended_user_id.name} for the advance request forwarding."
                    )
            except Exception as e:
                _logger.warning("Failed to send advance email: %s", str(e))


class WorkOrderItems(models.Model):
    _name = 'cost.advance.items'
    _description = 'Cost Advance Items'
    _rec_name = 'item_name'

    summary_id = fields.Many2one('cost.advance', string='Work Order Summary')
    name = fields.Char('Name')
    item_name = fields.Char(string='Item Name')
    quantity = fields.Float('Quantity')
    unit_price = fields.Float('Unit Price')
    percentage = fields.Float(string='Percentage (%)', default=0.0)
    total = fields.Float('Total', compute='_compute_total', store=True)
    unit = fields.Selection([
        ("bag", "BAG"),
        ("box", "BOX"),
        ("cft", "CFT"),
        ("dollar", "DOLLAR"),
        ("floor", "FLOOR"),
        ("foot", "FOOT"),
        ("gm", "GM"),
        ("inch", "INCH"),
        ("kg", "KG"),
        ("liter", "LITER"),
        ("mbps", "MBPS"),
        ("meter", "METER"),
        ("ml", "ML"),
        ("node", "NODE"),
        ("package", "PACKAGE"),
        ("pair", "PAIR"),
        ("per month", "PER MONTH"),
        ("person", "PERSON"),
        ("pices", "PICES"),
        ("pkt", "PKT"),
        ("ream", "REAM"),
        ("set", "SET"),
        ("sft", "SFT"),
        ("taka", "TAKA"),
        ("ton", "TON"),
        ("yards", "YARDS"),
        ("year", "YEAR"),
    ])
    advance_approve_related = fields.Float(
        string='Advance Approve Related',
        compute='_compute_advance_approve_related',
        store=True,
    )

    @api.depends('quantity', 'unit_price', 'percentage', 'summary_id.is_percentage')
    def _compute_total(self):
        for record in self:
            is_pct = record.summary_id.is_percentage if record.summary_id else self.env.context.get('default_is_percentage', False)
            if is_pct and record.percentage:
                record.total = round(record.quantity * (record.unit_price * (record.percentage / 100.0)), 2)
            else:
                record.total = round(record.quantity * record.unit_price, 2)

    @api.depends('summary_id.advance_approve', 'summary_id.advance_amount', 'summary_id.subtotal', 'summary_id.state', 'total')
    def _compute_advance_approve_related(self):
        for item in self:
            advance = item.summary_id
            if advance and advance.state in ['approved', 'accounts', 'payment_ready', 'paid']:
                expected_total = advance.advance_amount or advance.subtotal
                if expected_total and advance.advance_approve:
                    if abs(expected_total - advance.advance_approve) < 0.01:
                        item.advance_approve_related = item.total
                    else:
                        item.advance_approve_related = round((item.total / expected_total) * advance.advance_approve, 2)
                else:
                    item.advance_approve_related = item.total
            else:
                item.advance_approve_related = 0.0


class CostAdvanceApprover(models.Model):
    _name = 'cost.advance.approver'
    _description = 'Cost Summary Approver'

    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Request By',
        store=True,
        required=True,
        default=lambda self: self.env.user.id
    )
    option = fields.Selection([
        ('recommendation', 'Forward'),
        ('approve', 'Approve'),
        ('reject', 'Reject')
    ], string='Flow')
    recommended_user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Forwarded To',
        store=True
    )
    approver_id = fields.Many2one('cost.advance', string='Job Summary')
    note = fields.Char("Note")
    time_of_approval = fields.Datetime(
        string='Time of Approval/Forward',
        default=fields.Datetime.now
    )
    status_display = fields.Char(string='Status', compute='_compute_status_display', store=True, readonly=True)
    approved_amount = fields.Float(string='Approved Amount', copy=False)

    @api.depends('option')
    def _compute_status_display(self):
        for record in self:
            if record.option == 'reject':
                record.status_display = 'Rejected'
            elif record.option == 'recommendation':
                record.status_display = 'Forwarded'
            elif record.option == 'approve':
                record.status_display = 'Approved'
            else:
                record.status_display = False

    def unlink(self):
        raise ValidationError(_("Approver records cannot be deleted."))
