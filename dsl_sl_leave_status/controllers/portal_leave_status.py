# -*- coding: utf-8 -*-
from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
import logging

_logger = logging.getLogger(__name__)


class StudentLeaveStatusPortal(CustomerPortal):

    def _get_student(self):
        partner = request.env.user.partner_id
        if not partner:
            return False
        return request.env['dsl.student'].sudo().search([
            ('partner_id', '=', partner.id)
        ], limit=1)

    def _get_active_allocation(self, student=None):
        if not student:
            student = self._get_student()
        domain = [('state', '=', 'provost_approved')]
        if student:
            domain.append(('student_id', '=', student.id))
        else:
            domain.append(('user_id', '=', request.env.user.id))
        try:
            if 'dsl.sl.allocation.request' in request.env:
                return request.env['dsl.sl.allocation.request'].sudo().search(domain, limit=1, order='id desc')
        except Exception:
            return False
        return False

    def _format_time_ampm(self, time_str, hour_val=None, min_val=None, ampm_val=None):
        """Format and normalize time into standard 12-hour AM/PM format (e.g. 10:00 AM)."""
        if hour_val and min_val and ampm_val:
            h = str(hour_val).strip().zfill(2)
            m = str(min_val).strip().zfill(2)
            ap = str(ampm_val).strip().upper()
            return f"{h}:{m} {ap}"
        if time_str:
            t = time_str.strip().upper()
            # If already has AM/PM
            if 'AM' in t or 'PM' in t:
                return t
            # If in 24h format HH:MM
            parts = t.split(':')
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                h = int(parts[0])
                m = int(parts[1])
                ap = 'AM' if h < 12 else 'PM'
                h12 = h % 12
                if h12 == 0:
                    h12 = 12
                return f"{str(h12).zfill(2)}:{str(m).zfill(2)} {ap}"
            return t
        return "10:00 AM"

    # ── 1. Leave Status List ─────────────────────────────────────────
    @http.route(['/my/leaves', '/my/leaves/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_leaves(self, page=1, filterby=None, msg=None, **kw):
        partner = request.env.user.partner_id
        student = self._get_student()
        alloc = self._get_active_allocation(student)

        domain = [('partner_id', '=', partner.id)]
        all_leaves = request.env['dsl.sl.leave.status'].sudo().search(domain, order='departure_date desc, id desc')

        # Filter
        filter_val = kw.get('filter') or filterby or 'all'
        if filter_val == 'away':
            leaves = all_leaves.filtered(lambda l: l.state in ('submitted', 'approved', 'departed'))
        elif filter_val == 'returned':
            leaves = all_leaves.filtered(lambda l: l.state == 'returned')
        else:
            filter_val = 'all'
            leaves = all_leaves

        count_all = len(all_leaves)
        count_away = len(all_leaves.filtered(lambda l: l.state in ('submitted', 'approved', 'departed')))
        count_returned = len(all_leaves.filtered(lambda l: l.state == 'returned'))

        values = {
            'partner': partner,
            'student': student,
            'alloc': alloc,
            'has_hall_alloc': bool(alloc),
            'leaves': leaves,
            'count_all': count_all,
            'count_away': count_away,
            'count_returned': count_returned,
            'current_filter': filter_val,
            'page_name': 'sl_leave_status',
            'msg': msg or kw.get('msg'),
            'error': kw.get('error', ''),
        }
        return request.render('dsl_sl_leave_status.portal_my_leaves', values)

    # ── 2. Report New Leave Form ────────────────────────────────────
    @http.route(['/my/leave/new'], type='http', auth='user', website=True)
    def portal_leave_new(self, error=None, **kw):
        partner = request.env.user.partner_id
        student = self._get_student()
        alloc = self._get_active_allocation(student)
        if not alloc:
            return request.redirect('/my/leaves?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+leave+or+out-pass+request.')

        values = {
            'partner': partner,
            'student': student,
            'alloc': alloc,
            'has_hall_alloc': True,
            'page_name': 'sl_leave_status',
            'error': error or kw.get('error'),
        }
        return request.render('dsl_sl_leave_status.portal_leave_new', values)

    # ── 3. Submit New Leave Action ──────────────────────────────────
    @http.route(['/my/leave/new/submit'], type='http', auth='user', methods=['POST'], website=True, csrf=True)
    def portal_leave_new_submit(self, **post):
        partner = request.env.user.partner_id
        student = self._get_student()
        alloc = self._get_active_allocation(student)

        if not alloc:
            return request.redirect('/my/leaves?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+leave+or+out-pass+request.')

        if not student:
            return request.redirect('/my/leaves?error=No+student+profile+found+for+your+account.')

        departure_date = post.get('departure_date')
        arrival_date = post.get('arrival_date')
        purpose = post.get('purpose')
        destination = post.get('destination')
        emergency_contact = post.get('emergency_contact')

        # Format departure time in AM/PM
        dep_time = self._format_time_ampm(
            post.get('departure_time'),
            post.get('dep_hour'),
            post.get('dep_min'),
            post.get('dep_ampm'),
        )

        # Format arrival time in AM/PM
        arr_time = self._format_time_ampm(
            post.get('arrival_time'),
            post.get('arr_hour'),
            post.get('arr_min'),
            post.get('arr_ampm'),
        )

        if not departure_date or not arrival_date or not purpose:
            return request.redirect('/my/leave/new?error=Please+fill+all+required+fields.')

        if arrival_date < departure_date:
            return request.redirect('/my/leave/new?error=Expected+Return+Date+cannot+be+earlier+than+Departure+Date.')

        try:
            leave_rec = request.env['dsl.sl.leave.status'].sudo().create({
                'student_id': student.id,
                'sl_id': alloc.sl_id.id if alloc else False,
                'room_id': alloc.room_id.id if alloc else False,
                'departure_date': departure_date,
                'departure_time': dep_time,
                'arrival_date': arrival_date,
                'arrival_time': arr_time,
                'purpose': purpose.strip(),
                'destination': destination.strip() if destination else '',
                'emergency_contact': emergency_contact.strip() if emergency_contact else '',
                'state': 'submitted',
            })
            _logger.info(f"Student {student.name} created leave record {leave_rec.name}")
            return request.redirect('/my/leaves?msg=submitted')
        except Exception as e:
            _logger.error(f"Error creating student leave status: {str(e)}")
            return request.redirect(f'/my/leave/new?error={str(e)}')

    # ── 4. Leave Detail View ────────────────────────────────────────
    @http.route(['/my/leave/<int:leave_id>'], type='http', auth='user', website=True)
    def portal_leave_detail(self, leave_id, msg=None, **kw):
        partner = request.env.user.partner_id
        student = self._get_student()

        leave = request.env['dsl.sl.leave.status'].sudo().browse(leave_id)
        if not leave.exists() or leave.partner_id.id != partner.id:
            return request.redirect('/my/leaves')

        duration_days = 0
        if leave.departure_date and leave.arrival_date:
            duration_days = max(0, (leave.arrival_date - leave.departure_date).days)

        values = {
            'partner': partner,
            'student': student,
            'leave': leave,
            'duration_days': duration_days,
            'page_name': 'sl_leave_status',
            'msg': msg or kw.get('msg'),
        }
        return request.render('dsl_sl_leave_status.portal_leave_detail', values)

    # ── 5. Mark as Returned Action ──────────────────────────────────
    @http.route(['/my/leave/<int:leave_id>/return'], type='http', auth='user', methods=['GET', 'POST'], website=True)
    def portal_leave_mark_return(self, leave_id, **kw):
        partner = request.env.user.partner_id
        leave = request.env['dsl.sl.leave.status'].sudo().browse(leave_id)

        if leave.exists() and leave.partner_id.id == partner.id and leave.state in ('submitted', 'approved', 'departed'):
            leave.action_return()
            return request.redirect(f'/my/leave/{leave_id}?msg=returned')

        return request.redirect('/my/leaves')

    # ── 6. Cancel Leave Action ──────────────────────────────────────
    @http.route(['/my/leave/<int:leave_id>/cancel'], type='http', auth='user', methods=['GET', 'POST'], website=True)
    def portal_leave_cancel(self, leave_id, **kw):
        partner = request.env.user.partner_id
        leave = request.env['dsl.sl.leave.status'].sudo().browse(leave_id)

        if leave.exists() and leave.partner_id.id == partner.id and leave.state in ('draft', 'submitted'):
            leave.action_cancel()
            return request.redirect(f'/my/leave/{leave_id}?msg=cancelled')

        return request.redirect('/my/leaves')

