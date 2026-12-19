# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlCoreRequisition(models.Model):
    _name = 'dsl.sl.core.requisition'
    _description = 'Smart Living Core Requisition'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    code = fields.Char(
        string='Code', required=True, copy=False,
        readonly=True, default='New',
    )
    name = fields.Char(string='Requisition Title', required=True, tracking=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Internal Note')
    requisition_date = fields.Date(
        string='Requisition Date',
        default=fields.Date.context_today,
        tracking=True,
    )

    # ── Requested By ──────────────────────────────────────────────────
    user_id = fields.Many2one(
        'res.users', string='Requested By',
        tracking=True,
    )

    # ── Location — set manually (no allocation dependency) ────────────
    sl_id = fields.Many2one('dsl.sl', string='Building', tracking=True)
    level_id = fields.Many2one('dsl.level', string='Level', tracking=True)
    room_id = fields.Many2one('dsl.room', string='Room', tracking=True)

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

    # Responsible Users
    responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_core_requisition_responsible_rel',
        'requisition_id',
        'user_id',
        string='Responsible Users',
        domain="[('share', '=', False)]",
        tracking=True,
    )

    # Lines
    requisition_line_ids = fields.One2many(
        'dsl.sl.core.requisition.line',
        'requisition_id',
        string='Requisition Lines',
    )

    # Response
    response_user_id = fields.Many2one(
        'res.users', string='Response By',
        domain="[('share', '=', False)]", readonly=True, tracking=True,
    )
    response_date = fields.Date(string='Response Date', readonly=True, tracking=True)
    response_note = fields.Text(string='Response Note')

    state = fields.Selection([
        ('new', 'New Request'),
        ('in_progress', 'In Progress'),
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='new', tracking=True)

    # Computed helpers
    can_act = fields.Boolean(compute='_compute_can_act')

    @api.depends('responsible_user_ids')
    def _compute_can_act(self):
        is_manager = self.env.user.has_group(
            'dsl_sl_core_requisition.group_sl_core_requisition_manager'
        )
        for rec in self:
            rec.can_act = is_manager or self.env.user.id in rec.responsible_user_ids.ids

    # ── CRUD ───────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.core.requisition') or 'New'
                )
        records = super().create(vals_list)

        for rec in records:
            # Email to requester
            student_tpl = self.env.ref(
                'dsl_sl_core_requisition.email_template_core_requisition_user',
                raise_if_not_found=False,
            )
            if student_tpl:
                student_tpl.send_mail(rec.id, force_send=True)

            # Email to responsible officers
            officer_tpl = self.env.ref(
                'dsl_sl_core_requisition.email_template_core_requisition_officer',
                raise_if_not_found=False,
            )
            if officer_tpl:
                officer_tpl.send_mail(rec.id, force_send=True)

        return records

    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals and vals['state'] in ['pending', 'completed']:
            for rec in self:
                tpl = self.env.ref(
                    'dsl_sl_core_requisition.email_template_core_requisition_status_user',
                    raise_if_not_found=False,
                )
                if tpl:
                    tpl.send_mail(rec.id, force_send=True)
        return res

    # ── State transitions ──────────────────────────────────────────────
    def _check_responsible(self):
        self.ensure_one()
        is_manager = self.env.user.has_group(
            'dsl_sl_core_requisition.group_sl_core_requisition_manager'
        )
        if not is_manager and self.env.user.id not in self.responsible_user_ids.ids:
            raise UserError(
                "Only responsible users or managers can change the status of this requisition."
            )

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
