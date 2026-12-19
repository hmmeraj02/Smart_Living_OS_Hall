# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class EventEvent(models.Model):
    _inherit = 'event.event'

    event_type = fields.Selection([
        ('public', 'Public'),
        ('restricted', 'Restricted')],
        string="Event Type",
        default="public"
    )

    # ── SL Type (M2O) ───────────────────────────────────────────────
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        ondelete='set null',
        tracking=True,
        help='Smart Living type this event belongs to (e.g. Hall, Residence).',
    )

    # ── Venue room (M2O) ─────────────────────────────────────────────
    sl_venue_id = fields.Many2one(
        'dsl.room',
        string='Venue Room',
        ondelete='set null',
        help='Main room / venue where this event will take place.',
    )

    # ── Portal description ────────────────────────────────────────────
    sl_portal_description = fields.Html(
        string='Portal Description',
        sanitize=True,
        help='Detailed description shown to students in the Smart Living portal.',
    )

    # ── Cancellation policy ───────────────────────────────────────────
    is_cancel_allowed = fields.Boolean(
        string='Allow Cancellation',
        default=False,
        help='If enabled, registered students may cancel from the portal up to the deadline.',
    )
    cancel_deadline = fields.Date(
        string='Cancellation Deadline',
        help='Last date on which a student can cancel their registration from the portal. '
             'Leave empty to allow cancellation at any time (when Allow Cancellation is on).',
    )
    sl_cancel_open = fields.Boolean(
        string='Cancellation Open',
        compute='_compute_sl_cancel_open',
        help='True when cancellation is currently allowed (enabled + deadline not passed).',
    )

    # ── Allowed users (restricted registration) ────────────────────────
    allowed_partner_ids = fields.Many2many(
        'res.partner',
        'event_sl_allowed_partner_rel',
        'event_id',
        'partner_id',
        string='Allowed Users',
        help='If any users are listed here, only they may register for this event. '
             'Leave empty to allow all users to register.',
    )
    is_restricted = fields.Boolean(
        string='Restricted Registration',
        compute='_compute_is_restricted',
        store=True,
        help='True when registration is limited to specific users.',
    )

    @api.depends('allowed_partner_ids')
    def _compute_is_restricted(self):
        for ev in self:
            ev.is_restricted = bool(ev.allowed_partner_ids)

    def _check_sl_registration_allowed(self, partner):
        """
        Return True if the given partner is allowed to register.
        When allowed_partner_ids is empty, everyone is allowed.
        """
        if not self.allowed_partner_ids:
            return True
        return partner in self.allowed_partner_ids

    # ── Guest policy ──────────────────────────────────────────────
    is_allow_guest = fields.Boolean(
        string='Allow Guests',
        default=False,
        help='If enabled, each registrant may bring additional guests up to the limit below.',
    )
    guest_capacity = fields.Integer(
        string='Max Guests per Registration',
        default=1,
        help='Maximum number of guests a single registrant may add.',
    )

    @api.depends('is_cancel_allowed', 'cancel_deadline')
    def _compute_sl_cancel_open(self):
        today = fields.Date.today()
        for ev in self:
            if not ev.is_cancel_allowed:
                ev.sl_cancel_open = False
            elif ev.cancel_deadline:
                ev.sl_cancel_open = today <= ev.cancel_deadline
            else:
                ev.sl_cancel_open = True  # allowed, no deadline set

    # ── Invite button ─────────────────────────────────────────────────
    def action_invite_contacts(self):
        """Open a mass mailing form pre-configured to invite contacts to this event.
        Mirrors mass_mailing_event.action_invite_contacts; defined here so the
        button passes view validation even when mass_mailing_event loads after
        this module.
        """
        self.ensure_one()
        return {
            'name': 'Mass Mail Invitation',
            'type': 'ir.actions.act_window',
            'res_model': 'mailing.mailing',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_mailing_model_id': self.env.ref('base.model_res_partner').id,
                'default_subject': f'Event: {self.name}',
            },
        }

    # ── Attendees smart button ──────────────────────────────────────
    def action_view_sl_registrations(self):
        """Open the event.registration list filtered to this event."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Attendees',
            'res_model': 'event.registration',
            'view_mode': 'list,form',
            'domain': [('event_id', '=', self.id)],
            'context': {'default_event_id': self.id},
            'target': 'current',
        }

    # ── Prevent website publication for SL events ─────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        has_wp = 'website_published' in self._fields
        for vals in vals_list:
            if vals.get('sl_type_id') and has_wp:
                vals['website_published'] = False
        return super().create(vals_list)

    def write(self, vals):
        has_wp = 'website_published' in self._fields
        if vals.get('sl_type_id') and has_wp:
            vals['website_published'] = False
        res = super().write(vals)
        if has_wp and vals.get('website_published'):
            sl_events = self.filtered(lambda e: e.sl_type_id)
            if sl_events:
                super(EventEvent, sl_events).write({'website_published': False})
        return res
