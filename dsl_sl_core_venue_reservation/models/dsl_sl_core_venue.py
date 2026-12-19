# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from datetime import datetime


class DslSlCoreVenue(models.Model):
    _name = 'dsl.sl.core.venue'
    _description = 'Smart Living Core Venue Reservation'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Reference ────────────────────────────────────────────────────
    name = fields.Char(
        string='Reference', readonly=True, copy=False,
        default='New', tracking=True,
    )

    # ── Requester (generic user — no student dependency) ─────────────
    user_id = fields.Many2one(
        'res.users', string='Requested By',
        required=True, tracking=True,
        default=lambda self: self.env.user,
        ondelete='restrict',
    )
    user_phone = fields.Char(
        related='user_id.partner_id.phone', string='Phone',
    )
    user_email = fields.Char(
        related='user_id.partner_id.email', string='Email',
    )

    # ── Venue Location ────────────────────────────────────────────────
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        tracking=True,
    )
    sl_type_code = fields.Char(
        related='sl_type_id.search_code',
        store=True, readonly=True,
        string='SL Type Code',
    )
    sl_id = fields.Many2one(
        'dsl.sl', string='Smart Living', required=True, tracking=True
    )
    level_id = fields.Many2one(
        'dsl.level', string='Level', tracking=True,
    )
    room_id = fields.Many2one(
        'dsl.room', string='Venue Room', required=True, tracking=True,
    )

    # ── Booking Datetime ──────────────────────────────────────────────
    start_datetime = fields.Datetime(
        string='Start Date & Time', required=True, tracking=True,
    )
    end_datetime = fields.Datetime(
        string='End Date & Time', required=True, tracking=True,
    )

    # ── Meta ──────────────────────────────────────────────────────────
    apply_from = fields.Selection(
        [('direct', 'Direct'), ('online', 'Online')],
        string='Applied From', default='direct', required=True, tracking=True,
    )
    note = fields.Text(string='Note')
    verify_note = fields.Text(string='Verify Note', tracking=True)
    approve_note = fields.Text(string='Approve Note', tracking=True)
    reject_note = fields.Text(string='Reject Note', tracking=True)

    # ── State ─────────────────────────────────────────────────────────
    state = fields.Selection([
        ('draft',    'Draft'),
        ('submit',   'Submitted'),
        ('verify',   'Verified'),
        ('approve',  'Approved'),
        ('allocate', 'Allocated'),
        ('reject',   'Rejected'),
        ('cancel',   'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    # ── Invoice ───────────────────────────────────────────────────────
    invoice_id = fields.Many2one(
        'account.move', string='Invoice', readonly=True, tracking=True,
        copy=False,
    )
    payment_state = fields.Selection(
        related='invoice_id.payment_state',
        string='Payment Status', store=True,
    )
    currency_id = fields.Many2one(
        related='invoice_id.currency_id',
        string='Currency', store=True,
    )
    invoice_amount = fields.Monetary(
        related='invoice_id.amount_total',
        string='Invoice Amount', store=True,
        currency_field='currency_id',
    )

    # ── Multi-level Approval ──────────────────────────────────────────
    is_allocate_approver = fields.Boolean(
        string='Is Approver',
        compute='_compute_is_allocate_approver',
    )
    allocate_approve_id = fields.Many2one(
        'multi.approval', string='Approval', tracking=True,
    )
    allocate_approved_date = fields.Datetime(string='Approved Date')
    allocate_approve_type_id = fields.Many2one(
        'multi.approval.type', string='Approval Type',
    )
    allocate_approve_line_ids = fields.One2many(
        related='allocate_approve_id.line_ids',
        string='Approval Lines', tracking=True,
    )

    # ── Sequence ──────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.core.venue') or 'New'
                )
        return super().create(vals_list)

    # ── Onchange helpers ──────────────────────────────────────────────
    @api.onchange('room_id')
    def _onchange_room_id(self):
        if self.room_id:
            self.level_id = self.room_id.level_id
            self.sl_id = self.room_id.sl_id

    @api.onchange('level_id')
    def _onchange_level_id(self):
        if self.level_id and not self.sl_id:
            self.sl_id = self.level_id.sl_id
        self.room_id = False

    @api.onchange('sl_id')
    def _onchange_sl_id(self):
        if self.sl_id:
            self.sl_type_id = self.sl_id.sl_type_id
        else:
            self.sl_type_id = False
        self.level_id = False
        self.room_id = False

    # ── Default get — read sl_type from context ───────────────────────
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        search_code = self.env.context.get('default_sl_type_search_code')
        if search_code:
            sl_type = self.env['dsl.sl.type'].sudo().search(
                [('search_code', '=', search_code)], limit=1
            )
            if sl_type:
                res['sl_type_id'] = sl_type.id
        return res

    # ── Constraints ───────────────────────────────────────────────────
    @api.constrains('start_datetime', 'end_datetime')
    def _check_datetime_order(self):
        for rec in self:
            if rec.start_datetime and rec.end_datetime:
                if rec.end_datetime <= rec.start_datetime:
                    raise ValidationError(
                        'End Date & Time must be after Start Date & Time.'
                    )

    @api.constrains('room_id', 'start_datetime', 'end_datetime', 'state')
    def _check_booking_conflict(self):
        conflict_states = ['submit', 'verify', 'approve', 'allocate']
        for rec in self:
            if rec.state not in conflict_states:
                continue
            if not rec.room_id or not rec.start_datetime or not rec.end_datetime:
                continue
            overlapping = self.search([
                ('id', '!=', rec.id),
                ('room_id', '=', rec.room_id.id),
                ('state', 'in', conflict_states),
                ('start_datetime', '<', rec.end_datetime),
                ('end_datetime', '>', rec.start_datetime),
            ])
            if overlapping:
                raise ValidationError(
                    f"Room '{rec.room_id.name}' is already booked for "
                    f"the selected time range "
                    f"({rec.start_datetime} → {rec.end_datetime}). "
                    f"Conflicting booking: {overlapping[0].name}."
                )

    # ── Computed ──────────────────────────────────────────────────────
    def _compute_is_allocate_approver(self):
        for rec in self:
            rec.is_allocate_approver = False
            if rec.allocate_approve_id.state == 'Submitted':
                for line in rec.allocate_approve_id.line_ids:
                    if line.state != 'Approved' and line.user_id.id == self.env.uid:
                        rec.is_allocate_approver = True
                        rec.allocate_approved_date = datetime.now()
                        break

    # ── Private helpers ───────────────────────────────────────────────
    def _create_and_post_invoice(self):
        """Create and post an invoice for the venue reservation."""
        self.ensure_one()
        ICP = self.env['ir.config_parameter'].sudo()
        product_id = int(
            ICP.get_param('dsl_sl_core_venue_reservation.venue_product_id', 0)
        )
        if not product_id:
            raise UserError(
                "Please configure the Venue Booking Product in "
                "Smart Living → Configuration → Settings."
            )

        partner = self.user_id.partner_id
        if not partner:
            raise UserError("The requester does not have a linked contact/partner.")

        fee = (
            self.room_id.room_type_id.venue_amount
            if self.room_id.room_type_id else 0.0
        )

        start_str = (
            self.start_datetime.strftime('%Y-%m-%d %H:%M')
            if self.start_datetime else ''
        )
        end_str = (
            self.end_datetime.strftime('%Y-%m-%d %H:%M')
            if self.end_datetime else ''
        )

        invoice = self.env['account.move'].create({
            'partner_id': partner.id,
            'move_type': 'out_invoice',
            'invoice_line_ids': [(0, 0, {
                'product_id': product_id,
                'name': (
                    f"Venue Reservation — {self.room_id.name} "
                    f"({start_str} to {end_str})"
                ),
                'quantity': 1,
                'price_unit': fee,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        invoice.action_post()
        self.invoice_id = invoice.id

    def _assert_sl_officer(self):
        """Raise if current user is not an SL admin or officer of the booked SL."""
        self.ensure_one()
        is_admin = self.env.user.has_group('dsl_sl_core.group_sl_admin')
        if not is_admin and self.env.user not in self.sl_id.responsible_sl_officer_ids:
            raise UserError(
                f"Only responsible Smart Living Officers of '{self.sl_id.name}' "
                f"or SL Admins can perform this action."
            )

    # ── State Actions ─────────────────────────────────────────────────
    def action_submit(self):
        self.write({'state': 'submit'})
        for rec in self:
            if not rec.invoice_id:
                rec._create_and_post_invoice()
        return True

    def action_verify(self):
        for rec in self:
            rec._assert_sl_officer()
            if rec.allocate_approve_type_id:
                approval = self.env['multi.approval'].sudo().create({
                    'name': 'Approval of ' + str(rec.name),
                    'type_id': rec.allocate_approve_type_id.id,
                    'user_id': rec.create_uid.id,
                })
                approval.action_submit()
                rec.state = 'verify'
                rec.allocate_approve_id = approval.id
            else:
                rec.state = 'approve'

    def action_approve(self):
        for rec in self:
            if rec.allocate_approve_id:
                rec.allocate_approve_id.action_approve()
            rec.state = 'approve'

    def action_allocate(self):
        for rec in self:
            rec._assert_sl_officer()
            rec.state = 'allocate'

    def action_reject(self):
        for rec in self:
            if rec.allocate_approve_id:
                rec.allocate_approve_id.action_refuse()
            rec.state = 'reject'

    def action_cancel(self):
        for rec in self:
            if rec.state in ('cancel', 'reject'):
                raise UserError("This booking is already cancelled/rejected.")
            rec.state = 'cancel'

    def action_reset_draft(self):
        for rec in self:
            if rec.state not in ('cancel', 'reject'):
                raise UserError("Only cancelled or rejected bookings can be reset to draft.")
            rec.state = 'draft'

    # ── Smart Button ──────────────────────────────────────────────────
    def action_view_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Invoice',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
        }
