# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError, AccessError
from odoo.tools import html_escape

_logger = logging.getLogger(__name__)


class DslSlRoomTransfer(models.Model):
    _name = 'dsl.sl.room.transfer'
    _description = 'Hall Room Transfer Request'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'dsl.hall.officer.write.guard']

    name = fields.Char(
        string='Reference', required=True, copy=False,
        readonly=True, default='New',
    )
    allocation_id = fields.Many2one(
        'dsl.sl.allocation.request', string='Allocation',
        required=True, ondelete='restrict', tracking=True,
        domain="[('state', '=', 'provost_approved')]",
    )
    transfer_type_id = fields.Many2one(
        'dsl.room.transfer.type', string='Transfer Type', tracking=True,
        ondelete='restrict',
    )
    require_attachment = fields.Boolean(related='transfer_type_id.require_attachment')
    allow_attachment = fields.Boolean(related='transfer_type_id.allow_attachment')
    attachment_instruction = fields.Char(related='transfer_type_id.attachment_instruction')
    is_payment_required = fields.Boolean(related='transfer_type_id.is_payment_required')
    attachment_ids = fields.Many2many(
        'ir.attachment', 'dsl_sl_room_transfer_attachment_rel',
        'transfer_id', 'attachment_id', string='Documents',
    )
    document_link = fields.Char(
        string='Document Link', tracking=True,
        help="Paste Google Drive or external document link here.",
    )
    is_paid = fields.Boolean(string='Fee Paid', compute='_compute_is_paid')


    # ── Current room (derived from allocation) ────────────────────
    student_id = fields.Many2one(
        'dsl.student', string='Student', store=True, tracking=True,
        compute='_compute_student_id', readonly=False, precompute=True,
        help="Search the student first, then pick one of their approved allocations.",
    )
    student_id_string = fields.Char(related="student_id.student_id_string")
    student_registration_no = fields.Char(related="student_id.student_registration_no")
    old_sl_id = fields.Many2one('dsl.sl', string='Current Hall', tracking=True)
    old_level_id = fields.Many2one('dsl.level', string='Current Level')
    old_room_id = fields.Many2one('dsl.room', string='Current Room', tracking=True)

    # ── New room ──────────────────────────────────────────────────
    new_sl_id = fields.Many2one(
        'dsl.sl', string='New Hall', tracking=True,
        domain="[('sl_type_id.search_code', '=', 'SH')]",
    )
    new_level_id = fields.Many2one(
        'dsl.level', string='New Level',
        domain="[('sl_id', '=', new_sl_id)]", tracking=True,
    )
    new_room_id = fields.Many2one(
        'dsl.room', string='New Room', tracking=True,
        domain="[('level_id', '=', new_level_id), ('available_count', '>', 0)]",
    )
    new_available_count = fields.Integer(related='new_room_id.available_count', string='Available')

    # ── Details ───────────────────────────────────────────────────
    transfer_date = fields.Date(
        string='Transfer Date', default=fields.Date.context_today, tracking=True,
    )
    reason = fields.Text(string='Reason for Transfer')

    # ── Transfer Fee (comes from Transfer Type) ───────────────────
    transfer_fee = fields.Float(
        related='transfer_type_id.fee_amount', string='Transfer Fee',
    )
    fee_product_id = fields.Many2one(
        related='transfer_type_id.fee_product_id', string='Fee Product',
    )
    payment_date = fields.Date(
        string='Payment Date', compute='_compute_payment_info', store=True,
    )
    payment_medium = fields.Char(
        string='Payment Medium', compute='_compute_payment_info', store=True,
    )
    move_ids = fields.One2many('account.move', 'sl_transfer_id', string='Invoices')
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    # ── Approval ──────────────────────────────────────────────────
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('done', 'Done'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', tracking=True)

    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True, tracking=True)
    approved_date = fields.Date(string='Approved Date', readonly=True, tracking=True)
    approval_note = fields.Text(string='Approval Note', tracking=True)

    is_hall_admin = fields.Boolean(string='Is Hall Admin', compute='_compute_transfer_permissions')
    is_allocate_approver = fields.Boolean(string='Is Approver', compute='_compute_transfer_permissions')
    can_edit_draft = fields.Boolean(string='Can Edit Draft', compute='_compute_transfer_permissions')
    can_approve = fields.Boolean(string='Can Approve', compute='_compute_transfer_permissions')
    can_reject = fields.Boolean(string='Can Reject', compute='_compute_transfer_permissions')
    can_create_invoice = fields.Boolean(string='Can Create Invoice', compute='_compute_transfer_permissions')
    allocate_approve_id = fields.Many2one('multi.approval', string="Approval Record", tracking=True, copy=False)
    allocate_approved_date = fields.Datetime(string='Approved Datetime', readonly=True, copy=False)
    allocate_approve_type_id = fields.Many2one('multi.approval.type', string="Approval Type", tracking=True)
    allocate_approve_line_ids = fields.One2many(related='allocate_approve_id.line_ids', string="Approve Lines")
    active = fields.Boolean(string='Active', default=True, tracking=True)
    note = fields.Text(string='Description', tracking=True)

    # ─────────────────────────────────────────────────────────────
    # Role & Approver Helpers
    # ─────────────────────────────────────────────────────────────
    def _is_hall_admin(self):
        return self.env.su or self.env.user.has_group('dsl_hall_core.group_hall_admin')

    def _is_hall_officer(self):
        return self.env.user.has_group('dsl_hall_core.group_hall_officer')

    def _is_accounts_officer(self):
        return self.env.user.has_group('dsl_hall_core.group_accounts_officer')

    def _get_approver_users(self):
        """Return all res.users configured as approvers for this transfer request."""
        self.ensure_one()
        users = self.env['res.users']
        approval = self.sudo().allocate_approve_id
        if approval and approval.line_ids:
            users = approval.line_ids.mapped('user_id')
        if not users:
            approve_type = self.sudo().allocate_approve_type_id or self.sudo().transfer_type_id.approve_type_id
            if approve_type and approve_type.line_ids:
                users = approve_type.line_ids.mapped('user_id')
        return users

    def toggle_active(self):
        """Archive / Unarchive room transfer:
        - Hall Admin: any stage
        - Hall Officer: only Draft and Submitted stages (own responsible hall)
        """
        if not self._is_hall_admin():
            if not self._is_hall_officer():
                raise AccessError(_(
                    "Only Hall Officers (in Draft/Submitted) and Hall Admins can archive or unarchive room transfer requests."
                ))
            self._check_hall_officer_own_hall()
            invalid = self.filtered(lambda r: r.state not in ('draft', 'submitted'))
            if invalid:
                raise UserError(_(
                    "Hall Officers can only archive or unarchive room transfer requests in Draft or Submitted status."
                ))
        for rec in self:
            rec.with_context(bypass_transfer_write_check=True).write({'active': not rec.active})

    # ─────────────────────────────────────────────────────────────
    # CRUD & Guards
    # ─────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.room.transfer') or 'New'
                )
            # Safety net for API/import/portal creation: fill current room from allocation
            if vals.get('allocation_id') and not vals.get('old_room_id'):
                alloc = self.env['dsl.sl.allocation.request'].sudo().browse(vals['allocation_id'])
                vals.setdefault('old_sl_id', alloc.sl_id.id)
                vals.setdefault('old_level_id', alloc.level_id.id)
                vals.setdefault('old_room_id', alloc.room_id.id)
            # Always sync default Approval Type from Transfer Type if not explicitly provided
            if vals.get('transfer_type_id') and not vals.get('allocate_approve_type_id'):
                ttype = self.env['dsl.room.transfer.type'].sudo().browse(vals['transfer_type_id'])
                if ttype.approve_type_id:
                    vals['allocate_approve_type_id'] = ttype.approve_type_id.id
        records = super().create(vals_list)
        records._check_hall_officer_own_hall()
        records._link_attachments_to_transfer()
        return records

    def write(self, vals):
        # Accounts Officers / non-Admin Approvers cannot modify transfer details directly
        if (
            not self.env.context.get('bypass_transfer_write_check')
            and not self._is_hall_admin()
            and not self._is_hall_officer()
        ):
            allowed_approver_fields = {'approval_note', 'message_follower_ids'}
            disallowed = set(vals.keys()) - allowed_approver_fields
            if disallowed:
                raise AccessError(_(
                    "You do not have permission to edit room transfer details. "
                    "Use the available action buttons instead."
                ))
            if 'approval_note' in vals:
                for rec in self:
                    if rec.state != 'submitted' or not rec.can_approve:
                        raise AccessError(_(
                            "Only an authorized approver can add an approval note on a submitted transfer."
                        ))
        if vals.get('allocation_id') and not {'old_sl_id', 'old_level_id', 'old_room_id'} & set(vals):
            alloc = self.env['dsl.sl.allocation.request'].sudo().browse(vals['allocation_id'])
            vals = dict(vals, old_sl_id=alloc.sl_id.id, old_level_id=alloc.level_id.id,
                        old_room_id=alloc.room_id.id)
        if vals.get('transfer_type_id') and 'allocate_approve_type_id' not in vals:
            ttype = self.env['dsl.room.transfer.type'].sudo().browse(vals['transfer_type_id'])
            vals = dict(vals, allocate_approve_type_id=ttype.approve_type_id.id if ttype.approve_type_id else False)
        res = super().write(vals)
        if 'attachment_ids' in vals:
            self._link_attachments_to_transfer()
        return res

    def _link_attachments_to_transfer(self):
        """Link many2many_binary attachments to this room transfer record so all
        authorized Hall users (not just the uploader or System Admin) can read them."""
        for rec in self:
            unlinked = rec.sudo().attachment_ids.filtered(
                lambda a: a.res_model != rec._name or a.res_id != rec.id
            )
            if unlinked:
                unlinked.write({
                    'res_model': rec._name,
                    'res_id': rec.id,
                })

    @api.model
    def _fix_existing_transfer_attachments(self):
        """Idempotent upgrade helper: link existing room transfer attachments."""
        transfers = self.sudo().search([('attachment_ids', '!=', False)])
        transfers._link_attachments_to_transfer()

    def unlink(self):
        if not self._is_hall_admin():
            if not self._is_hall_officer():
                raise AccessError(_("Only Hall Officers (in Draft) and Hall Admins can delete room transfer requests."))
            self._check_hall_officer_own_hall()
            non_draft = self.filtered(lambda r: r.state != 'draft')
            if non_draft:
                raise UserError(_("You can only delete room transfer requests while they are in Draft status."))
        return super().unlink()

    def _hall_guard_halls(self, vals=None):
        """Return the effective Current Hall and New Hall for this transfer."""
        self.ensure_one()
        Sl = self.env['dsl.sl']
        old_sl = Sl.browse(vals['old_sl_id']) if (vals and 'old_sl_id' in vals) else self.old_sl_id
        new_sl = Sl.browse(vals['new_sl_id']) if (vals and 'new_sl_id' in vals) else self.new_sl_id
        return old_sl | new_sl

    def _check_hall_officer_own_hall(self, vals=None):
        """OR rule for Room Transfers: a Hall Officer can manage a transfer if
        they are responsible for EITHER the Current Hall OR the New Hall."""
        user = self.env.user
        if self.env.su or not user.has_group('dsl_hall_core.group_hall_officer'):
            return
        if any(user.has_group('dsl_hall_core.' + g) for g in (
                'group_hall_admin', 'group_accounts_officer', 'group_hall_provost')):
            return

        for rec in self:
            existing_halls = rec.old_sl_id | rec.new_sl_id
            effective_halls = rec._hall_guard_halls(vals)

            # Prevent an unrelated officer from hijacking an already room-assigned
            # or non-draft transfer by changing new_sl_id to their own hall.
            if (
                vals
                and existing_halls
                and (rec.state != 'draft' or rec.new_room_id)
                and not any(user in h.sudo().responsible_sl_officer_ids for h in existing_halls)
            ):
                raise AccessError(_(
                    "You can only update room transfers involving a hall you are responsible for "
                    "(either the Current Hall or the New Hall)."
                ))

            if effective_halls and not any(user in h.sudo().responsible_sl_officer_ids for h in effective_halls):
                raise AccessError(_(
                    "You can only create or update room transfers involving a hall you are responsible for "
                    "(either the Current Hall or the New Hall)."
                ))

    # ─────────────────────────────────────────────────────────────
    # Onchange
    # ─────────────────────────────────────────────────────────────
    @api.onchange('new_room_id')
    def _onchange_new_room_id(self):
        if self.new_room_id:
            self.new_level_id = self.new_room_id.level_id
            self.new_sl_id = self.new_room_id.sl_id

    @api.onchange('allocation_id')
    def _onchange_allocation_id(self):
        alloc = self.allocation_id
        self.old_sl_id = alloc.sl_id
        self.old_level_id = alloc.level_id
        self.old_room_id = alloc.room_id
        if alloc:
            is_same_hall = bool(
                alloc.sl_id and (
                    self._is_hall_admin()
                    or self.env.user in alloc.sl_id.sudo().responsible_sl_officer_ids
                )
            )
            self.new_sl_id = alloc.sl_id if is_same_hall else False
            self.new_level_id = False
            self.new_room_id = False

    @api.depends('allocation_id.student_id')
    def _compute_student_id(self):
        for rec in self:
            if rec.allocation_id:
                rec.student_id = rec.allocation_id.student_id
            elif not rec.student_id:
                rec.student_id = False

    @api.onchange('student_id')
    def _onchange_student_id(self):
        if self.allocation_id and self.allocation_id.student_id != self.student_id:
            self.allocation_id = False
        if self.student_id and not self.allocation_id:
            allocations = self.env['dsl.sl.allocation.request'].search([
                ('student_id', '=', self.student_id.id),
                ('state', '=', 'provost_approved'),
            ])
            # Auto-pick when the student has a single approved allocation
            if len(allocations) == 1:
                self.allocation_id = allocations
                self._onchange_allocation_id()
            else:
                self.old_sl_id = self.old_level_id = self.old_room_id = False
        elif not self.student_id:
            self.old_sl_id = self.old_level_id = self.old_room_id = False

    @api.onchange('transfer_type_id')
    def _onchange_transfer_type_id(self):
        ttype = self.transfer_type_id
        if ttype:
            self.allocate_approve_type_id = ttype.approve_type_id
            if not ttype.allow_attachment:
                self.attachment_ids = False
                self.document_link = False
        else:
            self.allocate_approve_type_id = False

    # ─────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────
    @api.depends('move_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.sudo().move_ids)

    @api.depends('move_ids.payment_state', 'move_ids.state', 'transfer_type_id.is_payment_required')
    def _compute_is_paid(self):
        for rec in self:
            invoices = rec.sudo().move_ids.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state == 'posted')
            rec.is_paid = bool(invoices) and all(
                m.payment_state in ('paid', 'in_payment') for m in invoices)

    @api.depends('move_ids', 'move_ids.payment_state', 'move_ids.state')
    def _compute_payment_info(self):
        for rec in self:
            journals = []
            payment_dates = []
            paid_moves = rec.sudo().move_ids.filtered(
                lambda m: m.move_type == 'out_invoice'
                and m.state == 'posted'
                and m.payment_state in ('paid', 'partial', 'in_payment')
            )
            for move in paid_moves:
                payments = (
                    move._get_reconciled_payments()
                    if hasattr(move, '_get_reconciled_payments')
                    else self.env['account.payment']
                )
                if payments:
                    for p in payments:
                        if p.date:
                            payment_dates.append(p.date)
                        j_type = p.journal_id.type
                        if j_type in ('cash', 'bank') and j_type.capitalize() not in journals:
                            journals.append(j_type.capitalize())
                elif hasattr(move, '_get_reconciled_amls'):
                    for p_move in move._get_reconciled_amls().move_id:
                        if p_move.date:
                            payment_dates.append(p_move.date)
                        j_type = p_move.journal_id.type
                        if j_type in ('cash', 'bank') and j_type.capitalize() not in journals:
                            journals.append(j_type.capitalize())
            rec.payment_date = max(payment_dates) if payment_dates else False
            rec.payment_medium = ", ".join(journals) if journals else False

    @api.depends('state', 'allocate_approve_id', 'allocate_approve_id.line_ids.user_id',
                 'allocate_approve_type_id', 'allocate_approve_type_id.line_ids.user_id',
                 'transfer_type_id', 'transfer_type_id.approve_type_id')
    def _compute_transfer_permissions(self):
        is_admin = self._is_hall_admin()
        is_officer = self._is_hall_officer()
        is_accounts = self._is_accounts_officer()
        uid = self.env.uid
        for rec in self:
            approvers = rec._get_approver_users()
            is_approver = bool(uid in approvers.ids)
            rec.is_hall_admin = is_admin
            rec.is_allocate_approver = is_approver
            rec.can_edit_draft = is_admin or is_officer
            rec.can_approve = is_admin or is_approver
            rec.can_create_invoice = is_admin or is_officer or is_accounts or is_approver
            if rec.state == 'draft':
                rec.can_reject = is_admin or is_officer
            elif rec.state == 'submitted':
                rec.can_reject = is_admin or is_approver
            else:
                rec.can_reject = False

    # ─────────────────────────────────────────────────────────────
    # State Actions
    # ─────────────────────────────────────────────────────────────
    def action_submit(self):
        if not (self._is_hall_admin() or self._is_hall_officer()):
            raise AccessError(_("Only Hall Officers and Hall Admins can submit room transfer requests."))
        self._check_hall_officer_own_hall()

        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only draft transfer requests can be submitted."))
            if not rec.transfer_type_id:
                raise UserError(_("Transfer Type is required before submitting."))
            if not rec.old_room_id:
                raise UserError(_("Allocation has no current room. Cannot submit transfer."))
            if not rec.new_room_id:
                raise UserError(_("New room is required."))
            if rec.old_room_id == rec.new_room_id:
                raise UserError(_("New room must differ from the current room."))

            ttype = rec.transfer_type_id
            has_doc = bool(rec.attachment_ids) or bool(rec.document_link and rec.document_link.strip())
            if ttype.require_attachment and not has_doc:
                raise UserError(
                    _("A document upload or document link is required for this transfer type: %s")
                    % (ttype.attachment_instruction or ttype.name)
                )
            if ttype.require_reason and not rec.reason:
                raise UserError(_("Reason for transfer is required for this transfer type."))
            if ttype.same_hall_only and rec.new_sl_id != rec.old_sl_id:
                raise UserError(_("This transfer type only allows transfers within the same hall."))
            if ttype.is_payment_required and rec.transfer_fee <= 0:
                raise UserError(_("A transfer fee is required for this transfer type."))

            # Sync Approval Type from Transfer Type if not already set
            approve_type = rec.allocate_approve_type_id or ttype.approve_type_id
            if not approve_type:
                raise UserError(_(
                    "No Approval Type is configured for transfer type '%s'. "
                    "Please configure an Approval Type with approvers first."
                ) % ttype.name)
            if not approve_type.sudo().line_ids:
                raise UserError(_(
                    "Approval Type '%s' has no approvers configured in its Approvers list."
                ) % approve_type.name)

            approval = self.env['multi.approval'].sudo().create({
                'name': 'Approval of ' + str(rec.name),
                'type_id': approve_type.id,
                'user_id': rec.create_uid.id or self.env.uid,
            })
            # Transition multi.approval to Submitted and create lines without calling
            # approval.action_submit(), which sends an individual email to line #1 only.
            # Instead, send ONE combined email with all approvers together in To:.
            approval.write({'state': 'Submitted'})
            approval._create_approval_lines()
            pending_draft_lines = approval.line_ids.filtered(lambda l: l.state == 'Draft')
            if pending_draft_lines:
                pending_draft_lines.write({'state': 'Waiting for Approval'})

            rec.with_context(bypass_transfer_write_check=True).write({
                'state': 'submitted',
                'allocate_approve_type_id': approve_type.id,
                'allocate_approve_id': approval.id,
            })

            rec._send_transfer_approval_email(approval.line_ids.mapped('user_id'))

    def _send_transfer_approval_email(self, approver_users):
        """Send a single combined approval email with all approvers in the To: header."""
        self.ensure_one()
        emails = []
        for user in approver_users.sudo():
            email = (user.email or user.partner_id.email or '').strip()
            if email and email not in emails:
                emails.append(email)
        if not emails:
            return

        web_base_url = (
            self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        ).rstrip('/')
        record_url = f"{web_base_url}/mail/view?model=dsl.sl.room.transfer&res_id={self.id}"

        student_name = html_escape(self.student_id.name or '-')
        student_code = html_escape(self.student_id_string or self.student_registration_no or '-')
        transfer_ref = html_escape(self.name or '')
        transfer_type = html_escape(self.transfer_type_id.name or '-')
        from_hall = html_escape(self.old_sl_id.name or '-')
        from_room = html_escape(self.old_room_id.name or '-')
        to_hall = html_escape(self.new_sl_id.name or '-')
        to_room = html_escape(self.new_room_id.name or '-')
        transfer_date = html_escape(str(self.transfer_date or '-'))
        fee_str = f"{self.transfer_fee:,.2f}"
        reason_html = html_escape(self.reason or '-').replace('\n', '<br/>')

        subject = f"[Room Transfer] Approval Required - {self.name} ({self.student_id.name or ''})"
        body_html = f"""
            <div style="font-family: Arial, sans-serif; font-size: 14px; color: #222;">
                <p>Dear Approvers,</p>
                <p>A new room transfer request <strong>{transfer_ref}</strong> has been submitted and requires your review/approval.</p>
                <table style="border-collapse: collapse; width: 100%; max-width: 600px; margin: 12px 0;">
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Reference</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{transfer_ref}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Student</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{student_name} ({student_code})</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Transfer Type</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{transfer_type}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Transfer Fee</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{fee_str}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">From Hall / Room</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{from_hall} — {from_room}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">To Hall / Room</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{to_hall} — {to_room}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Transfer Date</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{transfer_date}</td></tr>
                    <tr><td style="padding: 6px 10px; border: 1px solid #ddd; font-weight: bold;">Reason</td><td style="padding: 6px 10px; border: 1px solid #ddd;">{reason_html}</td></tr>
                </table>
                <p style="margin-top: 16px;">
                    <a href="{record_url}"
                       style="background-color: #714B67; color: #ffffff; padding: 10px 18px; text-decoration: none; border-radius: 5px; display: inline-block;">
                        View Room Transfer
                    </a>
                </p>
            </div>
        """

        email_from = self.env.user.email_formatted or self.env.company.email_formatted
        mail_vals = {
            'subject': subject,
            'body_html': body_html,
            'email_from': email_from,
            'reply_to': email_from,
            'email_to': ', '.join(emails),
            'model': self._name,
            'res_id': self.id,
        }
        try:
            mail = self.env['mail.mail'].sudo().create(mail_vals)
            mail.send()
        except Exception:
            _logger.exception(
                "Failed sending combined room transfer approval email for %s to %s",
                self.name, emails,
            )

    def action_approve(self):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_("Only submitted transfer requests can be approved."))

            approvers = rec._get_approver_users()
            if not (self._is_hall_admin() or self.env.uid in approvers.ids):
                raise AccessError(_(
                    "Only users listed in the Approvers list (or Hall Admin) can approve this room transfer."
                ))

            if rec.transfer_type_id.is_payment_required and not rec.is_paid:
                raise UserError(_(
                    "The transfer fee must be invoiced and fully paid before approval."
                ))

            alloc = rec.allocation_id
            old_room = alloc.room_id          # live value from allocation
            new_room = rec.new_room_id
            student_user = alloc.student_id.user_id if alloc.student_id else False

            # ── Remove student from old room ──────────────────────
            if student_user and old_room:
                old_room.sudo().write({'allocated_user_ids': [(3, student_user.id)]})

            # ── Add student to new room ───────────────────────────
            if student_user and new_room:
                new_room.sudo().write({'allocated_user_ids': [(4, student_user.id)]})

            # ── Update allocation ─────────────────────────────────
            alloc.sudo().write({
                'room_id': new_room.id,
                'level_id': (rec.new_level_id or new_room.level_id).id,
                'sl_id': (rec.new_sl_id or new_room.sl_id).id,
            })

            # ── Any-one-approves update on multi.approval ─────────
            approval = rec.sudo().allocate_approve_id
            if approval and approval.state == 'Submitted':
                matching_lines = approval.line_ids.filtered(lambda l: l.user_id.id == self.env.uid)
                if matching_lines:
                    matching_lines[:1].write({'state': 'Approved'})
                    other_lines = (approval.line_ids - matching_lines[:1]).filtered(
                        lambda l: l.state in ('Draft', 'Waiting for Approval')
                    )
                else:
                    # Approved directly by Hall Admin not listed in lines
                    other_lines = approval.line_ids.filtered(
                        lambda l: l.state in ('Draft', 'Waiting for Approval')
                    )
                if other_lines:
                    other_lines.write({'state': 'Cancel'})
                approval.update_follower(self.env.uid)
                approval.write({'state': 'Approved'})
                approval.message_post(body=_("Approved by %s") % self.env.user.name)

            now = fields.Datetime.now()
            rec.sudo().with_context(bypass_transfer_write_check=True).write({
                'state': 'approved',
                'approved_by': self.env.uid,
                'approved_date': fields.Date.context_today(self),
                'allocate_approved_date': now,
            })

    def action_done(self):
        if not (self._is_hall_admin() or self._is_hall_officer()):
            raise AccessError(_("Only Hall Officers and Hall Admins can mark room transfers as Done."))
        self._check_hall_officer_own_hall()

        for rec in self:
            if rec.state != 'approved':
                raise UserError(_("Only approved transfers can be marked as done."))
            rec.with_context(bypass_transfer_write_check=True).write({'state': 'done'})

    def action_reject(self):
        for rec in self:
            if rec.state == 'draft':
                if not (self._is_hall_admin() or self._is_hall_officer()):
                    raise AccessError(_("Only Hall Officers and Hall Admins can reject draft transfer requests."))
                rec._check_hall_officer_own_hall()
            elif rec.state == 'submitted':
                approvers = rec._get_approver_users()
                if not (self._is_hall_admin() or self.env.uid in approvers.ids):
                    raise AccessError(_(
                        "Only users listed in the Approvers list (or Hall Admin) can reject a submitted transfer."
                    ))
            else:
                raise UserError(_("Only draft or submitted transfers can be rejected."))

            approval = rec.sudo().allocate_approve_id
            if approval and approval.state == 'Submitted':
                matching_lines = approval.line_ids.filtered(lambda l: l.user_id.id == self.env.uid)
                if matching_lines:
                    matching_lines[:1].write({'state': 'Refused'})
                    other_lines = (approval.line_ids - matching_lines[:1]).filtered(
                        lambda l: l.state in ('Draft', 'Waiting for Approval')
                    )
                else:
                    other_lines = approval.line_ids.filtered(
                        lambda l: l.state in ('Draft', 'Waiting for Approval')
                    )
                if other_lines:
                    other_lines.write({'state': 'Cancel'})
                approval.update_follower(self.env.uid)
                approval.write({'state': 'Refused'})
                approval.message_post(body=_("Rejected by %s") % self.env.user.name)

            rec.sudo().with_context(bypass_transfer_write_check=True).write({'state': 'rejected'})

    def action_reset_draft(self):
        if not (self._is_hall_admin() or self._is_hall_officer()):
            raise AccessError(_("Only Hall Officers and Hall Admins can reset rejected transfers to Draft."))
        self._check_hall_officer_own_hall()

        for rec in self:
            if rec.state != 'rejected':
                raise UserError(_("Only rejected transfers can be reset to Draft."))
            rec.with_context(bypass_transfer_write_check=True).write({
                'state': 'draft',
                'approved_by': False,
                'approved_date': False,
                'allocate_approved_date': False,
            })

    # ─────────────────────────────────────────────────────────────
    # Transfer Fee Invoice
    # ─────────────────────────────────────────────────────────────
    def action_create_transfer_invoice(self):
        self.ensure_one()
        approvers = self._get_approver_users()
        is_allowed = (
            self._is_hall_admin()
            or self._is_hall_officer()
            or self._is_accounts_officer()
            or self.env.uid in approvers.ids
        )
        if not is_allowed:
            raise AccessError(_("You do not have permission to create a transfer fee invoice."))
        if self._is_hall_officer() and not (self._is_hall_admin() or self._is_accounts_officer()):
            self._check_hall_officer_own_hall()

        if self.state != 'submitted':
            raise UserError(_("Transfer fee invoice can only be created for submitted transfer requests."))
        if self.transfer_fee <= 0:
            raise UserError(_("Transfer fee must be greater than 0 to create an invoice."))
        existing_invoices = self.sudo().move_ids.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state != 'cancel'
        )
        if existing_invoices:
            raise UserError(_("A transfer fee invoice already exists for this transfer request."))

        # Resolve product: record-level → res.config fallback
        product = self.fee_product_id
        if not product:
            config_product_id = int(
                self.env['ir.config_parameter'].sudo().get_param(
                    'dsl_hall_core.sl_transfer_fee_product_id', 0
                )
            )
            if config_product_id:
                product = self.env['product.product'].sudo().browse(config_product_id).exists()
        if not product:
            raise UserError(_(
                "No Transfer Fee Product is configured.\n"
                "Please set one on this Transfer Type or in Smart Hall → Configuration → Settings."
            ))

        partner = self.allocation_id.student_id.partner_id
        if not partner:
            raise UserError(_("Student has no linked partner/contact."))

        invoice = self.env['account.move'].sudo().create({
            'partner_id': partner.id,
            'move_type': 'out_invoice',
            'sl_transfer_id': self.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'name': 'Room Transfer Fee - {}'.format(self.name),
                'quantity': 1,
                'tax_ids': [(5, 0, 0)],
                'price_unit': self.transfer_fee,
            })],
        })
        invoice.action_post()

        if self.student_id:
            self.student_id.sudo().write({'move_ids': [(4, invoice.id)]})

        try:
            invoice.with_env(self.env).check_access('read')
            return self.action_view_invoices()
        except Exception:
            return True

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'name': 'Transfer Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('sl_transfer_id', '=', self.id)],
            'context': {
                'default_sl_transfer_id': self.id,
                'default_move_type': 'out_invoice',
            },
        }
