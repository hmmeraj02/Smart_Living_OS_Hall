# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)


class JobSummary(models.Model):
    _name = 'job.summary'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Budget Summary'

    cost_center_id = fields.Many2one('job.center', string='Cost Center')
    category_id = fields.Many2one('job.category', string='Category', required=True, tracking=True)
    budget_name = fields.Char(string='Budget Name', required=True, tracking=True)
    job_create_id = fields.Many2one(
        'job.create',
        string='Job Name',
        domain="[('job_center_id', '=', cost_center_id)]"
    )
    name = fields.Char('Budget Name', compute='_compute_name', store=True, readonly=False)

    @api.depends('budget_name', 'job_create_id.name')
    def _compute_name(self):
        for record in self:
            record.name = record.budget_name or (record.job_create_id.name if record.job_create_id else '')

    @api.onchange('budget_name')
    def _onchange_budget_name(self):
        if self.budget_name:
            self.name = self.budget_name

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
    super_visor = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Supervisor',
        readonly=True,
        store=True,
        default=_default_supervisor
    )
    date = fields.Date('Start Date')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('forwarded', 'Forwarded'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='State', default='draft', readonly=True, copy=False, tracking=True)

    items = fields.One2many('job.summary.items', 'summary_id', string='Items')
    approver_ids = fields.One2many('job.summary.approver', 'approver_id', string='Approver')
    subtotal = fields.Float('Subtotal', compute='_compute_subtotal', store=True)
    sub_total = fields.Float('Subtotal', compute='_compute_sub_total', store=True)
    app_total = fields.Float('Approved Amount', compute='_compute_approve_total', store=True, readonly=False)
    apptotal = fields.Float('Approved Amount', compute='_compute_re_approve_total', store=True, readonly=False)
    forward_to_user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Forward To',
        compute='_compute_tree_overview',
        store=True,
    )
    summary_status = fields.Char(
        string='Status',
        compute='_compute_tree_overview',
        store=True,
    )
    amount_approver = fields.Many2one('amount.approval')
    attachment = fields.Binary('Attachment', attachment=True)
    attachment_filename = fields.Char('Attachment Filename')
    ref_no = fields.Char('Reference No:', copy=False, default='New')
    note = fields.Text('Note')
    additional_item_ids = fields.One2many(
        'job.summary.additional.item', 'job_summary_id', string='Additional Items'
    )
    additional_approver_ids = fields.One2many(
        'job.summary.additional.approver', 'job_summary_id', string='Additional Approvers'
    )
    show_additional_pages = fields.Boolean(string="Show Additional Pages", default=False)

    input_performance_type = fields.Selection([
        ('recommendation', 'Forwarded'),
        ('approve', 'Approved'),
        ('reject', 'Rejected')
    ], string='Performance Type')
    input_forward_to_user_id = fields.Many2one('res.users', string='Forward To', domain=[('share', '=', False)])
    input_note = fields.Text(string='Note')

    input_re_performance_type = fields.Selection([
        ('recommendation', 'Forwarded'),
        ('approve', 'Approved'),
        ('reject', 'Rejected')
    ], string='Performance Type')
    input_re_forward_to_user_id = fields.Many2one('res.users', string='Forward To', domain=[('share', '=', False)])
    input_re_note = fields.Text(string='Note')
    can_approve_or_forward = fields.Boolean(compute='_compute_can_approve_or_forward')
    can_re_approve_or_forward = fields.Boolean(compute='_compute_can_approve_or_forward')

    @api.depends(
        'state',
        'user_id',
        'create_uid',
        'forward_to_user_id',
        'approver_ids.option',
        'approver_ids.recommended_user_id',
        'additional_approver_ids.option',
        'additional_approver_ids.recommended_user_id',
        'additional_approver_ids.time_of_approval',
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

            # Re-Budget approval permission
            re_final = record.additional_approver_ids.filtered(lambda l: l.option in ('approve', 'reject'))
            if re_final:
                record.can_re_approve_or_forward = False
            else:
                re_rec_lines = record.additional_approver_ids.filtered(
                    lambda l: l.option == 'recommendation' and l.recommended_user_id
                )
                if re_rec_lines:
                    re_rec_lines = re_rec_lines.sorted(
                        key=lambda l: (l.time_of_approval or fields.Datetime.now(), l.id),
                        reverse=True,
                    )
                    record.can_re_approve_or_forward = (re_rec_lines[0].recommended_user_id.id == uid)
                else:
                    record.can_re_approve_or_forward = (
                        not record.id
                        or not record.user_id
                        or record.user_id.id == uid
                        or (record.create_uid and record.create_uid.id == uid)
                    )

    @api.onchange('user_id')
    def _onchange_user_id(self):
        new_supervisor = False
        if self.user_id:
            employee = self.env['hr.employee'].search([('user_id', '=', self.user_id.id)], limit=1)
            if employee and employee.parent_id and employee.parent_id.user_id:
                new_supervisor = employee.parent_id.user_id
        if self.super_visor != new_supervisor:
            self.super_visor = new_supervisor

    @api.onchange('cost_center_id')
    def _onchange_cost_center_id(self):
        if self.cost_center_id and self.job_create_id and self.job_create_id.job_center_id != self.cost_center_id:
            self.job_create_id = False

    @api.onchange('job_create_id')
    def _onchange_job_create_id(self):
        if self.job_create_id:
            if self.job_create_id.job_center_id and not self.cost_center_id:
                self.cost_center_id = self.job_create_id.job_center_id
            if self.job_create_id.category_id and not self.category_id:
                self.category_id = self.job_create_id.category_id
            self.user_id = self.job_create_id.user_id
            self.super_visor = self.job_create_id.super_visor

    def toggle_additional_pages(self):
        self.show_additional_pages = not self.show_additional_pages

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('budget_name') and not vals.get('job_create_id') and not vals.get('items'):
                raise ValidationError(_("Cannot save an empty Budget Summary. Please enter a Budget Name."))
            if not vals.get('ref_no') or vals.get('ref_no') in ['/', 'New']:
                vals['ref_no'] = self.env['bill.budget.ref.mixin']._get_ref_code(
                    'dsl.job.summary.ref', 'BUD', date_val=vals.get('date') or fields.Date.today()
                )
        return super().create(vals_list)

    @api.depends('items.total')
    def _compute_subtotal(self):
        for record in self:
            record.subtotal = sum(record.items.mapped('total'))

    @api.depends('additional_item_ids.total')
    def _compute_sub_total(self):
        for record in self:
            record.sub_total = sum(record.additional_item_ids.mapped('total'))

    @api.depends('subtotal', 'items.total')
    def _compute_approve_total(self):
        for record in self:
            if record.state in ['draft', 'forwarded'] or not record.app_total:
                record.app_total = record.subtotal

    @api.onchange('items', 'subtotal')
    def _onchange_items_sync_app_total(self):
        if self.state in ['draft', 'forwarded']:
            self.app_total = self.subtotal

    @api.depends('sub_total', 'additional_item_ids.total')
    def _compute_re_approve_total(self):
        for record in self:
            if record.can_re_approve_or_forward or not record.apptotal:
                record.apptotal = record.sub_total

    @api.onchange('additional_item_ids', 'sub_total')
    def _onchange_additional_items_sync_apptotal(self):
        self.apptotal = self.sub_total



    @api.depends(
        'state',
        'approver_ids.option',
        'approver_ids.recommended_user_id',
        'approver_ids.time_of_approval'
    )
    def _compute_tree_overview(self):
        for record in self:
            recommendation_lines = record.approver_ids.filtered(
                lambda line: line.option == 'recommendation' and line.recommended_user_id
            )
            if recommendation_lines:
                recommendation_lines = recommendation_lines.sorted(
                    key=lambda line: (line.time_of_approval or fields.Datetime.now(), line.id),
                    reverse=True,
                )
                record.forward_to_user_id = recommendation_lines[0].recommended_user_id
            else:
                record.forward_to_user_id = False

            if record.state == 'approved':
                record.summary_status = 'Approved'
            elif record.state == 'rejected':
                record.summary_status = 'Rejected'
            elif record.forward_to_user_id:
                record.summary_status = 'Forwarded'
            else:
                record.summary_status = 'Draft'

    def create_and_approve(self):
        self.ensure_one()
        is_approved = False
        approve_user = None

        for line in self.approver_ids:
            approve_user = line.user_id.id
            if line.option == 'approve':
                is_approved = True

        if approve_user is None:
            raise ValidationError(_("No approver user ID defined. Please select an approver."))

        approver_ids = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', approve_user)])
        if not approver_ids:
            raise ValidationError(_("User does not have access to approve amounts."))

        for approver in approver_ids:
            if approver.amount < self.app_total:
                raise ValidationError(_("User %s has insufficient approval limit.") % approver.user_id.name)

        if not is_approved:
            raise ValidationError(_("The flow has not been approved. State cannot be changed to approved."))

        self.state = 'approved'
        self._send_approval_notification()
        return True

    def _send_approval_notification(self):
        for record in self:
            assign_to_email = (record.user_id.email or record.user_id.login) if record.user_id else False
            if not assign_to_email:
                continue

            subject = f"Job Summary {record.name or ''} Approved"
            user_name = record.user_id.name if record.user_id else 'User'
            body = f"Dear {user_name},<br/><br/>The Job Summary {record.name or ''} has been approved.<br/><br/>Best regards,<br/>{self.env.user.name}"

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

    def action_forward(self):
        for record in self:
            if record.state in ['draft', 'forwarded']:
                record.state = 'forwarded'

    def action_reject(self):
        for record in self:
            if record.state in ['draft', 'forwarded']:
                record.state = 'rejected'
            else:
                raise ValidationError(_("You can only reject in draft or forwarded state."))

    def send_recommendation_email(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
        menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""
        url = f"{base_url}/web?#id={self.id}&model=job.summary&view_type=form{menu_id}"
        button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'

        for approver in self.approver_ids:
            if not approver.recommended_user_id:
                continue
            recommending_user_email = approver.user_id.email or approver.user_id.login
            recommended_user_email = approver.recommended_user_id.email or approver.recommended_user_id.login

            subject = f"Forwarded Job Summary {self.name}"
            body = f"Dear {approver.recommended_user_id.name},<br/><br/>{approver.user_id.name} has forwarded this to you for approval of Job Summary {self.name}. Click the button below to view the details:<br/><br/>{button_html}"

            try:
                mail = self.env['mail.mail'].sudo().create({
                    'subject': subject,
                    'body_html': body,
                    'email_from': recommending_user_email,
                    'email_to': recommended_user_email,
                    'auto_delete': True,
                })
                if mail:
                    mail.sudo().send()
                    self.message_post(body=f"Email sent successfully to {approver.recommended_user_id.name} for forwarding.")
            except Exception as e:
                _logger.warning("Failed to send recommendation email: %s", str(e))

    def action_re_budget(self):
        self.ensure_one()
        self.items.create({'summary_id': self.id})

    def _send_forward_notification(self, forward_user):
        if not forward_user:
            return
        recommending_user = self.env.user
        subject = f"Forwarded Job Summary {self.name or ''}"
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
        menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""
        url = f"{base_url}/web?#id={self.id}&model=job.summary&view_type=form{menu_id}"
        button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'
        body = f"Dear {forward_user.name},<br/><br/>{recommending_user.name} has forwarded Job Summary {self.name or ''} to you for approval. Click the button below to view the details:<br/><br/>{button_html}"

        recommending_email = recommending_user.email or recommending_user.login
        forward_email = forward_user.email or forward_user.login

        if forward_email:
            try:
                mail = self.env['mail.mail'].sudo().create({
                    'subject': subject,
                    'body_html': body,
                    'email_from': recommending_email,
                    'email_to': forward_email,
                    'auto_delete': True,
                })
                if mail:
                    mail.sudo().send()
                    self.message_post(body=f"Email sent successfully to {forward_user.name} for forwarding.")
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

                self.env['job.summary.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'recommendation',
                    'recommended_user_id': forward_user.id,
                    'b_note': note,
                    'approved_amount': record.app_total,
                })
                record.state = 'forwarded'
                record._send_forward_notification(forward_user)

            elif perf_type == 'approve':
                approver_limits = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', self.env.uid)])
                if not approver_limits:
                    raise ValidationError(_("User does not have access to approve amounts."))

                max_limit = max(approver_limits.mapped('amount')) if approver_limits else 0.0
                if max_limit < record.app_total:
                    raise ValidationError(_("User %s has insufficient approval limit (%s < %s).") % (
                        self.env.user.name, max_limit, record.app_total
                    ))

                self.env['job.summary.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'approve',
                    'recommended_user_id': False,
                    'b_note': note,
                    'approved_amount': record.app_total,
                })
                record.state = 'approved'
                record._send_approval_notification()

            elif perf_type == 'reject':
                self.env['job.summary.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'reject',
                    'recommended_user_id': False,
                    'b_note': note,
                    'approved_amount': record.app_total,
                })
                record.state = 'rejected'

            record.write({
                'input_performance_type': False,
                'input_forward_to_user_id': False,
                'input_note': False,
            })

    def action_submit_re_approver(self):
        for record in self:
            if not record.can_re_approve_or_forward:
                raise ValidationError(_("Only the user to whom this re-budget request is currently assigned/forwarded can submit."))
            if not record.input_re_performance_type:
                raise ValidationError(_("Performance Type is required."))

            perf_type = record.input_re_performance_type
            forward_user = record.input_re_forward_to_user_id
            note = record.input_re_note

            if perf_type == 'recommendation':
                if not forward_user:
                    raise ValidationError(_("Forward To is required when Forwarded is selected."))

                self.env['job.summary.additional.approver'].create({
                    'job_summary_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'recommendation',
                    'recommended_user_id': forward_user.id,
                    'b_note': note,
                    'approved_amount': record.apptotal,
                })
                record._send_forward_notification(forward_user)

            elif perf_type == 'approve':
                approver_limits = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', self.env.uid)])
                if not approver_limits:
                    raise ValidationError(_("User does not have access to approve amounts."))

                max_limit = max(approver_limits.mapped('amount')) if approver_limits else 0.0
                if max_limit < record.apptotal:
                    raise ValidationError(_("User %s has insufficient approval limit (%s < %s).") % (
                        self.env.user.name, max_limit, record.apptotal
                    ))

                self.env['job.summary.additional.approver'].create({
                    'job_summary_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'approve',
                    'recommended_user_id': False,
                    'b_note': note,
                    'approved_amount': record.apptotal,
                })
                record._send_approval_notification()

            elif perf_type == 'reject':
                self.env['job.summary.additional.approver'].create({
                    'job_summary_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'reject',
                    'recommended_user_id': False,
                    'b_note': note,
                    'approved_amount': record.apptotal,
                })

            record.write({
                'input_re_performance_type': False,
                'input_re_forward_to_user_id': False,
                'input_re_note': False,
            })


class JobSummaryApprover(models.Model):
    _name = 'job.summary.approver'
    _description = 'Job Summary Approver'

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
    approver_id = fields.Many2one('job.summary', string='Job Summary')
    b_note = fields.Char("Note")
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


class JobSummaryItems(models.Model):
    _name = 'job.summary.items'
    _description = 'Job Summary Items'
    _rec_name = 'item_name'

    summary_id = fields.Many2one('job.summary', string='Job Summary')
    name = fields.Char('Name')
    item_name = fields.Char(string='Item Name')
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
    quantity = fields.Float('Quantity')
    unit_price = fields.Float('Unit Price')
    total = fields.Float('Total', compute='_compute_total', store=True)
    approved_amount = fields.Float('Approve', compute='_compute_approved_amount', inverse='_set_approved_amount', store=True)

    @api.depends('quantity', 'unit_price')
    def _compute_total(self):
        for record in self:
            record.total = record.quantity * record.unit_price

    @api.depends('total')
    def _compute_approved_amount(self):
        for record in self:
            record.approved_amount = record.total

    def _set_approved_amount(self):
        for record in self:
            record.total = record.approved_amount
