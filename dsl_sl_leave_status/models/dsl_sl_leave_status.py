# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class DslSlLeaveStatus(models.Model):
    _name = 'dsl.sl.leave.status'
    _description = 'Student Leave Status'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True,
    )
    student_id = fields.Many2one(
        'dsl.student',
        string='Student',
        required=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        related='student_id.partner_id',
        store=True,
        index=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Reported By',
        default=lambda self: self.env.user,
        tracking=True,
    )
    sl_id = fields.Many2one(
        'dsl.sl',
        string='Hall / Smart Living',
        tracking=True,
    )
    room_id = fields.Many2one(
        'dsl.room',
        string='Room',
        tracking=True,
    )

    # ── Leave Schedule (AM / PM Time Format) ──────────────────────
    departure_date = fields.Date(
        string='Departure Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    departure_time = fields.Char(
        string='Departure Time (AM/PM)',
        required=True,
        default='10:00 AM',
        help='Departure time in 12-hour AM/PM format (e.g., 10:00 AM)',
        tracking=True,
    )
    arrival_date = fields.Date(
        string='Expected Return Date',
        required=True,
        tracking=True,
    )
    arrival_time = fields.Char(
        string='Expected Return Time (AM/PM)',
        required=True,
        default='06:00 PM',
        help='Expected arrival/return time in 12-hour AM/PM format (e.g., 06:00 PM)',
        tracking=True,
    )

    # ── Travel Details ─────────────────────────────────────────────
    purpose = fields.Text(
        string='Purpose of Leave',
        required=True,
        tracking=True,
        help='Reason for leaving the hall (e.g. Visiting hometown, Family event, Medical, Vacation)',
    )
    destination = fields.Char(
        string='Destination / Hometown',
        tracking=True,
        help='Where the student is traveling to (e.g. Chattogram, Sylhet, Home)',
    )
    emergency_contact = fields.Char(
        string='Emergency Contact Phone',
        tracking=True,
        help='Contact phone number during the leave period',
    )

    # ── State Machine ──────────────────────────────────────────────
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('departed', 'Away / Departed'),
        ('returned', 'Returned'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='submitted', tracking=True, copy=False, index=True)

    note = fields.Text(string='Internal Notes / Remarks')
    actual_departure_date = fields.Date(string='Actual Departure Date')
    actual_return_date = fields.Date(string='Actual Return Date')

    # ── Constraints & Computations ─────────────────────────────────
    @api.onchange('student_id')
    def _onchange_student_id(self):
        """Auto-populate hall and room from active allocation request."""
        if self.student_id:
            try:
                alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                    ('student_id', '=', self.student_id.id),
                    ('state', '=', 'provost_approved'),
                ], limit=1, order='id desc')
                if alloc:
                    self.sl_id = alloc.sl_id.id if alloc.sl_id else False
                    self.room_id = alloc.room_id.id if alloc.room_id else False
            except Exception:
                pass

    @api.constrains('departure_date', 'arrival_date')
    def _check_dates(self):
        for rec in self:
            if rec.departure_date and rec.arrival_date and rec.arrival_date < rec.departure_date:
                raise ValidationError(_("Expected Return Date cannot be earlier than Departure Date."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.sl.leave.status') or 'New'
            # If student is provided but sl_id/room_id is not, auto-detect from active allocation
            if vals.get('student_id') and (not vals.get('sl_id') or not vals.get('room_id')):
                try:
                    alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                        ('student_id', '=', vals['student_id']),
                        ('state', '=', 'provost_approved'),
                    ], limit=1, order='id desc')
                    if alloc:
                        if not vals.get('sl_id') and alloc.sl_id:
                            vals['sl_id'] = alloc.sl_id.id
                        if not vals.get('room_id') and alloc.room_id:
                            vals['room_id'] = alloc.room_id.id
                except Exception:
                    pass
        return super().create(vals_list)

    # ── Actions ────────────────────────────────────────────────────
    def action_submit(self):
        self.write({'state': 'submitted'})

    def action_approve(self):
        self.write({'state': 'approved'})

    def action_depart(self):
        self.write({
            'state': 'departed',
            'actual_departure_date': fields.Date.context_today(self),
        })

    def action_return(self):
        self.write({
            'state': 'returned',
            'actual_return_date': fields.Date.context_today(self),
        })

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

