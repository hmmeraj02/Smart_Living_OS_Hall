# -*- coding: utf-8 -*-
import base64
from datetime import date, timedelta
from odoo import http, fields as odoo_fields
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController


class DiningPortalController(SlCorePortalController):

    # ─── Helpers ────────────────────────────────────────────────────

    def _get_dining_registration(self):
        """Return the current user's active (non-cancelled) registration."""
        return request.env['dsl.sl.dining.registration'].sudo().search([
            ('user_id', '=', request.env.user.id),
            ('state', '!=', 'cancel'),
        ], limit=1)

    def _get_open_sessions(self):
        """Sessions that are active, portal-open, and available for registration."""
        return request.env['dsl.sl.dining.session'].sudo().search([
            ('state', '=', 'active'),
            ('portal_open', '=', True),
        ], order='from_date')

    def _get_active_hall_allocation(self):
        """Retrieve active provost-approved hall allocation for current user/student."""
        domain = [('state', '=', 'provost_approved')]
        student = False
        if 'dsl.student' in request.env:
            student = request.env['dsl.student'].sudo().search([
                '|', ('partner_id', '=', request.env.user.partner_id.id),
                     ('user_id', '=', request.env.user.id)
            ], limit=1)
        if student:
            domain.append(('student_id', '=', student.id))
        else:
            domain.append(('user_id', '=', request.env.user.id))

        if 'dsl.sl.allocation.request' in request.env:
            return request.env['dsl.sl.allocation.request'].sudo().search(domain, order='id desc', limit=1)
        return False

    def _get_user_sl_type(self):
        """Derive the SL type from the user's active hall allocation."""
        alloc = self._get_active_hall_allocation()
        if alloc and alloc.sl_id and alloc.sl_id.sl_type_id:
            return alloc.sl_id.sl_type_id
        room = request.env['dsl.room'].sudo().search([
            ('allocated_user_ids', 'in', [request.env.user.id])
        ], limit=1)
        if room and room.sl_id and room.sl_id.sl_type_id:
            return room.sl_id.sl_type_id
        return request.env['dsl.sl.type'].sudo().browse()

    # ─── Dining Registration ─────────────────────────────────────────

    @http.route('/my/dining', type='http', auth='user', website=True)
    def dining_home(self, **kwargs):
        """Show registration details if registered, else show registration form (if allocated) or allocation warning."""
        registration = self._get_dining_registration()
        partner = request.env.user.partner_id
        alloc = self._get_active_hall_allocation()
        has_hall_alloc = bool(alloc)

        if registration:
            # Compute sessions the user has NOT yet registered for
            registered_session_ids = registration.line_ids.mapped('session_id').ids
            all_open = self._get_open_sessions()
            available_sessions = all_open.filtered(
                lambda s: s.id not in registered_session_ids
            )
            # Invoice summary
            invoices = registration.move_ids.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state == 'posted'
            )
            invoice_total   = sum(invoices.mapped('amount_total'))
            invoice_paid    = sum(
                inv.amount_total for inv in invoices
                if inv.payment_state in ('paid', 'in_payment')
            )
            invoice_due     = sum(invoices.mapped('amount_residual'))
            invoice_ids     = invoices.ids

            return request.render('dsl_sl_dining_portal.portal_dining_registration_detail', {
                'registration':       registration,
                'available_sessions': available_sessions,
                'partner':            partner,
                'page_name':          'dining_registration',
                'error':              kwargs.get('error', ''),
                'has_invoices':       bool(invoices),
                'invoice_total':      invoice_total,
                'invoice_paid':       invoice_paid,
                'invoice_due':        invoice_due,
                'invoice_ids':        invoice_ids,
                'has_hall_alloc':     has_hall_alloc,
                'alloc':              alloc,
            })

        # Not registered → show registration form (or locked warning if no allocation)
        sessions = self._get_open_sessions()
        sl_type = self._get_user_sl_type()
        return request.render('dsl_sl_dining_portal.portal_dining_registration_form', {
            'sessions':       sessions,
            'sl_type':        sl_type,
            'partner':        partner,
            'mobile':         partner.mobile or partner.phone or '',
            'email':          partner.email or '',
            'page_name':      'dining_registration',
            'error':          kwargs.get('error', ''),
            'has_hall_alloc': has_hall_alloc,
            'alloc':          alloc,
        })

    @http.route('/my/dining/register', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def dining_register_submit(self, **post):
        """Handle registration form submission — create new or add sessions to existing."""
        user = request.env.user
        partner = user.partner_id
        alloc = self._get_active_hall_allocation()
        if not alloc:
            return request.redirect('/my/dining?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+register+for+dining.')

        existing = self._get_dining_registration()

        session_ids = request.httprequest.form.getlist('session_ids')
        if not session_ids:
            return request.redirect('/my/dining?error=Please+select+at+least+one+session.')

        # Build lines — skip already registered, block full sessions
        registered_ids = existing.line_ids.mapped('session_id').ids if existing else []
        lines = []
        full_sessions = []
        for sid in session_ids:
            sid_int = int(sid)
            if sid_int in registered_ids:
                continue  # already registered, skip silently
            session = request.env['dsl.sl.dining.session'].sudo().browse(sid_int)
            if not session.exists():
                continue
            # Capacity check
            if session.capacity > 0 and session.registered_count >= session.capacity:
                full_sessions.append(session.name)
                continue
            lines.append((0, 0, {
                'session_id': session.id,
                'type_id': session.dining_type_id.id if session.dining_type_id else False,
                'amount': 0.0,
            }))

        if full_sessions:
            names = ', '.join(full_sessions)
            return request.redirect(
                f'/my/dining?error=The+following+sessions+are+full:+{names.replace(" ", "+")}'
            )

        if existing:
            # Add new session lines to existing registration
            if lines:
                existing.sudo().write({'line_ids': lines})
            return request.redirect('/my/dining')

        # New registration
        sl_type_id = int(post.get('sl_type_id') or (alloc.sl_id.sl_type_id.id if alloc.sl_id and alloc.sl_id.sl_type_id else 0))
        mobile = post.get('mobile', '').strip()
        email = post.get('email', '').strip()
        nid_no = post.get('nid_no', '').strip()
        nid_file_raw = request.httprequest.files.get('nid_file')

        if not sl_type_id:
            return request.redirect('/my/dining?error=SL+Type+is+required.')

        nid_file_data = False
        if nid_file_raw and nid_file_raw.filename:
            nid_file_data = base64.b64encode(nid_file_raw.read())

        vals = {
            'user_id': user.id,
            'sl_type_id': sl_type_id,
            'mobile': mobile,
            'email': email,
            'nid_no': nid_no,
            'registration_type': 'online',
            'line_ids': lines,
        }
        if nid_file_data:
            vals['nid_file'] = nid_file_data

        request.env['dsl.sl.dining.registration'].sudo().create(vals)
        return request.redirect('/my/dining')

    # ─── Guest Meal ──────────────────────────────────────────────────

    @http.route('/my/dining/guest-meal', type='http', auth='user', website=True)
    def guest_meal_home(self, **kwargs):
        registration = self._get_dining_registration()
        if not registration or registration.state not in ('register',):
            return request.redirect('/my/dining?error=Please+complete+and+confirm+your+dining+registration+first+to+request+Guest+Meals.')

        history = request.env['dsl.sl.dining.guest.meal'].sudo().search([
            ('user_id', '=', request.env.user.id),
        ], order='id desc')

        return request.render('dsl_sl_dining_portal.portal_dining_guest_meal', {
            'registration': registration,
            'reg_lines': registration.line_ids,
            'history': history,
            'partner': request.env.user.partner_id,
            'page_name': 'dining_guest_meal',
            'tomorrow': date.today() + timedelta(days=1),
            'error': kwargs.get('error', ''),
        })

    @http.route('/my/dining/guest-meal/submit', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def guest_meal_submit(self, **post):
        registration = self._get_dining_registration()
        if not registration or registration.state != 'register':
            return request.redirect('/my/dining')

        meal_date = post.get('date')
        guest_names = request.httprequest.form.getlist('guest_name')
        guest_mobiles = request.httprequest.form.getlist('guest_mobile')
        session_id = int(post.get('session_id') or 0)

        if not meal_date or not guest_names:
            return request.redirect('/my/dining/guest-meal?error=Please+fill+all+required+fields.')

        # Derive type_id from the selected registration line
        type_id = False
        selected_session_id = False
        if session_id:
            line = registration.line_ids.filtered(lambda l: l.session_id.id == session_id)
            if line:
                selected_session_id = line[0].session_id.id
                type_id = line[0].type_id.id if line[0].type_id else False
        elif registration.line_ids:
            selected_session_id = registration.line_ids[0].session_id.id
            type_id = registration.line_ids[0].type_id.id if registration.line_ids[0].type_id else False

        lines = [(0, 0, {'name': n, 'mobile': m})
                 for n, m in zip(guest_names, guest_mobiles) if n.strip()]

        request.env['dsl.sl.dining.guest.meal'].sudo().create({
            'user_id': request.env.user.id,
            'application_id': registration.id,
            'type_id': type_id,
            'session_id': selected_session_id,
            'date': meal_date,
            'line_ids': lines,
        })
        return request.redirect('/my/dining/guest-meal')

    # ─── Meal Off ────────────────────────────────────────────────────

    @http.route('/my/dining/meal-off', type='http', auth='user', website=True)
    def meal_off_home(self, **kwargs):
        registration = self._get_dining_registration()
        if not registration or registration.state not in ('register',):
            return request.redirect('/my/dining?error=Please+complete+and+confirm+your+dining+registration+first+to+request+Meal+Off.')

        history = request.env['dsl.sl.dining.meal.off'].sudo().search([
            ('user_id', '=', request.env.user.id),
        ], order='id desc')

        return request.render('dsl_sl_dining_portal.portal_dining_meal_off', {
            'registration': registration,
            'reg_lines': registration.line_ids,
            'history': history,
            'partner': request.env.user.partner_id,
            'page_name': 'dining_meal_off',
            'tomorrow': date.today() + timedelta(days=1),
            'error': kwargs.get('error', ''),
        })

    @http.route('/my/dining/meal-off/submit', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def meal_off_submit(self, **post):
        registration = self._get_dining_registration()
        if not registration or registration.state != 'register':
            return request.redirect('/my/dining')

        meal_date = post.get('date')
        session_id = int(post.get('session_id') or 0)
        if not meal_date:
            return request.redirect('/my/dining/meal-off?error=Date+is+required.')

        # Derive type_id from the selected registration line
        type_id = False
        selected_session_id = False
        if session_id:
            line = registration.line_ids.filtered(lambda l: l.session_id.id == session_id)
            if line:
                selected_session_id = line[0].session_id.id
                type_id = line[0].type_id.id if line[0].type_id else False
        elif registration.line_ids:
            selected_session_id = registration.line_ids[0].session_id.id
            type_id = registration.line_ids[0].type_id.id if registration.line_ids[0].type_id else False

        request.env['dsl.sl.dining.meal.off'].sudo().create({
            'user_id': request.env.user.id,
            'application_id': registration.id,
            'type_id': type_id,
            'session_id': selected_session_id,
            'date': meal_date,
        })
        return request.redirect('/my/dining/meal-off')

    # ─── Portal Cancellation ─────────────────────────────────────────

    @http.route('/my/dining/cancel-line', type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def dining_cancel_line(self, **post):
        """Portal: mark a single session line as cancelled."""
        registration = self._get_dining_registration()
        if not registration or registration.state not in ('register',):
            return request.redirect('/my/dining')

        line_id = int(post.get('line_id') or 0)
        if line_id:
            line = request.env['dsl.sl.dining.registration.line'].sudo().browse(line_id)
            if line.exists() and line.parent_id.id == registration.id:
                line.sudo().write({'is_cancelled': True})

        return request.redirect('/my/dining')

    @http.route('/my/dining/cancel-registration', type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def dining_cancel_registration(self, **post):
        """Portal: request full registration cancellation (requires admin approval)."""
        registration = self._get_dining_registration()
        if not registration or registration.state != 'register':
            return request.redirect('/my/dining')

        registration.sudo().action_cancel_request()
        return request.redirect('/my/dining')
