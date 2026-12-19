# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date, timedelta


class DslSlDiningGuestMeal(models.Model):
    _name = 'dsl.sl.dining.guest.meal'
    _description = 'Dining Guest Meal'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── User ──
    user_id = fields.Many2one(
        'res.users',
        string='User',
        required=True,
        tracking=True,
        domain=[('share', '=', False)],
    )
    application_id = fields.Many2one(
        'dsl.sl.dining.registration',
        string='Registration',
        tracking=True,
    )
    type_id = fields.Many2one(
        'dsl.sl.dining.type',
        string='Dining Type',
        tracking=True,
        ondelete='set null',
    )
    session_id = fields.Many2one(
        'dsl.sl.dining.session',
        string='Session',
        tracking=True,
    )
    date = fields.Date(
        string='Meal Date',
        required=True,
        default=lambda self: date.today() + timedelta(days=1),
        tracking=True,
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
        ('approve', 'Approved'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    # ── Guest Lines ──
    line_ids = fields.One2many(
        'dsl.sl.dining.guest.meal.line',
        'parent_id',
        string='Guests',
    )
    no_of_guest = fields.Integer(
        string='No. of Guests',
        compute='_compute_no_of_guest',
        store=True,
        tracking=True,
    )

    # ── Computed ──
    @api.depends('line_ids')
    def _compute_no_of_guest(self):
        for rec in self:
            rec.no_of_guest = len(rec.line_ids)

    # ── Onchange ──
    @api.onchange('user_id')
    def _onchange_user_id(self):
        """Auto-fill application, type and session from user's active registration."""
        if self.user_id:
            reg = self.env['dsl.sl.dining.registration'].search([
                ('user_id', '=', self.user_id.id),
                ('state', '=', 'register'),
            ], limit=1)
            if reg:
                self.application_id = reg
                if reg.line_ids:
                    first_line = reg.line_ids[0]
                    self.session_id = first_line.session_id
                    self.type_id = first_line.session_id.dining_type_id or False
                else:
                    self.type_id = False
                    self.session_id = False
            else:
                self.application_id = False
                self.type_id = False
                self.session_id = False
        else:
            self.application_id = False
            self.type_id = False
            self.session_id = False

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.guest.meal') or 'New')
        return super().create(vals_list)

    # ── State Actions ──
    def action_submit(self):
        for rec in self:
            rec.state = 'submit'

    def action_approve(self):
        for rec in self:
            rec.state = 'approve'

    def action_cancel(self):
        for rec in self:
            rec.state = 'cancel'

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'
