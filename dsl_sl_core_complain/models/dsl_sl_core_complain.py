# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlCoreComplain(models.Model):
    _name = 'dsl.sl.core.complain'
    _description = 'Smart Living Core Complain'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Reference ─────────────────────────────────────────────────────
    code = fields.Char(
        string='Code', required=True, copy=False,
        readonly=True, default='New',
    )
    name = fields.Char(string='Complain Title', required=True, tracking=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Internal Note')
    complain_date = fields.Date(
        string='Complain Date',
        default=fields.Date.context_today,
        tracking=True,
    )
    complain_body = fields.Text(string='Complain Details', required=True)
    complain_category_id = fields.Many2one(
        'dsl.sl.core.complain.category',
        string='Category', required=True, tracking=True,
    )
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'dsl_sl_core_complain_attachment_rel',
        'complain_id', 'attachment_id',
        string='Attachments',
    )

    # ── Location (direct selection — no allocation model needed) ──────
    sl_id = fields.Many2one('dsl.sl', string='Smart Living', tracking=True)
    level_id = fields.Many2one(
        'dsl.level', string='Level', tracking=True,
        domain="[('sl_id', '=', sl_id)]",
    )
    room_id = fields.Many2one(
        'dsl.room', string='Room', tracking=True,
        domain="[('level_id', '=', level_id)]",
    )

    # ── Complainant (only users allocated in the selected room) ──────
    room_allocated_user_ids = fields.Many2many(
        'res.users',
        compute='_compute_room_allocated_user_ids',
        string='Room Allocated Users',
    )
    user_id = fields.Many2one(
        'res.users', string='Complainant',
        tracking=True,
    )

    # ── SL Type ───────────────────────────────────────────────────────
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        tracking=True,
    )
    sl_type_code = fields.Char(
        related='sl_type_id.search_code',
        store=True,
        readonly=True,
        string='SL Type Code',
    )

    # ── Responsible Users (auto-filled from Smart Living) ─────────────
    responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_core_complain_responsible_rel',
        'complain_id', 'user_id',
        string='Responsible Users',
        domain="[('share', '=', False)]",
        tracking=True,
    )

    # ── Response ──────────────────────────────────────────────────────
    response_user_id = fields.Many2one(
        'res.users', string='Response By',
        domain="[('share', '=', False)]",
        readonly=True, tracking=True,
    )
    response_date = fields.Date(string='Response Date', readonly=True, tracking=True)
    response_note = fields.Text(string='Response Note')

    # ── State ─────────────────────────────────────────────────────────
    state = fields.Selection([
        ('new',         'New Request'),
        ('in_progress', 'In Progress'),
        ('pending',     'Pending'),
        ('completed',   'Completed'),
        ('cancelled',   'Cancelled'),
    ], string='Status', default='new', tracking=True)

    # ── Access helpers ────────────────────────────────────────────────
    is_responsible_user = fields.Boolean(compute='_compute_is_responsible_user')
    can_act = fields.Boolean(compute='_compute_can_act')

    # ─────────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────────
    @api.depends('room_id')
    def _compute_room_allocated_user_ids(self):
        """Users allocated in the currently selected room."""
        for rec in self:
            rec.room_allocated_user_ids = rec.room_id.allocated_user_ids if rec.room_id else self.env['res.users']

    @api.depends('responsible_user_ids')
    def _compute_is_responsible_user(self):
        for rec in self:
            rec.is_responsible_user = self.env.user.id in rec.responsible_user_ids.ids

    @api.depends('responsible_user_ids')
    def _compute_can_act(self):
        is_manager = self.env.user.has_group('dsl_sl_core_complain.group_core_complain_manager')
        for rec in self:
            rec.can_act = is_manager or self.env.user.id in rec.responsible_user_ids.ids

    # ─────────────────────────────────────────────────────────────────
    # Onchange
    # ─────────────────────────────────────────────────────────────────
    @api.onchange('room_id')
    def _onchange_room_id(self):
        """When room changes, reset user_id if they're no longer in the new room."""
        if self.room_id:
            if self.user_id and self.user_id not in self.room_id.allocated_user_ids:
                self.user_id = False
        else:
            self.user_id = False

    @api.onchange('sl_id')
    def _onchange_sl_id(self):
        """Reset dependent fields when Smart Living changes."""
        if not self.sl_id:
            self.level_id = False
            self.room_id = False
            self.responsible_user_ids = False

    @api.onchange('level_id')
    def _onchange_level_id(self):
        """Auto-fill responsible users from the selected Level."""
        if self.level_id:
            if not self.sl_id:
                self.sl_id = self.level_id.sl_id
            if self.level_id.complain_responsible_user_ids:
                self.responsible_user_ids = self.level_id.complain_responsible_user_ids
            else:
                self.responsible_user_ids = False
        else:
            self.room_id = False
            self.responsible_user_ids = False

    # ─────────────────────────────────────────────────────────────────
    # Sequence + Email
    # ─────────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.sl.core.complain') or 'New'
        records = super().create(vals_list)
        records._link_attachments_to_complain()

        for rec in records:
            student_template = self.env.ref(
                'dsl_sl_core_complain.email_template_core_complain_user',
                raise_if_not_found=False,
            )
            if student_template:
                student_template.send_mail(rec.id, force_send=True)

            officer_template = self.env.ref(
                'dsl_sl_core_complain.email_template_core_complain_officer',
                raise_if_not_found=False,
            )
            if officer_template:
                officer_template.send_mail(rec.id, force_send=True)

        return records

    def write(self, vals):
        res = super().write(vals)
        if 'attachment_ids' in vals:
            self._link_attachments_to_complain()
        if 'state' in vals and vals['state'] in ['pending', 'completed']:
            for rec in self:
                template = self.env.ref(
                    'dsl_sl_core_complain.email_template_core_complain_status',
                    raise_if_not_found=False,
                )
                if template:
                    template.send_mail(rec.id, force_send=True)
        return res

    def _link_attachments_to_complain(self):
        """Link many2many_binary attachments to this complaint record so all
        authorized users (not just the uploader or System Admin) can read them."""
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
    def _fix_existing_complain_attachments(self):
        """Idempotent upgrade helper: link existing complaint attachments."""
        complains = self.sudo().search([('attachment_ids', '!=', False)])
        complains._link_attachments_to_complain()

    # ─────────────────────────────────────────────────────────────────
    # Workflow helpers
    # ─────────────────────────────────────────────────────────────────
    def _check_responsible(self):
        self.ensure_one()
        is_manager = self.env.user.has_group('dsl_sl_core_complain.group_core_complain_manager')
        if not is_manager and self.env.user.id not in self.responsible_user_ids.ids:
            raise UserError("Only responsible users or managers can change the status of this complaint.")

    def action_in_progress(self):
        for rec in self:
            rec._check_responsible()
            rec.state = 'in_progress'

    def action_pending(self):
        for rec in self:
            rec._check_responsible()
            rec.state = 'pending'

    def action_complete(self):
        for rec in self:
            rec._check_responsible()
            rec.state = 'completed'
            rec.response_user_id = self.env.user.id
            rec.response_date = fields.Date.today()

    def action_cancel(self):
        for rec in self:
            rec._check_responsible()
            rec.state = 'cancelled'

    def action_reset_new(self):
        for rec in self:
            rec._check_responsible()
            rec.state = 'new'
