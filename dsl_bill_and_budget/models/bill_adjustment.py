# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)


class BillAdjustment(models.Model):
    _name = 'bill.adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Bill And Adjustment'

    name = fields.Char('Bill Name', required=True)
    bill_type = fields.Selection([
        ('bill', 'Bill'),
        ('adjustment', 'Adjustment')
    ], string='Type', default='bill', required=True)
    note = fields.Text('Note')
    ref_no = fields.Char('Reference Number', copy=False, default='New')
    products = fields.One2many('bill.adjustment.items', 'bill_id', string='Products')
    app_amount = fields.Float('Approved Budget Amount', compute='_compute_app_amount', store=True)
    appamount = fields.Float('Approved Re-Budget Amount', compute='_compute_appamount', store=True)
    job_center_id = fields.Many2one('job.center', string='Job Center')
    job_id = fields.Many2one(
        'job.create',
        string='Budget Name',
        domain="[('job_center_id', '=', job_center_id)]"
    )
    vendor_name = fields.Many2one(
        comodel_name="res.partner",
        string='Vendor Name',
        store=True,
    )
    approver = fields.One2many('bill.adjustment.approver', 'approver_id', string='Approver')
    attachment = fields.Binary('Attachment', attachment=True)
    attachment_filename = fields.Char('Attachment Filename')
    user_id = fields.Many2one(
        comodel_name="res.users",
        domain=[('share', '=', False)],
        string='Assign To',
        store=True,
        default=lambda self: self.env.uid
    )
    category_id = fields.Many2one('job.category', string='Category', required=True, tracking=True)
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
    payable_amount = fields.Float('Payable Amount', compute='_compute_payable', store=True)
    subtotal_label = fields.Char(string='Subtotal Label', compute='_compute_tax_summary_labels', store=True)
    tax_excluded_label = fields.Char(string='Tax Excluded Label', compute='_compute_tax_summary_labels', store=True)
    tax_excluded_amount = fields.Float(string='Tax Excluded Amount', compute='_compute_tax_summary_labels', store=True)
    has_tax_excluded = fields.Boolean(string='Has Tax Excluded', compute='_compute_tax_summary_labels', store=True)
    tax_totals_summary_html = fields.Html('Tax and Total Summary', compute='_compute_tax_totals_summary_html', sanitize=False)
    is_percentage = fields.Boolean('Percentage', default=False)
    work_order_number = fields.Many2one(
        'work.order',
        string='Work Order Number',
        domain="[('job_create_id', '=', job_id)]"
    )
    total_advance_approve = fields.Float(
        'Total Advance Approved',
        compute='_compute_total_advance_approve',
        store=True,
        readonly=True
    )
    total_advance_taken = fields.Float(
        'Total Advance Paid',
        compute='_compute_total_advance_taken',
        store=True,
        readonly=True
    )
    invoice_id = fields.Many2one('account.move', string='Invoice')
    label_amount_ids = fields.One2many('bill.adjustment.items', 'bill_id', string='Label and Amount Lines')
    customer_id = fields.Many2one('res.partner', string='Customer')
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
    approved_amount = fields.Float(
        string='Approved Amount',
        compute='_compute_approved_amount',
        store=True,
        readonly=False,
        copy=False,
        tracking=True,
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

    forward_to_user_id = fields.Many2one(
        "res.users",
        string="Forward To",
        compute="_compute_forward_to_user_id",
        store=True,
    )
    attachment_ids = fields.One2many(
        'ir.attachment', 'res_id',
        domain=[('res_model', '=', 'bill.adjustment')],
        string='Attachments'
    )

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

    @api.onchange('job_center_id')
    def _onchange_job_center_id(self):
        pass

    @api.onchange('job_id')
    def _onchange_job_id(self):
        if self.job_id:
            self.user_id = self.job_id.user_id
            if self.job_id.category_id:
                self.category_id = self.job_id.category_id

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

    @api.depends('subtotal', 'vat_rate', 'is_vat_excluded', 'vat_type', 'ait_rate', 'is_ait_excluded', 'ait_type')
    def _compute_tax_amounts(self):
        for record in self:
            s = record.subtotal or 0.0
            v_rate = record.vat_rate or 0.0
            a_rate = record.ait_rate or 0.0

            record.vat_amount = round(s * (v_rate / 100.0), 2) if v_rate else 0.0
            record.ait_amount = round(s * (a_rate / 100.0), 2) if a_rate else 0.0
            record.total_tax_amount = record.vat_amount + record.ait_amount

    @api.depends('subtotal', 'total_advance_taken', 'vat_amount', 'is_vat_excluded', 'vat_type', 'ait_amount', 'is_ait_excluded', 'ait_type')
    def _compute_payable(self):
        for record in self:
            s = record.subtotal or 0.0
            is_vat_exc = record.is_vat_excluded or (record.vat_type == 'excluded')
            is_ait_exc = record.is_ait_excluded or (record.ait_type == 'excluded')
            vat_add = record.vat_amount if is_vat_exc else 0.0
            ait_add = record.ait_amount if is_ait_exc else 0.0
            gross = s + vat_add + ait_add
            record.payable_amount = gross - (record.total_advance_taken or 0.0)

    @api.depends('payable_amount')
    def _compute_approved_amount(self):
        for record in self:
            if record.state in ['draft', 'forwarded'] or not record.approved_amount:
                record.approved_amount = record.payable_amount

    @api.onchange('products', 'payable_amount', 'work_order_number')
    def _onchange_products_sync_approved_amount(self):
        if self.state in ['draft', 'forwarded']:
            self.approved_amount = self.payable_amount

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

            # 1. Subtotal Label (Included Tax logic)
            included_parts = []
            if vat_rate > 0 and not is_vat_excluded:
                included_parts.append(f"VAT {fmt_rate(vat_rate)}")
            if ait_rate > 0 and not is_ait_excluded:
                included_parts.append(f"AIT {fmt_rate(ait_rate)}")

            if included_parts:
                record.subtotal_label = f"Subtotal (Including {' & '.join(included_parts)})"
            else:
                record.subtotal_label = "Subtotal"

            # 2. Excluded Tax Label and Amount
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
        'subtotal', 'subtotal_label', 'tax_excluded_label', 'tax_excluded_amount',
        'has_tax_excluded', 'total_advance_taken', 'payable_amount'
    )
    def _compute_tax_totals_summary_html(self):
        for record in self:
            subtotal = record.subtotal or 0.0
            advance_paid = record.total_advance_taken or 0.0
            net_payable = record.payable_amount or 0.0
            subtotal_label = f"{record.subtotal_label or 'Subtotal'}:"
            has_tax_excluded = record.has_tax_excluded
            tax_excluded_label = f"{record.tax_excluded_label}:" if record.tax_excluded_label else ""
            tax_excluded_amt = record.tax_excluded_amount or 0.0

            def fmt_amt(val):
                return f"{val:,.2f}"

            # Build HTML rows
            rows = []
            # Subtotal row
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

            # Excluded Tax row (only if any tax is excluded)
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

            # Advance Paid row
            rows.append(f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #6c757d; white-space: nowrap;">
                        Advance Paid:
                    </td>
                    <td style="text-align: right; padding: 5px 0; width: 130px; white-space: nowrap; color: {'#dc3545' if advance_paid > 0 else '#6c757d'};">
                        {fmt_amt(advance_paid)}
                    </td>
                </tr>
            """)

            # Net Payable row (Divider / Total separator)
            rows.append(f"""
                <tr style="border-top: 2px solid #212529;">
                    <td style="text-align: right; padding: 9px 16px 5px 0; font-size: 15px; font-weight: 700; color: #212529; white-space: nowrap;">
                        Net Payable:
                    </td>
                    <td style="text-align: right; padding: 9px 0 5px 0; width: 130px; font-size: 16px; font-weight: 700; color: #0d6efd; white-space: nowrap;">
                        {fmt_amt(net_payable)}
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
        self._compute_payable()
        self._compute_approved_amount()
        self._compute_tax_summary_labels()
        self._compute_tax_totals_summary_html()

    @api.depends('work_order_number')
    def _compute_total_advance_taken(self):
        for adjustment in self:
            if adjustment.work_order_number:
                paid_cost_advances = self.env['cost.advance'].search([
                    ('work_order_number', '=', adjustment.work_order_number.id),
                    ('state', '=', 'paid')
                ])
                summary_advances = self.env['approve.advance.summary'].search([
                    ('work_order_number', '=', adjustment.work_order_number.id),
                    ('state', '=', 'paid')
                ])
                if not summary_advances:
                    summary_advances = self.env['approve.advance.summary'].search([
                        ('work_order_number', '=', adjustment.work_order_number.id)
                    ])

                total_cost_adv = sum(adv.advance_approve or adv.subtotal or adv.advance_amount for adv in paid_cost_advances)
                total_summary_adv = sum(summary_advances.mapped('advance_amount'))
                adjustment.total_advance_taken = total_cost_adv + total_summary_adv
            else:
                adjustment.total_advance_taken = 0.0

    @api.depends('work_order_number')
    def _compute_total_advance_approve(self):
        for adjustment in self:
            if adjustment.work_order_number:
                cost_advance_records = self.env['cost.advance'].search([
                    ('work_order_number', '=', adjustment.work_order_number.id),
                    ('state', 'in', ['approved', 'accounts', 'payment_ready', 'paid'])
                ])
                if not cost_advance_records:
                    cost_advance_records = self.env['cost.advance'].search([
                        ('work_order_number', '=', adjustment.work_order_number.id),
                        ('advance_approve', '>', 0)
                    ])

                total_adv_app = sum(adv.advance_approve or adv.subtotal or adv.advance_amount for adv in cost_advance_records)
                adjustment.total_advance_approve = total_adv_app
            else:
                adjustment.total_advance_approve = 0.0

    @api.depends('products.total', 'label_amount_ids.total')
    def _compute_subtotal(self):
        for record in self:
            record.subtotal = sum(record.products.mapped('total')) or sum(record.label_amount_ids.mapped('total'))

    @api.onchange('is_percentage')
    def _onchange_is_percentage(self):
        for item in self.products:
            item._compute_total()
        for item in self.label_amount_ids:
            item._compute_total()
        self._compute_subtotal()
        self._compute_tax_amounts()
        self._compute_payable()
        self._compute_approved_amount()
        self._compute_tax_totals_summary_html()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') and not vals.get('job_id') and not vals.get('products'):
                raise ValidationError(_("Bill Name is required before saving."))
            if not vals.get('ref_no') or vals.get('ref_no') in ['/', 'New']:
                b_type = vals.get('bill_type', 'bill')
                if b_type == 'adjustment':
                    vals['ref_no'] = self.env['bill.budget.ref.mixin']._get_ref_code(
                        'dsl.adjustment.ref', 'ADJ', date_val=fields.Date.today()
                    )
                else:
                    vals['ref_no'] = self.env['bill.budget.ref.mixin']._get_ref_code(
                        'dsl.bill.ref', 'BILL', date_val=fields.Date.today()
                    )
        return super(BillAdjustment, self).create(vals_list)

    def write(self, vals):
        res = super(BillAdjustment, self).write(vals)
        if any(f in vals for f in ['is_percentage', 'vat_rate', 'vat_type', 'is_vat_excluded', 'ait_rate', 'ait_type', 'is_ait_excluded', 'work_order_number']):
            for record in self:
                if 'is_percentage' in vals:
                    record.products._compute_total()
                record._compute_subtotal()
                record._compute_tax_amounts()
                record._compute_payable()
                if 'approved_amount' not in vals:
                    record._compute_approved_amount()
        return res

    @api.depends('job_id')
    def _compute_app_amount(self):
        for record in self:
            if record.job_id:
                job_summary = self.env['job.summary'].search([
                    ('job_create_id', '=', record.job_id.id),
                    ('state', '=', 'approved')
                ], limit=1)
                if not job_summary:
                    job_summary = self.env['job.summary'].search([
                        ('job_create_id', '=', record.job_id.id)
                    ], limit=1)
                record.app_amount = job_summary.app_total if job_summary else 0.0
            else:
                record.app_amount = 0.0

    @api.depends('job_id')
    def _compute_appamount(self):
        for record in self:
            if record.job_id:
                job_summary = self.env['job.summary'].search([
                    ('job_create_id', '=', record.job_id.id),
                    ('state', '=', 'approved')
                ], limit=1)
                if not job_summary:
                    job_summary = self.env['job.summary'].search([
                        ('job_create_id', '=', record.job_id.id)
                    ], limit=1)
                record.appamount = job_summary.apptotal if job_summary else 0.0
            else:
                record.appamount = 0.0

    @api.depends(
        'approver', 'approver.option', 'approver.recommended_user_id', 'approver.time_of_approval', 'state',
        'accounts_team_id', 'accounts_team_id.leader_id', 'accounts_team_id.member_ids', 'accounts_user_id'
    )
    def _compute_forward_to_user_id(self):
        for adjustment in self:
            if adjustment.state == 'accounts':
                if adjustment.accounts_team_id:
                    adjustment.forward_to_user_id = adjustment.accounts_team_id.leader_id or (adjustment.accounts_team_id.member_ids and adjustment.accounts_team_id.member_ids[0]) or adjustment.accounts_user_id
                elif adjustment.accounts_user_id:
                    adjustment.forward_to_user_id = adjustment.accounts_user_id
                else:
                    adjustment.forward_to_user_id = False
            else:
                recommendation_lines = adjustment.approver.filtered(
                    lambda line: line.option == 'recommendation' and line.recommended_user_id
                )
                if recommendation_lines:
                    recommendation_lines = recommendation_lines.sorted(
                        key=lambda line: (line.time_of_approval or fields.Datetime.now(), line.id),
                        reverse=True,
                    )
                    adjustment.forward_to_user_id = recommendation_lines[0].recommended_user_id
                else:
                    adjustment.forward_to_user_id = False

    def bill_approve(self):
        self.ensure_one()
        approved = False
        approved_users = []

        for line in self.approver:
            approve_user = line.user_id.id
            if approve_user in approved_users:
                raise ValidationError(_("User %s has already approved this bill.") % line.user_id.name)

            if line.option == 'approve':
                approved = True
                approved_users.append(approve_user)

                approvers = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', approve_user)])
                if not approvers:
                    raise ValidationError(_("Approver not found or has no approval rights."))

                approve_target = self.approved_amount or self.payable_amount or self.subtotal
                for app_lim in approvers:
                    if app_lim.amount < approve_target:
                        raise ValidationError(_("User %s has insufficient approval limit.") % app_lim.user_id.name)

        approve_target = self.approved_amount or self.payable_amount or self.subtotal
        if self.app_amount and approve_target > self.app_amount:
            if not self.appamount or approve_target > self.appamount:
                raise ValidationError(_("Bill cannot exceed the approved budget amount."))

        if approved:
            self.state = 'approved'
            self._send_approval_notification()
        else:
            raise ValidationError(_("The flow has not been approved by any approver. State cannot be changed to approved."))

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
            subject = f"Forwarded Bill/Adjustment {record.name or ''}"
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
            menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""
            url = f"{base_url}/web?#id={record.id}&model=bill.adjustment&view_type=form{menu_id}"
            button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'
            job_name = record.job_id.name if record.job_id else ''
            purpose_text = "for accounts processing" if record.state == 'accounts' else "for approval"
            job_part = f" of {job_name}" if job_name else ""
            body = f"Dear {forward_user.name},<br/><br/>{self.env.user.name} has forwarded Bill/Adjustment ({record.name}){job_part} to you {purpose_text}.<br/><br/>{button_html}"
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
                    record.message_post(body=f"Email sent successfully to {forward_user.name} for bill/adjustment forwarding.")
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

                approved_amt = record.approved_amount or record.payable_amount or record.subtotal
                if not record.approved_amount:
                    record.approved_amount = approved_amt

                self.env['bill.adjustment.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'recommendation',
                    'recommended_user_id': forward_user.id,
                    'ba_note': note,
                    'approved_amount': approved_amt,
                })
                record.state = 'forwarded'
                record._send_forward_notification(forward_user)

            elif perf_type == 'approve':
                approver_limits = self.env['amount.approval'].with_user(SUPERUSER_ID).search([('user_id', '=', self.env.uid)])
                if not approver_limits:
                    raise ValidationError(_("User does not have access to approve amounts."))

                max_limit = max(approver_limits.mapped('amount')) if approver_limits else 0.0
                approve_target = record.approved_amount or record.payable_amount or record.subtotal
                if max_limit < approve_target:
                    raise ValidationError(_("User %s has insufficient approval limit (%s < %s).") % (
                        self.env.user.name, max_limit, approve_target
                    ))

                if record.app_amount and approve_target > record.app_amount:
                    if not record.appamount or approve_target > record.appamount:
                        raise ValidationError(_("Bill cannot exceed the approved budget amount."))

                if not record.approved_amount:
                    record.approved_amount = approve_target

                self.env['bill.adjustment.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'approve',
                    'recommended_user_id': False,
                    'ba_note': note,
                    'approved_amount': record.approved_amount,
                })
                record.state = 'approved'
                record._send_approval_notification()

            elif perf_type == 'reject':
                self.env['bill.adjustment.approver'].create({
                    'approver_id': record.id,
                    'user_id': self.env.user.id,
                    'option': 'reject',
                    'recommended_user_id': False,
                    'ba_note': note,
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
            target_user = record.user_id or record.create_uid
            assign_to_email = (target_user.email or target_user.login) if target_user else False
            if not assign_to_email:
                continue

            job_name = record.job_id.name or ''
            name_field_value = record.name or ''
            subject = f"Bill Adjustment for {job_name or name_field_value} Approved"
            body = f"Dear {target_user.name},<br/><br/>The bill '{name_field_value}' for the job '{job_name}' has been approved.<br/><br/>Best regards,<br/>{self.env.user.name}"

            mail_values = {
                'subject': subject,
                'body_html': body,
                'email_from': self.env.user.email or self.env.user.login,
                'email_to': assign_to_email,
                'auto_delete': True,
            }
            try:
                self.env['mail.mail'].sudo().create(mail_values).send()
                record.message_post(body=f"Approval notification email sent to {target_user.name}.")
            except Exception as e:
                _logger.warning("Failed to send approval notification email: %s", str(e))
        return True

    def action_to_accounts(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_("Only approved bills/adjustments can be sent to accounts."))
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
                body=_("Bill/Adjustment forwarded to Accounts Team '%s' by %s.") % (target_name, self.env.user.name),
                email_from=email_from,
            )
        except Exception as e:
            _logger.warning("Failed to post accounts forward message: %s", str(e))

    def action_payment_ready(self):
        self.ensure_one()
        if self.state != 'accounts':
            raise UserError(_("Bill/Adjustment must be in Accounts stage to mark as Payment Ready."))
        self.state = 'payment_ready'
        try:
            email_from = self.env.user.email_formatted or self.env.company.email_formatted or 'noreply@localhost'
            self.message_post(
                body=_("Bill/Adjustment marked as Payment Ready by %s.") % self.env.user.name,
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
                    body=_("Bill/Adjustment marked as Paid by %s.") % self.env.user.name,
                    email_from=email_from,
                )
            except Exception as e:
                _logger.warning("Failed to post paid message: %s", str(e))

    def _prepare_invoice_lines(self):
        self.ensure_one()
        target_payable = self.approved_amount or self.payable_amount or 0.0
        invoice_lines = []

        if self.products:
            # 1. Add item lines
            for item in self.products:
                desc = item.item_name or "Bill Item"
                if item.unit:
                    desc = f"{desc} ({item.unit})"
                qty = item.quantity or 1.0
                price = item.unit_price or 0.0
                if item.percentage:
                    price = round(price * (item.percentage / 100.0), 2)

                invoice_lines.append((0, 0, {
                    'name': desc,
                    'quantity': qty,
                    'price_unit': price,
                }))

            # 2. Add tax lines if excluded (added to gross)
            is_vat_exc = self.is_vat_excluded or (self.vat_type == 'excluded')
            is_ait_exc = self.is_ait_excluded or (self.ait_type == 'excluded')
            if is_vat_exc and self.vat_amount:
                invoice_lines.append((0, 0, {
                    'name': f"VAT ({self.vat_rate}%)" if self.vat_rate else "VAT",
                    'quantity': 1.0,
                    'price_unit': round(self.vat_amount, 2),
                }))
            if is_ait_exc and self.ait_amount:
                invoice_lines.append((0, 0, {
                    'name': f"AIT ({self.ait_rate}%)" if self.ait_rate else "AIT",
                    'quantity': 1.0,
                    'price_unit': round(self.ait_amount, 2),
                }))

            # 3. Deduct advance paid
            if self.total_advance_taken and self.total_advance_taken > 0:
                invoice_lines.append((0, 0, {
                    'name': "Less: Advance Paid",
                    'quantity': 1.0,
                    'price_unit': -round(self.total_advance_taken, 2),
                }))
        else:
            desc = f"Bill / Adjustment - {self.job_id.name if self.job_id else (self.name or 'Payment')}"
            invoice_lines.append((0, 0, {
                'name': desc,
                'quantity': 1.0,
                'price_unit': round(target_payable, 2),
            }))

        return invoice_lines

    def open_invoice_form(self):
        self.ensure_one()
        invoice_lines = self._prepare_invoice_lines()
        target_payable = self.approved_amount or self.payable_amount or 0.0

        if not self.invoice_id:
            invoice_data = {
                'partner_id': self.vendor_name.id if self.vendor_name else False,
                'payment_reference': self.job_id.name if self.job_id else False,
                'approve_amount': self.app_amount,
                'receive_amount': target_payable,
                'ref': self.ref_no or self.name or False,
                'total_advance_taken': self.total_advance_taken,
                'total_advance_approve': self.total_advance_approve,
                'type_id': self.id,
                'invoice_date': (self.create_date.date() if self.create_date else fields.Date.today()),
                'move_type': 'in_invoice',
                'invoice_line_ids': invoice_lines,
            }
            new_invoice = self.env['account.move'].create(invoice_data)
            self.env['account.move']._bb_tag_hall(new_invoice, self.job_center_id)
            self.invoice_id = new_invoice
        else:
            new_invoice = self.invoice_id
            vals_to_update = {}
            if not new_invoice.type_id:
                vals_to_update['type_id'] = self.id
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

    def send_bill_and_adjustment_email(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        menu_ref = self.env.ref('dsl_bill_and_budget.menu_multi_approval_root', raise_if_not_found=False)
        menu_id = f"&menu_id={menu_ref.id}" if menu_ref else ""
        url = f"{base_url}/web?#id={self.id}&model=bill.adjustment&view_type=form{menu_id}"
        button_html = f'<a href="{url}" style="background-color: #4CAF50; color: white; padding: 10px; text-align: center; text-decoration: none; display: inline-block; border-radius: 5px;">View Details</a>'

        for approver in self.approver:
            if not approver.recommended_user_id:
                continue
            recommending_email = approver.user_id.email or approver.user_id.login
            recommended_email = approver.recommended_user_id.email or approver.recommended_user_id.login
            job_name = self.job_id.name if self.job_id else ''
            subject = f"Forwarded Job Summary {self.name}"
            body = f"Dear {approver.recommended_user_id.name},<br/><br/>{approver.user_id.name} has recommended you for the Bill And Adjustment approval of {self.name} of {job_name}. Click the button below to view the details:<br/><br/>{button_html}"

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
                    self.message_post(body=f"Email sent successfully to {approver.recommended_user_id.name} for the bill and adjustment forwarding.")
            except Exception as e:
                _logger.warning("Failed to send bill and adjustment email: %s", str(e))

    def action_attach_files(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Attach Files'),
            'res_model': 'bill.adjustment.attachment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_bill_id': self.id,
            }
        }


class BillAdjustmentItems(models.Model):
    _name = 'bill.adjustment.items'
    _description = 'Job Summary Items'
    _rec_name = 'item_name'

    bill_id = fields.Many2one('bill.adjustment', string='Bill Adjustment')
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
    approved_amount = fields.Float('Approve', compute='_compute_approved_amount', inverse='_set_approved_amount', store=True)

    @api.depends('quantity', 'unit_price', 'percentage', 'bill_id.is_percentage')
    def _compute_total(self):
        for record in self:
            is_pct = record.bill_id.is_percentage if record.bill_id else self.env.context.get('default_is_percentage', False)
            if is_pct and record.percentage:
                record.total = round(record.quantity * (record.unit_price * (record.percentage / 100.0)), 2)
            else:
                record.total = round(record.quantity * record.unit_price, 2)

    @api.depends('total')
    def _compute_approved_amount(self):
        for record in self:
            record.approved_amount = record.total

    def _set_approved_amount(self):
        for record in self:
            record.total = record.approved_amount


class ItemMaster(models.Model):
    _name = 'item.master'
    _description = 'Item Master for Bill Adjustment'

    name = fields.Char('Item Name', required=True)


class BillAdjustmentApprover(models.Model):
    _name = 'bill.adjustment.approver'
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
    approver_id = fields.Many2one('bill.adjustment', string='Job Summary')
    time_of_approval = fields.Datetime(
        string='Time of Approval/Forward',
        default=fields.Datetime.now
    )
    ba_note = fields.Char('Note')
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
