# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date, timedelta


class DslSlDiningSession(models.Model):
    _name = 'dsl.sl.dining.session'
    _description = 'Dining Session'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Session Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Dates ──
    from_date = fields.Date(string='From Date', tracking=True)
    to_date = fields.Date(string='To Date', tracking=True)

    # ── Relations ──
    menu_id = fields.Many2one(
        'dsl.sl.dining.menu',
        string='Menu',
        ondelete='restrict',
        tracking=True,
    )
    allow_user_ids = fields.Many2many(
        'res.users',
        'dsl_dining_session_allow_user_rel',
        'session_id', 'user_id',
        string='Allowed Users',
    )
    application_ids = fields.One2many(
        'dsl.sl.dining.registration.line',
        'session_id',
        string='Applications',
    )

    # ── Capacity ──
    capacity = fields.Integer(
        string='Capacity',
        default=0,
        tracking=True,
        help='Maximum registrations allowed. Set to 0 for unlimited.',
    )
    registered_count = fields.Integer(
        string='Registered',
        compute='_compute_registered_count',
        store=True,
    )
    is_full = fields.Boolean(
        string='Is Full',
        compute='_compute_registered_count',
        store=True,
    )
    time_details = fields.Text(string="Time")

    # ── Per-session Cron ──
    cron_id = fields.Many2one(
        'ir.cron',
        string='Cron Job',
        readonly=True,
        copy=False,
        ondelete='set null',
    )

    # ── Next Day Students ──
    next_day_student_ids = fields.Many2many(
        'res.users',
        compute='_compute_next_day_students',
        string='Next Day Students',
        store=False,
    )
    next_day_student_count = fields.Integer(
        string='Next Day Meal Count',
        compute='_compute_next_day_students',
        store=False,
    )
    next_day_date = fields.Date(
        string='Next Day',
        compute='_compute_next_day_students',
        store=False,
    )

    # ── SL Type & Location ──
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        required=True,
        tracking=True,
        ondelete='restrict',
    )
    sl_search_code = fields.Char(related='sl_type_id.search_code', store=False)
    building_id = fields.Many2one('dsl.sl', string='Building', tracking=True)
    level_id = fields.Many2one('dsl.level', string='Level', tracking=True)
    room_id = fields.Many2one('dsl.room', string='Room', tracking=True)
    dining_type_id = fields.Many2one(
        'dsl.sl.dining.type',
        string='Dining Type',
        ondelete='restrict',
        tracking=True,
    )

    # ── Off Days ──
    off_day_ids = fields.Many2many(
        'dsl.sl.dining.weekday',
        'dsl_dining_session_weekday_rel',
        'session_id', 'weekday_id',
        string='Off Days',
        help='Select the weekdays on which this session does not run.',
    )

    # ── Agreement & Subsidy ──
    agreement_type = fields.Selection([
        ('fixed', 'Fixed'),
        ('changeable', 'Changeable'),
    ], string='Agreement Type', default='fixed', tracking=True,
        help='Fixed: use menu meal rate. Changeable: calculate from actual orders.')
    allow_subsidy = fields.Boolean(
        string='Allow Subsidy', default=False, tracking=True)
    subsidy_type = fields.Selection([
        ('monthly', 'Monthly'),
        ('daily', 'Daily'),
    ], string='Subsidy Type', tracking=True)
    subsidy_category = fields.Selection([
        ('fixed', 'Fixed'),
        ('percentage', 'Percentage'),
    ], string='Subsidy Category', tracking=True,
        help='Fixed: deduct a flat amount. Percentage: deduct a % of the meal amount.')
    subsidy_amount = fields.Float(
        string='Subsidy Amount', tracking=True,
        help='Monthly: flat deduction. Daily: deduction per meal day. Used when Subsidy Category is Fixed.')
    subsidy_percentage = fields.Float(
        string='Subsidy Percentage (%)', tracking=True,
        help='Percentage of meal amount to deduct as subsidy. Used when Subsidy Category is Percentage.')

    # ── State ──
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
        ('recommend', 'Recommended'),
        ('approve', 'Approved'),
        ('active', 'Active'),
        ('hold', 'On Hold'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    # ── Multi-Level Approval ──
    s_allocate_approver = fields.Boolean(
        string='Is Approver',
        compute='_compute_is_allocate_approver',
        tracking=True,
    )
    allocate_approve_id = fields.Many2one(
        'multi.approval',
        string='Approve By',
        tracking=True,
        copy=False,
    )
    allocate_approved_date = fields.Datetime(
        string='Approve Date',
        tracking=True,
    )
    allocate_approve_type_id = fields.Many2one(
        'multi.approval.type',
        string='Approve Type',
    )
    allocate_approve_line_ids = fields.One2many(
        related='allocate_approve_id.line_ids',
        string='Approve Lines',
        tracking=True,
    )

    # ── Computed ──
    @api.depends('application_ids', 'application_ids.parent_id.state', 'capacity')
    def _compute_registered_count(self):
        for rec in self:
            count = len(rec.application_ids.filtered(
                lambda l: l.parent_id.state not in ('cancel',)
            ))
            rec.registered_count = count
            rec.is_full = rec.capacity > 0 and count >= rec.capacity

    @api.depends('sl_type_id', 'sl_type_id.responsible_user_ids')
    def _compute_is_allocate_approver(self):
        for rec in self:
            rec.s_allocate_approver = (
                self.env.user in rec.sl_type_id.responsible_user_ids
            )

    @api.depends('application_ids', 'application_ids.parent_id.state')
    def _compute_next_day_students(self):
        """Compute students who will eat tomorrow (registered, no approved meal-off)."""
        tomorrow = date.today() + timedelta(days=1)
        for rec in self:
            rec.next_day_date = tomorrow
            # Registered users for this session
            registered_users = rec.application_ids.filtered(
                lambda l: l.parent_id.state == 'register'
            ).mapped('parent_id.user_id')

            # Users who have approved meal-off for tomorrow
            meal_off_users = self.env['dsl.sl.dining.meal.off'].search([
                ('session_id', '=', rec.id),
                ('date', '=', tomorrow),
                ('state', '=', 'approve'),
            ]).mapped('user_id')

            # Students = registered - meal-off
            eating_users = registered_users - meal_off_users
            rec.next_day_student_ids = eating_users
            rec.next_day_student_count = len(eating_users)

    def _get_off_weekdays(self):
        """Return a frozenset of Python weekday ints (0=Mon … 6=Sun) that are off."""
        self.ensure_one()
        return frozenset(self.off_day_ids.mapped('weekday_no'))

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.session') or 'New')
        return super().create(vals_list)

    # ── State Actions ──
    def action_submit(self):
        for rec in self:
            rec.state = 'submit'

    def action_recommend(self):
        for rec in self:
            if self.env.user not in rec.sl_type_id.responsible_user_ids:
                raise UserError('Only responsible users of the SL Type can recommend this session.')
            rec.state = 'recommend'

    def action_approve(self):
        for rec in self:
            if self.env.user not in rec.sl_type_id.responsible_user_ids:
                raise UserError('Only responsible users of the SL Type can approve this session.')
            rec.write({
                'state': 'approve',
                'allocate_approved_date': fields.Datetime.now(),
            })

    def action_activate(self):
        """Open wizard to set cron first-execution date & time."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Set Cron Execution Time',
            'res_model': 'dsl.sl.dining.session.activate.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_session_id': self.id,
            },
        }

    def action_hold(self):
        """Put session on hold: deactivate cron."""
        for rec in self:
            rec.state = 'hold'
            if rec.cron_id:
                rec.cron_id.sudo().write({'active': False})

    def action_re_activate(self):
        """Re-activate from hold: open wizard to pick new cron execution time."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Set Cron Execution Time',
            'res_model': 'dsl.sl.dining.session.activate.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_session_id': self.id,
            },
        }

    def action_cancel(self):
        for rec in self:
            rec.state = 'cancel'
            # Archive the per-session cron
            if rec.cron_id:
                rec.cron_id.sudo().write({'active': False})

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

    # ── Cron Method (global fallback) ──
    @api.model
    def _cron_create_daily_orders(self):
        """
        Fallback global cron: creates dsl.sl.dining.order for each active session.
        """
        now = fields.Datetime.now()
        today_date = now.date()
        active_sessions = self.search([('state', '=', 'active')])
        Order = self.env['dsl.sl.dining.order']

        for session in active_sessions:
            # Skip if order already exists for today (compare date part only)
            existing = Order.search([
                ('session_id', '=', session.id),
                ('date', '>=', fields.Datetime.to_string(now.replace(hour=0, minute=0, second=0))),
                ('date', '<',  fields.Datetime.to_string(now.replace(hour=23, minute=59, second=59))),
            ], limit=1)
            if existing:
                continue

            Order.create({
                'date': now,
                'session_id': session.id,
                'type_id': session.dining_type_id.id or False,
                'state': 'draft',
            })

    def _create_daily_order_for_session(self):
        """
        Called by per-session cron.
        - Order date  = cron's scheduled execution date (nextcall date).
        - After creating, sets cron nextcall = nextcall + 1 day explicitly.
        """
        Order = self.env['dsl.sl.dining.order']

        for rec in self:
            if rec.state != 'active':
                continue

            # Determine order datetime from cron nextcall
            if rec.cron_id and rec.cron_id.nextcall:
                exec_dt = rec.cron_id.nextcall
            else:
                exec_dt = fields.Datetime.now()

            exec_date = exec_dt.date()

            # Skip if order already exists for this execution datetime (same day)
            existing = Order.search([
                ('session_id', '=', rec.id),
                ('date', '>=', fields.Datetime.to_string(exec_dt.replace(hour=0, minute=0, second=0))),
                ('date', '<',  fields.Datetime.to_string(exec_dt.replace(hour=23, minute=59, second=59))),
            ], limit=1)
            if existing:
                continue

            meal_order = Order.create({
                'date': exec_dt,
                'session_id': rec.id,
                'type_id': rec.dining_type_id.id or False,
                'state': 'draft',
            })

            if meal_order:
                meal_order._onchange_session_id()

            # Explicitly advance nextcall by +1 day
            if rec.cron_id:
                new_nextcall = rec.cron_id.nextcall + timedelta(days=1)
                rec.cron_id.sudo().write({'nextcall': new_nextcall})

    # ── Smart Button: View Cron ──
    def action_view_cron(self):
        """Open this session's per-session cron record."""
        self.ensure_one()
        if not self.cron_id:
            return {}
        return {
            'type': 'ir.actions.act_window',
            'name': 'Session Cron Job',
            'res_model': 'ir.cron',
            'res_id': self.cron_id.id,
            'view_mode': 'form',
            'target': 'new',
        }
