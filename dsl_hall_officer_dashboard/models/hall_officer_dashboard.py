# -*- coding: utf-8 -*-
from datetime import datetime, date, timedelta
from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError


class DslHallOfficerDashboard(models.TransientModel):
    _name = 'dsl.hall.officer.dashboard'
    _description = 'Hall Officer Desk Backend Service'

    @api.model
    def get_officer_dashboard_data(self, hall_id=None, period='all'):
        """
        Main API endpoint for Hall Officer Desk OWL Dashboard.
        Aggregates Hall Summary, Student Leave,
        Helpdesk Support, Maintenance, and Notice feeds.
        Strictly scopes data to officer's assigned hall(s).
        """
        user = self.env.user
        has_hall_admin = user.has_group('dsl_hall_core.group_hall_admin')
        has_hall_officer = user.has_group('dsl_hall_core.group_hall_officer')
        is_system_admin = self.env.is_admin()

        if not has_hall_admin and not has_hall_officer and not is_system_admin:
            raise AccessError(_("Access Denied: You must be a Hall Officer or Administrator to access this desk."))

        # ── 1. Role Resolution & Hall Officer Scoping ───────────────────────
        assigned_halls = self.env['dsl.sl'].sudo().search([
            ('responsible_sl_officer_ids', 'in', user.id)
        ])

        # Priority:
        # 1. If user is explicitly assigned to Hall Officer group (and not Hall Admin),
        #    they are strictly a Hall Officer, regardless of general system admin permissions.
        # 2. If user is assigned as responsible officer in any hall, prioritize Hall Officer role.
        # 3. Only if user has explicit Hall Admin group (without being a hall-scoped officer)
        #    or is a pure system admin without hall assignment, treat as Hall Administrator.
        if has_hall_officer and not has_hall_admin:
            is_admin = False
            role_title = "Hall Officer"
        elif assigned_halls and not has_hall_admin:
            is_admin = False
            role_title = "Hall Officer"
        elif has_hall_admin:
            is_admin = True
            role_title = "Hall Administrator"
        elif is_system_admin:
            is_admin = True
            role_title = "Hall Administrator"
        else:
            is_admin = False
            role_title = "Hall Officer"

        user_info = {
            'id': user.id,
            'name': user.name,
            'email': user.email or '',
            'role': role_title,
            'avatar_url': f'/web/image/res.users/{user.id}/avatar_128',
            'is_admin': is_admin,
            'is_officer': (has_hall_officer or bool(assigned_halls)),
        }

        # ── 2. Accessible Halls Resolution ──────────────────────────────────
        sh_domain = [('sl_type_id.search_code', '=', 'SH')]
        all_sh_halls = self.env['dsl.sl'].sudo().search(sh_domain)
        if not all_sh_halls:
            all_sh_halls = self.env['dsl.sl'].sudo().search([])

        if not is_admin:
            accessible_halls = self.env['dsl.sl'].sudo().search([
                ('responsible_sl_officer_ids', 'in', user.id)
            ])
        else:
            accessible_halls = all_sh_halls

        halls_data = [{'id': h.id, 'name': h.name, 'code': h.code or ''} for h in accessible_halls]

        selected_hall_id = None
        if hall_id and hall_id != 'all':
            try:
                hid = int(hall_id)
                if any(h['id'] == hid for h in halls_data):
                    selected_hall_id = hid
            except (ValueError, TypeError):
                selected_hall_id = None

        if len(halls_data) == 1:
            selected_hall_id = halls_data[0]['id']
            active_hall_name = halls_data[0]['name']
        elif len(halls_data) == 0:
            selected_hall_id = None
            active_hall_name = "All Student Halls" if is_admin else "No Assigned Hall"
        elif selected_hall_id:
            matching = [h['name'] for h in halls_data if h['id'] == selected_hall_id]
            active_hall_name = matching[0] if matching else ("All Student Halls" if is_admin else "All Assigned Halls")
        else:
            active_hall_name = "All Student Halls" if is_admin else "All Assigned Halls"

        # Determine target hall records for queries
        if selected_hall_id:
            target_halls = accessible_halls.filtered(lambda h: h.id == selected_hall_id)
        else:
            target_halls = accessible_halls
        target_hall_ids = target_halls.ids

        # ── 3. Date Range Computation ───────────────────────────────────────
        today = date.today()
        date_domain = []
        if period == 'today':
            date_domain = [('create_date', '>=', datetime.combine(today, datetime.min.time()))]
        elif period == 'week':
            start_week = today - timedelta(days=today.weekday())
            date_domain = [('create_date', '>=', datetime.combine(start_week, datetime.min.time()))]
        elif period == 'month':
            start_month = today.replace(day=1)
            date_domain = [('create_date', '>=', datetime.combine(start_month, datetime.min.time()))]
        elif period == 'year':
            start_year = today.replace(month=1, day=1)
            date_domain = [('create_date', '>=', datetime.combine(start_year, datetime.min.time()))]

        # ── 4. Hall Summary (Capacity & Allocations) ─────────────────────────
        if target_hall_ids:
            room_domain = [('sl_id', 'in', target_hall_ids)]
        elif is_admin:
            room_domain = []
        else:
            room_domain = [('id', '=', False)]

        rooms_data = self.env['dsl.room'].sudo().search_read(room_domain, ['id', 'capacity', 'name', 'level_id'])
        room_ids = [r['id'] for r in rooms_data]

        alloc_per_room = {}
        if room_ids and 'dsl.sl.allocation.request' in self.env:
            self.env.cr.execute("""
                SELECT room_id, count(*) 
                FROM dsl_sl_allocation_request 
                WHERE state IN ('submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved')
                  AND room_id IN %s
                GROUP BY room_id
            """, (tuple(room_ids),))
            alloc_per_room = dict(self.env.cr.fetchall())

        total_rooms = len(rooms_data)
        total_seats = sum(r.get('capacity') or 0 for r in rooms_data)
        booked_seats = 0
        available_seats = 0
        for r in rooms_data:
            cap = r.get('capacity') or 0
            alloc = alloc_per_room.get(r['id'], 0)
            booked_seats += alloc
            available_seats += max(cap - alloc, 0)

        occupancy_rate = round((booked_seats / total_seats * 100), 1) if total_seats > 0 else 0.0

        # Allocation Pipeline
        alloc_base = list(date_domain)
        if target_hall_ids:
            alloc_base.append(('sl_id', 'in', target_hall_ids))
        elif not is_admin:
            alloc_base.append(('id', '=', False))

        Alloc = self.env['dsl.sl.allocation.request'].sudo() if 'dsl.sl.allocation.request' in self.env else None
        alloc_pending_officer = Alloc.search_count(alloc_base + [('state', '=', 'submitted')]) if Alloc else 0
        alloc_recommended = Alloc.search_count(alloc_base + [('state', 'in', ['sl_recommended', 'accounts_recommended'])]) if Alloc else 0
        alloc_approved = Alloc.search_count(alloc_base + [('state', '=', 'provost_approved')]) if Alloc else 0
        alloc_rejected = Alloc.search_count(alloc_base + [('state', 'in', ['rejected', 'cancel'])]) if Alloc else 0

        # Room Transfers
        Transfer = self.env['dsl.sl.room.transfer'].sudo() if 'dsl.sl.room.transfer' in self.env else None
        transfer_base = list(date_domain)
        if target_hall_ids:
            transfer_base.append(('old_sl_id', 'in', target_hall_ids))
        elif not is_admin:
            transfer_base.append(('id', '=', False))
        transfer_pending = Transfer.search_count(transfer_base + [('state', '=', 'submitted')]) if Transfer else 0
        transfer_approved = Transfer.search_count(transfer_base + [('state', '=', 'approved')]) if Transfer else 0

        # Renewals & Cancellations
        Renew = self.env['dsl.sl.allocation.renew'].sudo() if 'dsl.sl.allocation.renew' in self.env else None
        renew_base = list(date_domain) + ([('sl_id', 'in', target_hall_ids)] if target_hall_ids else ([] if is_admin else [('id', '=', False)]))
        renew_pending = Renew.search_count(renew_base + [('state', '=', 'submitted')]) if Renew else 0

        Cancel = self.env['dsl.sl.allocation.cancel'].sudo() if 'dsl.sl.allocation.cancel' in self.env else None
        cancel_base = list(date_domain) + ([('sl_id', 'in', target_hall_ids)] if target_hall_ids else ([] if is_admin else [('id', '=', False)]))
        cancel_pending = Cancel.search_count(cancel_base + [('state', '=', 'submitted')]) if Cancel else 0

        # ── 5. Student Leave Section ────────────────────────────────────────
        leave_kpis = {
            'pending_leaves_count': 0,
            'currently_away_count': 0,
            'expected_today_count': 0,
            'overdue_returns_count': 0,
        }
        pending_leaves = []
        today_expected_arrivals = []

        if 'dsl.sl.leave.status' in self.env:
            Leave = self.env['dsl.sl.leave.status'].sudo()
            leave_base = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else ([] if is_admin else [('id', '=', False)])

            leave_kpis['pending_leaves_count'] = Leave.search_count(leave_base + [('state', '=', 'submitted')])
            leave_kpis['currently_away_count'] = Leave.search_count(leave_base + [('state', '=', 'departed')])
            leave_kpis['expected_today_count'] = Leave.search_count(leave_base + [
                ('arrival_date', '=', today),
                ('state', 'in', ('submitted', 'approved', 'departed'))
            ])
            leave_kpis['overdue_returns_count'] = Leave.search_count(leave_base + [
                ('arrival_date', '<', today),
                ('state', '=', 'departed')
            ])

            # Pending Leave Requests List (up to 8)
            pending_recs = Leave.search(leave_base + [('state', '=', 'submitted')], order='departure_date asc, id desc', limit=8)
            for lv in pending_recs:
                pending_leaves.append({
                    'id': lv.id,
                    'name': lv.name,
                    'student_name': lv.student_id.name if lv.student_id else '-',
                    'student_id': lv.student_id.student_id_string if (lv.student_id and hasattr(lv.student_id, 'student_id_string')) else '',
                    'room': lv.room_id.name if lv.room_id else '-',
                    'departure_date': lv.departure_date.strftime('%d %b %Y') if lv.departure_date else '',
                    'departure_time': lv.departure_time or '10:00 AM',
                    'arrival_date': lv.arrival_date.strftime('%d %b %Y') if lv.arrival_date else '',
                    'arrival_time': lv.arrival_time or '06:00 PM',
                    'purpose': lv.purpose or 'Personal Leave',
                    'emergency_contact': lv.emergency_contact or '-',
                    'state': lv.state,
                })

            # Today's Expected Arrivals List (up to 8)
            arrival_recs = Leave.search(leave_base + [
                ('arrival_date', '=', today),
                ('state', 'in', ('approved', 'departed'))
            ], order='id desc', limit=8)
            for ar in arrival_recs:
                today_expected_arrivals.append({
                    'id': ar.id,
                    'name': ar.name,
                    'student_name': ar.student_id.name if ar.student_id else '-',
                    'room': ar.room_id.name if ar.room_id else '-',
                    'departure_date': ar.departure_date.strftime('%d %b %Y') if ar.departure_date else '',
                    'arrival_date': ar.arrival_date.strftime('%d %b %Y') if ar.arrival_date else '',
                    'emergency_contact': ar.emergency_contact or '-',
                    'state': ar.state,
                })

        # ── 7. Helpdesk Section (Tickets & Grievances) ──────────────────────
        helpdesk_kpis = {
            'open_tickets_count': 0,
            'urgent_tickets_count': 0,
            'in_progress_count': 0,
            'resolved_today_count': 0,
        }
        recent_tickets = []

        if 'support.ticket' in self.env:
            Ticket = self.env['support.ticket'].sudo()
            ticket_domain = []
            if not is_admin:
                ticket_domain.append('|')
                ticket_domain.append('|')
                ticket_domain.append(('team_id.user_id', '=', user.id))
                ticket_domain.append(('team_id.team_leader', '=', user.id))
                ticket_domain.append(('team_id.team_member', '=', user.id))

            all_open = Ticket.search(ticket_domain + [('is_ticket_closed', '=', False)])
            helpdesk_kpis['open_tickets_count'] = len(all_open)
            helpdesk_kpis['urgent_tickets_count'] = len(all_open.filtered(lambda t: t.priority in ('2', '3')))
            helpdesk_kpis['in_progress_count'] = len(all_open.filtered(lambda t: t.stage_id and t.stage_id.name in ('Assigned', 'In Progress', 'Progress')))

            today_closed = Ticket.search(ticket_domain + [
                ('is_ticket_closed', '=', True),
                ('date_close', '>=', datetime.combine(today, datetime.min.time()))
            ])
            helpdesk_kpis['resolved_today_count'] = len(today_closed)

            for t in all_open.sorted(key=lambda x: (x.priority or '0', x.id), reverse=True)[:8]:
                recent_tickets.append({
                    'id': t.id,
                    'code': t.sequence or f"TCK-{t.id}",
                    'name': t.name or 'Issue Ticket',
                    'student_id': t.student_id or '-',
                    'room_no': t.room_no or '-',
                    'category': t.category_id.name if t.category_id else 'General',
                    'priority': t.priority or '0',
                    'stage': t.stage_id.name if t.stage_id else 'Open',
                    'date': t.create_date.strftime('%d %b %Y') if t.create_date else '',
                })
        elif 'dsl.sl.core.complain' in self.env:
            Cmp = self.env['dsl.sl.core.complain'].sudo()
            cmp_base = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else ([] if is_admin else [('id', '=', False)])
            open_cmps = Cmp.search(cmp_base + [('state', 'in', ('new', 'in_progress', 'pending'))])
            helpdesk_kpis['open_tickets_count'] = len(open_cmps)
            helpdesk_kpis['in_progress_count'] = len(open_cmps.filtered(lambda c: c.state in ('in_progress', 'pending')))
            for c in open_cmps[:8]:
                recent_tickets.append({
                    'id': c.id,
                    'code': c.code or f"CMP-{c.id}",
                    'name': c.name or 'Complaint',
                    'student_id': c.user_id.name if c.user_id else '-',
                    'room_no': c.room_id.name if c.room_id else '-',
                    'category': c.complain_category_id.name if c.complain_category_id else 'Facility',
                    'priority': '1',
                    'stage': c.state.title(),
                    'date': c.create_date.strftime('%d %b %Y') if c.create_date else '',
                })

        # ── 8. Maintenance Section ──────────────────────────────────────────
        maintenance_kpis = {
            'total_requests': 0,
            'pending_requests': 0,
            'in_progress_requests': 0,
            'completed_requests': 0,
        }
        recent_maintenance = []

        if 'maintenance.request' in self.env:
            Maint = self.env['maintenance.request'].sudo()
            maint_recs = Maint.search([], order='id desc', limit=50)
            maintenance_kpis['total_requests'] = len(maint_recs)
            maintenance_kpis['pending_requests'] = len(maint_recs.filtered(lambda r: getattr(r.stage_id, 'stage_type', False) in ('new', 'pending') or (r.stage_id and r.stage_id.done is False and r.stage_id.name == 'New Request')))
            maintenance_kpis['in_progress_requests'] = len(maint_recs.filtered(lambda r: getattr(r.stage_id, 'stage_type', False) == 'progress' or (r.stage_id and r.stage_id.done is False and 'Progress' in (r.stage_id.name or ''))))
            maintenance_kpis['completed_requests'] = len(maint_recs.filtered(lambda r: getattr(r.stage_id, 'stage_type', False) == 'done' or (r.stage_id and r.stage_id.done is True)))

            for mr in maint_recs[:8]:
                recent_maintenance.append({
                    'id': mr.id,
                    'code': mr.code or f"MR-{mr.id}",
                    'name': mr.name or 'Repair Request',
                    'equipment': mr.equipment_id.name if mr.equipment_id else 'General Facility',
                    'category': mr.category_id.name if mr.category_id else 'Maintenance',
                    'responsible': mr.responsible_employee_id.name if mr.responsible_employee_id else (mr.user_id.name if mr.user_id else '-'),
                    'priority': mr.priority or '0',
                    'stage': mr.stage_id.name if mr.stage_id else 'New',
                    'date': mr.request_date.strftime('%d %b %Y') if mr.request_date else (mr.create_date.strftime('%d %b %Y') if mr.create_date else ''),
                })

        # ── 9. Hall Notice Section ──────────────────────────────────────────
        notice_kpis = {
            'active_notices_count': 0,
        }
        recent_notices = []

        if 'dsl.sl.core.notice' in self.env:
            Notice = self.env['dsl.sl.core.notice'].sudo()
            notice_domain = [
                ('is_published', '=', True),
                ('from_date', '<=', today),
                ('to_date', '>=', today),
            ]
            if target_hall_ids:
                notice_domain = ['&', ('is_published', '=', True), '|', ('target', '=', 'all'), ('sl_ids', 'in', target_hall_ids)]
            elif not is_admin:
                notice_domain.append(('target', '=', 'all'))

            active_notices = Notice.search(notice_domain, order='from_date desc, id desc', limit=6)
            notice_kpis['active_notices_count'] = len(active_notices)

            for n in active_notices:
                recent_notices.append({
                    'id': n.id,
                    'code': n.code or 'Notice',
                    'name': n.name or 'Announcement',
                    'from_date': n.from_date.strftime('%d %b %Y') if n.from_date else '',
                    'to_date': n.to_date.strftime('%d %b %Y') if n.to_date else '',
                    'target': dict(n._fields['target'].selection).get(n.target, n.target),
                    'is_published': n.is_published,
                })

        # ── Combine and Return Dashboard Payload ────────────────────────────
        return {
            'user': user_info,
            'halls': halls_data,
            'selected_hall_id': selected_hall_id,
            'active_hall_name': active_hall_name,
            'selected_period': period,
            # 1. Hall Summary
            'hall_summary': {
                'total_rooms': total_rooms,
                'total_seats': total_seats,
                'booked_seats': booked_seats,
                'available_seats': available_seats,
                'occupancy_rate': occupancy_rate,
                'active_residents': booked_seats,
                'alloc_pending_officer': alloc_pending_officer,
                'alloc_recommended': alloc_recommended,
                'alloc_approved': alloc_approved,
                'alloc_rejected': alloc_rejected,
                'transfer_pending': transfer_pending,
                'transfer_approved': transfer_approved,
                'renew_pending': renew_pending,
                'cancel_pending': cancel_pending,
            },
            # 2. Student Leave
            'student_leave': {
                'kpis': leave_kpis,
                'pending_leaves': pending_leaves,
                'today_expected_arrivals': today_expected_arrivals,
            },
            # 4. Helpdesk
            'helpdesk': {
                'kpis': helpdesk_kpis,
                'recent_tickets': recent_tickets,
            },
            # 5. Maintenance
            'maintenance': {
                'kpis': maintenance_kpis,
                'recent_maintenance': recent_maintenance,
            },
            # 6. Hall Notice
            'hall_notice': {
                'kpis': notice_kpis,
                'recent_notices': recent_notices,
            },
        }

    # ── 10. Direct Actions for Hall Officer ─────────────────────────────────
    @api.model
    def approve_student_leave(self, leave_id):
        """Approve student leave request from Hall Officer Desk with hall access check."""
        if 'dsl.sl.leave.status' not in self.env:
            return {'status': 'error', 'message': 'Leave model not found'}
        leave = self.env['dsl.sl.leave.status'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Leave record not found'}

        user = self.env.user
        is_admin = user.has_group('dsl_hall_core.group_hall_admin') or self.env.is_admin()
        if not is_admin and leave.sl_id and user not in leave.sl_id.responsible_sl_officer_ids:
            return {'status': 'error', 'message': _("Access Denied: You are not assigned to this student's hall.")}

        try:
            leave.action_approve()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def mark_student_departed(self, leave_id):
        """Mark student as departed from Hall Officer Desk."""
        if 'dsl.sl.leave.status' not in self.env:
            return {'status': 'error', 'message': 'Leave model not found'}
        leave = self.env['dsl.sl.leave.status'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Leave record not found'}

        try:
            leave.action_depart()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def mark_student_returned(self, leave_id):
        """Mark student as returned from leave from Hall Officer Desk."""
        if 'dsl.sl.leave.status' not in self.env:
            return {'status': 'error', 'message': 'Leave model not found'}
        leave = self.env['dsl.sl.leave.status'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Leave record not found'}

        try:
            leave.action_return()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

