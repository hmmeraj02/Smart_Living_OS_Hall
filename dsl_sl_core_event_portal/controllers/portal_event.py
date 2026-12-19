# -*- coding: utf-8 -*-
from odoo import http, fields as odoo_fields
from odoo.http import request
from odoo.exceptions import ValidationError


class EventPortalController(http.Controller):

    # ─────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────

    def _get_portal_partner(self):
        return request.env.user.partner_id

    def _portal_event_domain(self, partner):
        """
        Returns the search domain for events visible to this portal user:
          • stage_id.name == 'Announced' → only announced events are shown
          • event_type == 'public'        → visible to everyone
          • event_type == 'restricted' AND partner in allowed_partner_ids
                                          → visible only to invited users
        Falls back to showing only announced events if event_type field is absent.
        """
        Event = request.env['event.event']
        announced_filter = [('stage_id.name', '=', 'Announced')]

        if 'event_type' not in Event._fields:
            return announced_filter

        return announced_filter + [
            '|',
            ('event_type', '=', 'public'),
            '&',
            ('event_type', '=', 'restricted'),
            ('allowed_partner_ids', 'in', [partner.id]),
        ]

    def _portal_layout_values(self, **extra):
        """Base values passed to every portal template."""
        partner = self._get_portal_partner()
        domain = self._portal_event_domain(partner)
        event_count = request.env['event.event'].sudo().search_count(domain)
        values = {
            'partner': partner,
            'event_count': event_count,
        }
        values.update(extra)
        return values

    def _get_event_or_404(self, event_id):
        """Return the event if the current user has access, else raise 404."""
        partner = self._get_portal_partner()
        domain = self._portal_event_domain(partner) + [('id', '=', event_id)]
        event = request.env['event.event'].sudo().search(domain, limit=1)
        if not event:
            return None
        return event

    # ─────────────────────────────────────────────────────────────────
    # Event List
    # ─────────────────────────────────────────────────────────────────

    @http.route('/my/sl/events', type='http', auth='user', website=True, methods=['GET'])
    def portal_event_list(self, **kw):
        partner = self._get_portal_partner()
        domain = self._portal_event_domain(partner)
        events = request.env['event.event'].sudo().search(
            domain, order='date_begin asc'
        )
        values = self._portal_layout_values(
            events=events,
            page_name='sl_events',
        )
        return request.render('dsl_sl_core_event_portal.portal_event_list', values)

    # ─────────────────────────────────────────────────────────────────
    # Event Detail
    # ─────────────────────────────────────────────────────────────────

    @http.route('/my/sl/events/<int:event_id>', type='http', auth='user', website=True, methods=['GET'])
    def portal_event_detail(self, event_id, **kw):
        event = self._get_event_or_404(event_id)
        if not event:
            return request.not_found()

        partner = self._get_portal_partner()
        my_registration = request.env['event.registration'].sudo().search([
            ('event_id', '=', event_id),
            ('partner_id', '=', partner.id),
            ('state', 'not in', ('cancel',)),
        ], limit=1)

        # Safe-read optional fields
        questions = event.question_ids if 'question_ids' in event._fields else []
        tickets = event.event_ticket_ids if 'event_ticket_ids' in event._fields else []

        values = self._portal_layout_values(
            event=event,
            my_registration=my_registration,
            questions=questions,
            tickets=tickets,
            page_name='sl_events',
            registered=kw.get('registered') == '1',
            cancelled=kw.get('cancelled') == '1',
            cancel_blocked=kw.get('cancel_blocked') == '1',
            error_fields=[],
            form_data={},
            registration_error=False,
        )
        return request.render('dsl_sl_core_event_portal.portal_event_detail', values)

    # ─────────────────────────────────────────────────────────────────
    # Register (POST)
    # ─────────────────────────────────────────────────────────────────

    @http.route('/my/sl/events/<int:event_id>/register', type='http', auth='user', website=True, methods=['POST'])
    def portal_event_register(self, event_id, **kw):
        event = self._get_event_or_404(event_id)
        if not event:
            return request.not_found()

        partner = self._get_portal_partner()

        # ── Guard: already registered → skip silently ─────────────────
        existing = request.env['event.registration'].sudo().search([
            ('event_id', '=', event_id),
            ('partner_id', '=', partner.id),
            ('state', 'not in', ('cancel',)),
        ], limit=1)
        if existing:
            return request.redirect(f'/my/sl/events/{event_id}?registered=1')

        questions = event.question_ids if 'question_ids' in event._fields else []
        tickets = event.event_ticket_ids if 'event_ticket_ids' in event._fields else []

        # ── Validate questions ────────────────────────────────────────
        error_fields = []
        answer_data = {}
        for question in questions:
            key = f'question_{question.id}'
            val = kw.get(key, '').strip()
            if question.is_mandatory_answer and not val:
                error_fields.append(question.id)
            answer_data[question.id] = val

        if error_fields:
            my_registration = request.env['event.registration'].sudo().search([
                ('event_id', '=', event_id),
                ('partner_id', '=', partner.id),
                ('state', 'not in', ('cancel',)),
            ], limit=1)
            values = self._portal_layout_values(
                event=event,
                my_registration=my_registration,
                questions=questions,
                tickets=tickets,
                error_fields=error_fields,
                form_data=kw,
                registration_error=False,
                page_name='sl_events',
                registered=False,
                cancelled=False,
                cancel_blocked=False,
            )
            return request.render('dsl_sl_core_event_portal.portal_event_detail', values)

        # ── Validate ticket ───────────────────────────────────────────
        ticket_id = int(kw.get('ticket_id', 0) or 0)
        ticket = False
        if ticket_id and tickets:
            ticket = request.env['event.event.ticket'].sudo().browse(ticket_id)
            if not ticket.exists() or ticket.event_id.id != event_id:
                ticket = False
        # Require ticket selection when tickets exist
        if tickets and not ticket:
            my_registration = request.env['event.registration'].sudo().search([
                ('event_id', '=', event_id),
                ('partner_id', '=', partner.id),
                ('state', 'not in', ('cancel',)),
            ], limit=1)
            values = self._portal_layout_values(
                event=event,
                my_registration=my_registration,
                questions=questions,
                tickets=tickets,
                error_fields=[],
                form_data=kw,
                registration_error='Please select a ticket to continue.',
                page_name='sl_events',
                registered=False,
                cancelled=False,
                cancel_blocked=False,
            )
            return request.render('dsl_sl_core_event_portal.portal_event_detail', values)

        # ── Create registration ───────────────────────────────────────
        reg_vals = {
            'event_id': event.id,
            'partner_id': partner.id,
            'name': partner.name,
            'email': partner.email or '',
            'phone': partner.phone or '',
        }
        if ticket:
            reg_vals['event_ticket_id'] = ticket.id

        try:
            registration = request.env['event.registration'].sudo().create(reg_vals)
        except ValidationError as e:
            my_registration = request.env['event.registration'].sudo().search([
                ('event_id', '=', event_id),
                ('partner_id', '=', partner.id),
                ('state', 'not in', ('cancel',)),
            ], limit=1)
            values = self._portal_layout_values(
                event=event,
                my_registration=my_registration,
                questions=questions,
                tickets=tickets,
                error_fields=[],
                form_data=kw,
                registration_error=str(e.args[0] if e.args else e),
                page_name='sl_events',
                registered=False,
                cancelled=False,
                cancel_blocked=False,
            )
            return request.render('dsl_sl_core_event_portal.portal_event_detail', values)

        # ── Save question answers ─────────────────────────────────────
        AnswerModel = request.env.get('event.registration.answer')
        if AnswerModel is not None:
            for q_id, answer_val in answer_data.items():
                if not answer_val:
                    continue
                try:
                    AnswerModel.sudo().create({
                        'registration_id': registration.id,
                        'question_id': q_id,
                        'value_answer': answer_val,
                    })
                except Exception:
                    pass  # Non-critical — continue even if answer save fails

        # ── Redirect ──────────────────────────────────────────────────
        if registration.sl_invoice_id:
            return request.redirect(f'/my/invoices/{registration.sl_invoice_id.id}')

        return request.redirect(f'/my/sl/events/{event_id}?registered=1')

    # ─────────────────────────────────────────────────────────────────
    # Cancel Registration (POST)
    # ─────────────────────────────────────────────────────────────────

    @http.route('/my/sl/events/registration/<int:reg_id>/cancel',
                type='http', auth='user', website=True, methods=['POST'])
    def portal_registration_cancel(self, reg_id, **kw):
        partner = self._get_portal_partner()
        registration = request.env['event.registration'].sudo().search([
            ('id', '=', reg_id),
            ('partner_id', '=', partner.id),
            ('state', 'not in', ('cancel',)),
        ], limit=1)

        if not registration:
            return request.not_found()

        event = registration.event_id

        # Check cancellation policy
        if not event.is_cancel_allowed or not event.sl_cancel_open:
            return request.redirect(f'/my/sl/events/{event.id}?cancel_blocked=1')

        registration.action_cancel()
        return request.redirect(f'/my/sl/events/{event.id}?cancelled=1')
