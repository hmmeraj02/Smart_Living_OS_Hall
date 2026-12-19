# -*- coding: utf-8 -*-
from odoo import models, fields, api


class EventEvent(models.Model):
    _inherit = 'event.event'

    # ── Default SL Type to SH when context flag is set ────────────────
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('default_sl_type_search_code') == 'SH':
            if 'sl_type_id' in fields_list and not res.get('sl_type_id'):
                sh_type = self.env['dsl.sl.type'].search(
                    [('search_code', '=', 'SH')], limit=1
                )
                if sh_type:
                    res['sl_type_id'] = sh_type.id
        return res

    # ── Hall-specific computed: can current portal student register? ───
    sh_student_can_register = fields.Boolean(
        string='Student Can Register (Hall)',
        compute='_compute_sh_student_can_register',
    )

    def _compute_sh_student_can_register(self):
        """
        True when:
        - logged-in user is a portal student
        - student has a provost-approved Hall allocation
        - they have NOT already registered for this event (non-cancelled)
        - event is not sold out
        """
        uid = self.env.user.id
        partner = self.env.user.partner_id

        student = self.env['dsl.student'].sudo().search([
            '|',
            ('user_id', '=', uid),
            ('partner_id', '=', partner.id),
        ], limit=1)

        active_alloc = False
        if student:
            active_alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                ('student_id', '=', student.id),
                ('state', '=', 'provost_approved'),
                ('sl_id.sl_type_id.search_code', '=', 'SH'),
            ], limit=1)

        for event in self:
            if not active_alloc or not event.sl_type_id or \
                    event.sl_type_id.search_code != 'SH':
                event.sh_student_can_register = False
                continue
            already_registered = self.env['event.registration'].sudo().search_count([
                ('event_id', '=', event.id),
                ('partner_id', '=', partner.id),
                ('state', '!=', 'cancel'),
            ])
            sold_out = event.seats_limited and event.seats_available <= 0
            event.sh_student_can_register = (
                already_registered == 0 and not sold_out
            )

    # ── Attendees button — opens Hall registration views ──────────────
    def action_view_hall_registrations(self):
        """Open event.registration list/form using Hall-specific views,
        filtered to this event. Called from the Attendees smart button
        in the Hall event form."""
        self.ensure_one()
        list_view = self.env.ref(
            'dsl_sl_core_event_hall.view_event_registration_hall_list'
        )
        form_view = self.env.ref(
            'dsl_sl_core_event_hall.view_event_registration_hall_form'
        )
        return {
            'type': 'ir.actions.act_window',
            'name': 'Hall Registrations',
            'res_model': 'event.registration',
            'view_mode': 'list,form',
            'domain': [('event_id', '=', self.id)],
            'context': {
                'default_event_id': self.id,
            },
            'views': [
                (list_view.id, 'list'),
                (form_view.id, 'form'),
            ],
            'target': 'current',
        }
