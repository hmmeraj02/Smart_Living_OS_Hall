# -*- coding: utf-8 -*-

import logging
from datetime import date
from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import UserError, ValidationError
from odoo.tools import html_escape

_logger = logging.getLogger(__name__)


class AmountLimit(models.Model):
    _name = 'amount.approval'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Amount Approval'
    _rec_name = 'user_id'

    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Name',
        required=True
    )
    amount = fields.Float('Amount Limit')


class JobCenter(models.Model):
    _name = 'job.center'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Budget Name'

    name = fields.Char('Name', required=True)
    location = fields.Char('Location')
    accounts_user_id = fields.Many2one(
        'res.users',
        string='Accounts Responsible',
        domain=[('share', '=', False)],
        tracking=True,
    )
    advance_records = fields.One2many('cost.advance', 'name_job_center', string='Cost Advances')
    job_create_ids = fields.One2many('job.summary', 'cost_center_id', string='Cost Summary')
    job_center_ids = fields.One2many('bill.adjustment', 'job_center_id', string='Cost Summary')
    approved_budget_total = fields.Float(
        string='Approved Budget',
        compute='_compute_center_totals',
        store=True,
    )
    approved_bill_total = fields.Float(
        string='Approved Bill',
        compute='_compute_center_totals',
        store=True,
    )
    related_overview_html = fields.Html(
        string='Related Overview',
        compute='_compute_related_overview_html',
        sanitize=False,
    )
    budget_count = fields.Integer(string='Budgets', compute='_compute_center_counts')
    advance_count = fields.Integer(string='Advances', compute='_compute_center_counts')
    bill_count = fields.Integer(string='Bills', compute='_compute_center_counts')

    @api.depends('job_create_ids.app_total', 'job_create_ids.apptotal', 'job_create_ids.state', 'job_center_ids.payable_amount', 'job_center_ids.approved_amount', 'job_center_ids.state')
    def _compute_center_totals(self):
        for record in self:
            approved_budgets = record.job_create_ids.filtered(lambda budget: budget.state == 'approved')
            record.approved_budget_total = sum((budget.app_total or 0.0) + (budget.apptotal or 0.0) for budget in approved_budgets)
            approved_bills = record.job_center_ids.filtered(lambda bill: bill.state in ('approved', 'accounts', 'payment_ready', 'paid'))
            record.approved_bill_total = sum((bill.approved_amount or bill.payable_amount or 0.0) for bill in approved_bills)

    @api.depends('job_create_ids', 'advance_records', 'job_center_ids')
    def _compute_center_counts(self):
        for record in self:
            record.budget_count = len(record.job_create_ids)
            record.advance_count = len(record.advance_records)
            record.bill_count = len(record.job_center_ids)

    def _get_approved_user_name(self, approver_lines):
        approved_lines = approver_lines.filtered(lambda line: line.option == 'approve')
        if not approved_lines:
            return ''
        approved_lines = approved_lines.sorted(
            key=lambda line: (line.time_of_approval or fields.Datetime.now(), line.id),
            reverse=True,
        )
        return approved_lines[0].user_id.name or ''

    @api.depends(
        'job_create_ids.state', 'job_create_ids.name', 'job_create_ids.app_total', 'job_create_ids.user_id',
        'job_create_ids.approver_ids.option', 'job_create_ids.approver_ids.user_id',
        'job_create_ids.approver_ids.time_of_approval',
        'advance_records.state', 'advance_records.name_job_create', 'advance_records.advance_approve',
        'advance_records.user_id', 'advance_records.approver.option', 'advance_records.approver.user_id',
        'advance_records.approver.time_of_approval',
        'job_center_ids.state', 'job_center_ids.name', 'job_center_ids.payable_amount',
        'job_center_ids.approved_amount',
        'job_center_ids.job_id', 'job_center_ids.approver.option', 'job_center_ids.approver.user_id',
        'job_center_ids.approver.time_of_approval'
    )
    def _compute_related_overview_html(self):
        for record in self:
            rows = []

            approved_budgets = record.job_create_ids.filtered(lambda budget: budget.state == 'approved')
            for budget in approved_budgets:
                rows.append({
                    'label': 'Budget: %s' % (budget.job_create_id.name or budget.name or ''),
                    'assign_to': budget.user_id.name or '',
                    'approved_by': record._get_approved_user_name(budget.approver_ids),
                    'amount': budget.app_total or 0.0,
                })

            approved_advances = record.advance_records.filtered(lambda advance: advance.state in ('approved', 'accounts', 'payment_ready', 'paid'))
            for advance in approved_advances:
                rows.append({
                    'label': 'Advance: %s' % (advance.name_job_create.name if advance.name_job_create else ''),
                    'assign_to': advance.user_id.name or '',
                    'approved_by': record._get_approved_user_name(advance.approver),
                    'amount': advance.advance_approve or 0.0,
                })

            approved_bills = record.job_center_ids.filtered(lambda bill: bill.state in ('approved', 'accounts', 'payment_ready', 'paid'))
            for bill in approved_bills:
                rows.append({
                    'label': 'Bill: %s' % (bill.name or (bill.job_id.name if bill.job_id else '')),
                    'assign_to': (bill.job_id.user_id.name if bill.job_id and bill.job_id.user_id else bill.create_uid.name or ''),
                    'approved_by': record._get_approved_user_name(bill.approver),
                    'amount': bill.approved_amount or bill.payable_amount or 0.0,
                })

            if not rows:
                record.related_overview_html = """
                    <div style="padding: 12px 0; color: #666;">
                        No approved budgets, advances, or bills found for this cost center.
                    </div>
                """
                continue

            html_rows = []
            for row in rows:
                html_rows.append("""
                    <tr>
                        <td style="padding: 10px; border: 1px solid #d9d9d9;">%s</td>
                        <td style="padding: 10px; border: 1px solid #d9d9d9;">%s</td>
                        <td style="padding: 10px; border: 1px solid #d9d9d9;">%s</td>
                        <td style="padding: 10px; border: 1px solid #d9d9d9; text-align: right;">%.2f</td>
                    </tr>
                """ % (
                    html_escape(row['label']),
                    html_escape(row['assign_to']),
                    html_escape(row['approved_by']),
                    row['amount'],
                ))

            record.related_overview_html = """
                <table style="width: 100%%; border-collapse: collapse; margin-top: 8px;">
                    <thead>
                        <tr>
                            <th style="padding: 10px; border: 1px solid #b7c7db; background: #f6f9fc; text-align: left;">Bill/Budget/Advance Name</th>
                            <th style="padding: 10px; border: 1px solid #b7c7db; background: #f6f9fc; text-align: left;">Assign To</th>
                            <th style="padding: 10px; border: 1px solid #b7c7db; background: #f6f9fc; text-align: left;">Approved By</th>
                            <th style="padding: 10px; border: 1px solid #b7c7db; background: #f6f9fc; text-align: right;">Approved Amount</th>
                        </tr>
                    </thead>
                    <tbody>%s</tbody>
                </table>
            """ % ''.join(html_rows)

    def action_open_budgets(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Budgets'),
            'res_model': 'job.summary',
            'view_mode': 'list,form',
            'domain': [('cost_center_id', '=', self.id)],
            'context': {'default_cost_center_id': self.id},
            'target': 'current',
        }

    def action_open_advances(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Advances'),
            'res_model': 'cost.advance',
            'view_mode': 'list,form',
            'domain': [('name_job_center', '=', self.id)],
            'context': {'default_name_job_center': self.id},
            'target': 'current',
        }

    def action_open_bills(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bills'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'domain': [('job_center_id', '=', self.id)],
            'context': {'default_job_center_id': self.id},
            'target': 'current',
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                raise ValidationError(_("Cost Center Name is required before saving."))
        return super().create(vals_list)



class JobCategory(models.Model):
    _name = 'job.category'
    _description = 'Job / Budget Category'
    _order = 'name'

    name = fields.Char(string='Category Name', required=True, translate=True)
    code = fields.Char(string='Code')
    description = fields.Text(string='Description')
    active = fields.Boolean(string='Active', default=True)

    _sql_constraints = [
        ('name_uniq', 'unique (name)', 'The category name must be unique!'),
    ]


class JobCreate(models.Model):
    _name = 'job.create'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Budget Description'

    job_center_id = fields.Many2one('job.center', string='Cost Center', required=True)
    category_id = fields.Many2one('job.category', string='Category', tracking=True)
    name = fields.Char('Job Name', required=True)
    description = fields.Char('Job Description')
    reference_no = fields.Char('Reference No', copy=False, default='New')
    start_date = fields.Date('Start Date')
    end_date = fields.Date('End Date')
    employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Assign To',
        required=True,
        default=lambda self: self._default_employee_id(),
        domain="[('user_id', '!=', False)]",
    )
    supervisor_employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Supervisor',
        default=lambda self: self._default_supervisor_employee_id(),
        domain="[('user_id', '!=', False)]",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Assign To',
        required=True,
        default=lambda self: self.env.uid
    )
    super_visor = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Supervisor',
        default=lambda self: self._default_supervisor_user_id()
    )
    budget_summary_count = fields.Integer(string="Budget Summary Count", compute="_compute_budget_summary")
    work_order_count = fields.Integer(string="Work Order Count", compute="_compute_work_order")
    advance_request_count = fields.Integer(string="Advance Request Count", compute="_compute_advance_request")
    advance_approve_count = fields.Integer(string="Advance Approve Count", compute="_compute_advance_approve")
    adjustment_count = fields.Integer(string="Bill Adjustment Count", compute="_compute_adjustment_count")
    user_draft_count = fields.Integer(string="Current User Draft Count", compute="_compute_user_draft_count")
    user_approval_count = fields.Integer(string="Current User Approval Count", compute="_compute_user_approval_count")

    def _get_employee_from_user(self, user):
        return self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)

    def _default_employee_id(self):
        return self._get_employee_from_user(self.env.user)

    def _default_supervisor_employee_id(self):
        employee = self._default_employee_id()
        return employee.parent_id if employee else False

    def _default_supervisor_user_id(self):
        employee = self._default_employee_id()
        return employee.parent_id.user_id.id if employee and employee.parent_id and employee.parent_id.user_id else False

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.employee_id:
            new_sup_emp = self.employee_id.parent_id
            new_user = self.employee_id.user_id
            new_sup_user = self.employee_id.parent_id.user_id if self.employee_id.parent_id else False
            if self.supervisor_employee_id != new_sup_emp:
                self.supervisor_employee_id = new_sup_emp
            if self.user_id != new_user:
                self.user_id = new_user
            if self.super_visor != new_sup_user:
                self.super_visor = new_sup_user
        else:
            self.supervisor_employee_id = False
            self.user_id = False
            self.super_visor = False

    @api.onchange('supervisor_employee_id')
    def _onchange_supervisor_employee_id(self):
        self.super_visor = self.supervisor_employee_id.user_id if self.supervisor_employee_id else False

    @api.model
    def _prepare_employee_user_values(self, vals):
        employee = self.env['hr.employee'].browse(vals.get('employee_id')) if vals.get('employee_id') else False
        supervisor = self.env['hr.employee'].browse(vals.get('supervisor_employee_id')) if vals.get('supervisor_employee_id') else False

        if employee:
            vals['user_id'] = employee.user_id.id or False
            if 'supervisor_employee_id' not in vals:
                supervisor = employee.parent_id
                vals['supervisor_employee_id'] = supervisor.id or False

        if supervisor:
            vals['super_visor'] = supervisor.user_id.id or False
        elif vals.get('supervisor_employee_id') is False:
            vals['super_visor'] = False

        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                raise ValidationError(_("Job Name is required before saving Job."))
            self._prepare_employee_user_values(vals)
            if not vals.get('reference_no') or vals.get('reference_no') in ['/', 'New']:
                vals['reference_no'] = self.env['bill.budget.ref.mixin']._get_ref_code(
                    'dsl.job.create.ref', 'JOB', date_val=vals.get('start_date') or fields.Date.today()
                )
        return super().create(vals_list)

    def write(self, vals):
        vals = self._prepare_employee_user_values(vals.copy())
        return super().write(vals)

    def _compute_budget_summary(self):
        for rec in self:
            rec.budget_summary_count = self.env['job.summary'].search_count([('job_create_id', '=', rec.id)])

    def action_open_budget_summary(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Budget Summary'),
            "res_model": 'job.summary',
            "domain": [('job_create_id', '=', self.id)],
            "view_mode": "list,form",
            "target": "current",
        }

    def _compute_work_order(self):
        for rec in self:
            rec.work_order_count = self.env['work.order'].search_count([('job_create_id', '=', rec.id)])

    def action_open_work_order(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Work Order'),
            "res_model": 'work.order',
            "domain": [('job_create_id', '=', self.id)],
            "view_mode": "list,form",
            "target": "current",
        }

    def _compute_advance_request(self):
        for rec in self:
            rec.advance_request_count = self.env['cost.advance'].search_count([('name_job_create', '=', rec.id)])

    def action_open_advance_req_approve(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Advance Req & App'),
            "res_model": 'cost.advance',
            "domain": [('name_job_create', '=', self.id)],
            "view_mode": "list,form",
            "target": "current",
        }

    def _compute_advance_approve(self):
        for rec in self:
            rec.advance_approve_count = self.env['cost.advance'].search_count([
                ('name_job_create', '=', rec.id),
                ('state', 'in', ['approved', 'accounts', 'payment_ready', 'paid'])
            ])

    def action_open_advance_approve(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Advance Approve'),
            "res_model": 'cost.advance',
            "domain": [('name_job_create', '=', self.id), ('state', 'in', ['approved', 'accounts', 'payment_ready', 'paid'])],
            "view_mode": "list,form",
            "target": "current",
        }

    def _compute_adjustment_count(self):
        for rec in self:
            rec.adjustment_count = self.env['bill.adjustment'].search_count([('job_id', '=', rec.id)])

    def action_open_bill_adjustment(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Bill Adjustment'),
            "res_model": 'bill.adjustment',
            "domain": [('job_id', '=', self.id)],
            "view_mode": "list,form",
            "target": "current",
        }

    def send_assignment_email(self):
        self.ensure_one()
        user_email = self.employee_id.work_email or self.user_id.login
        supervisor_email = self.supervisor_employee_id.work_email or self.super_visor.login

        if not user_email:
            raise UserError(_("Assigned employee does not have an email address."))
        if not supervisor_email:
            raise UserError(_("Supervisor does not have an email address."))

        center_name = self.job_center_id.name if self.job_center_id else ''
        subject = f"Bill And Budget Approver: {center_name}"
        assignee_name = self.employee_id.name or self.user_id.name
        sup_name = self.supervisor_employee_id.name or self.super_visor.name
        body = f"Dear {assignee_name},<br/><br/>You have been assigned for the job '{self.name}' at '{center_name}' and for this task your Supervisor is Mr/Mrs {sup_name}."

        try:
            mail = self.env['mail.mail'].sudo().create({
                'subject': subject,
                'body_html': body,
                'email_from': supervisor_email,
                'email_to': user_email,
                'auto_delete': True,
            })
            if mail:
                mail.sudo().send()
                self.message_post(body=_("Email sent successfully to the user and supervisor."))
            else:
                self.message_post(body=_("Failed to send email. Please check the email addresses and try again."))
        except Exception as e:
            _logger.warning("Failed to send assignment email: %s", str(e))

    def action_create_bill(self):
        return {
            "type": 'ir.actions.act_window',
            "name": _('Bill Adjustment'),
            "res_model": 'bill.adjustment',
            "view_mode": "form",
            "target": "current",
            "context": {
                'default_job_center_id': self.job_center_id.id,
                'default_job_id': self.id,
            },
        }

    @api.depends('name')
    def _compute_user_draft_count(self):
        current_user_id = self.env.uid
        for rec in self:
            draft_count = 0
            adjustments = self.env['bill.adjustment'].search([('job_id', '=', rec.id)])
            for adjustment in adjustments:
                if not adjustment.approver:
                    continue
                user_found = any(app.user_id.id == current_user_id for app in adjustment.approver)
                if not user_found:
                    if any(app.recommended_user_id.id == current_user_id for app in adjustment.approver):
                        draft_count += 1
            rec.user_draft_count = draft_count

    def action_view_pending_tasks(self):
        self.ensure_one()
        current_user_id = self.env.uid
        matching_adjustment_ids = []
        adjustments = self.env['bill.adjustment'].search([('job_id', '=', self.id)])

        for adjustment in adjustments:
            if not adjustment.approver:
                continue
            user_found = any(app.user_id.id == current_user_id for app in adjustment.approver)
            if not user_found:
                if any(app.recommended_user_id.id == current_user_id for app in adjustment.approver):
                    matching_adjustment_ids.append(adjustment.id)

        return {
            'type': 'ir.actions.act_window',
            'name': _('Pending Tasks'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', matching_adjustment_ids)],
            'context': {'default_job_id': self.id},
            'target': 'current',
        }

    def action_my_pending_task(self):
        current_user_id = self.env.uid
        return {
            'type': 'ir.actions.act_window',
            'name': _('My Pending Tasks'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'domain': [
                ('job_id', 'in', self.ids),
                ('approver.recommended_user_id', '=', current_user_id),
                ('approver.status_display', '=', 'Forwarded'),
            ],
            'target': 'current',
        }

    @api.depends('name')
    def _compute_user_approval_count(self):
        current_user_id = self.env.uid
        for rec in self:
            rec.user_approval_count = self.env['bill.adjustment'].search_count([
                ('job_id', '=', rec.id),
                ('approver.recommended_user_id', '=', current_user_id),
            ])

    def action_my_approval_tasks(self):
        current_user_id = self.env.uid
        return {
            'type': 'ir.actions.act_window',
            'name': _('My Approval Tasks'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'domain': [
                ('job_id', 'in', self.ids),
                ('approver.recommended_user_id', '=', current_user_id),
            ],
            'target': 'current',
        }

    def action_open_form_view(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bill Adjustment'),
            'res_model': 'job.create',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }


class BillBudgetDashboard(models.Model):
    _name = 'bill.budget.dashboard'
    _description = 'Bill and Budget Dashboard'

    name = fields.Char(string='Name', default='Bill and Budget Dashboard')
    total_amount_limits = fields.Integer(string='Total Amount Limits', compute='_compute_total_amount_limits')
    total_cost_centers = fields.Integer(string='Total Cost Centers', compute='_compute_total_cost_centers')
    total_jobs = fields.Integer(string='Total Jobs', compute='_compute_total_jobs')
    total_budget_summaries = fields.Integer(string='Budget Summaries', compute='_compute_total_budget_summaries')
    work_orders_today = fields.Integer(string="Today's Work Orders", compute='_compute_work_orders_today')
    pending_advance_requests = fields.Integer(string='Advance Requests', compute='_compute_pending_advance_requests')
    total_advance_summaries = fields.Integer(string='Approved Advances', compute='_compute_total_advance_summaries')
    total_bills = fields.Integer(string='Total Bills', compute='_compute_total_bills')
    total_adjustments = fields.Integer(string='Total Adjustments', compute='_compute_total_adjustments')
    total_bill_adjustments = fields.Integer(string='Total Bills & Adjustments', compute='_compute_total_bill_adjustments')

    @api.depends()
    def _compute_total_amount_limits(self):
        for record in self:
            record.total_amount_limits = self.env['amount.approval'].search_count([])

    @api.depends()
    def _compute_total_cost_centers(self):
        for record in self:
            record.total_cost_centers = self.env['job.center'].search_count([])

    @api.depends()
    def _compute_total_jobs(self):
        for record in self:
            record.total_jobs = self.env['job.create'].search_count([])

    @api.depends()
    def _compute_total_budget_summaries(self):
        for record in self:
            record.total_budget_summaries = self.env['job.summary'].search_count([])

    @api.depends()
    def _compute_work_orders_today(self):
        for record in self:
            record.work_orders_today = self.env['work.order'].search_count([])

    @api.depends()
    def _compute_pending_advance_requests(self):
        for record in self:
            record.pending_advance_requests = self.env['cost.advance'].search_count([])

    @api.depends()
    def _compute_total_advance_summaries(self):
        for record in self:
            record.total_advance_summaries = self.env['cost.advance'].search_count([('state', 'in', ('approved', 'accounts', 'payment_ready', 'paid'))])

    @api.depends()
    def _compute_total_bills(self):
        for record in self:
            record.total_bills = self.env['bill.adjustment'].search_count([('bill_type', '=', 'bill')])

    @api.depends()
    def _compute_total_adjustments(self):
        for record in self:
            record.total_adjustments = self.env['bill.adjustment'].search_count([('bill_type', '=', 'adjustment')])

    @api.depends()
    def _compute_total_bill_adjustments(self):
        for record in self:
            record.total_bill_adjustments = self.env['bill.adjustment'].search_count([])

    def action_open_amount_limit(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Amount Limit'),
            'res_model': 'amount.approval',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_cost_center(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cost Center'),
            'res_model': 'job.center',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_job_create(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Job Create'),
            'res_model': 'job.create',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_budget_summary(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Budget Summary'),
            'res_model': 'job.summary',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_work_order(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Work Orders'),
            'res_model': 'work.order',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_advance_request(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Advance Request'),
            'res_model': 'cost.advance',
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_open_advance_summary(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Approved Advances'),
            'res_model': 'cost.advance',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [('state', 'in', ['approved', 'accounts', 'payment_ready', 'paid'])],
        }

    def action_open_bills(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bills'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [('bill_type', '=', 'bill')],
            'context': {'default_bill_type': 'bill'},
        }

    def action_open_adjustments(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Adjustments'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [('bill_type', '=', 'adjustment')],
            'context': {'default_bill_type': 'adjustment'},
        }

    def action_open_bill_adjustments(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bills & Adjustments'),
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'target': 'current',
        }


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    @api.model
    def _ensure_bill_budget_reports_access(self):
        """Ensure all dsl_bill_and_budget reports are bound to list,form and have no group restrictions."""
        report_bindings = [
            ('dsl_bill_and_budget.bill_payment_report_main', 'bill.adjustment'),
            ('dsl_bill_and_budget.report_cost_advance_card', 'cost.advance'),
            ('dsl_bill_and_budget.action_report_job_summary', 'job.summary'),
            ('dsl_bill_and_budget.report_job_center_card', 'job.center'),
            ('dsl_bill_and_budget.action_report_job_center_summary_card', 'job.center'),
            ('dsl_bill_and_budget.action_report_job_center_bill_adjustment_card', 'job.center'),
            ('dsl_bill_and_budget.action_invoice_report_voucher', 'account.move'),
            ('dsl_bill_and_budget.action_invoice_payable_report_voucher', 'account.move'),
            ('dsl_bill_and_budget.action_received_voucher_report_voucher', 'account.move'),
            ('dsl_bill_and_budget.action_bank_report_voucher', 'account.move'),
        ]
        IrModel = self.env['ir.model'].sudo()
        for xml_id, model_name in report_bindings:
            report = self.env.ref(xml_id, raise_if_not_found=False)
            model_rec = IrModel._get(model_name)
            if report and model_rec:
                report.sudo().write({
                    'groups_id': [(5, 0, 0)],
                    'binding_model_id': model_rec.id,
                    'binding_type': 'report',
                    'binding_view_types': 'list,form',
                })

