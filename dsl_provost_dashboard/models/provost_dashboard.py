from datetime import datetime, date, timedelta
import html
import re
from markupsafe import Markup
from odoo import models, fields, api, _


class DslProvostDashboard(models.TransientModel):
    _name = 'dsl.provost.dashboard'
    _description = 'Provost Dashboard Backend Service'

    @api.model
    def get_provost_dashboard_data(self, hall_id=None, period='all'):
        try:
            return self._get_provost_dashboard_data_internal(hall_id, period)
        except Exception as e:
            import traceback
            with open('/tmp/provost_dashboard_error.log', 'w') as f:
                f.write(traceback.format_exc())
            raise

    def _get_provost_dashboard_data_internal(self, hall_id=None, period='all'):
        """
        Main API called by the Provost OWL Dashboard.
        Aggregates KPIs, request status counts, hall lists, and user profile.
        Supports hall_id and period ('all', 'today', 'week', 'month', 'year') filtering.
        """
        user = self.env.user
        is_admin = user.has_group('dsl_hall_core.group_hall_admin') or self.env.is_admin()
        is_provost = user.has_group('dsl_hall_core.group_hall_provost')

        # ── 1. User Profile ─────────────────────────────────────────────
        user_role = "Hall Administrator" if is_admin else ("Hall Provost" if is_provost else "Hall Staff")
        user_info = {
            'id': user.id,
            'name': user.name,
            'email': user.email or '',
            'role': user_role,
            'avatar_url': f'/web/image/res.users/{user.id}/avatar_128',
            'is_admin': is_admin,
            'is_provost': is_provost,
        }

        # ── 2. Halls List & Resolution ──────────────────────────────────
        sh_domain = [('sl_type_id.search_code', '=', 'SH')]
        all_sh_halls = self.env['dsl.sl'].sudo().search(sh_domain)
        if not all_sh_halls:
            all_sh_halls = self.env['dsl.sl'].sudo().search([])

        # Filter halls user is provost for if not super admin
        if not is_admin and is_provost:
            user_halls = self.env['dsl.sl'].sudo().search([('responsible_provost_ids', 'in', user.id)])
            accessible_halls = user_halls
        else:
            accessible_halls = all_sh_halls

        halls_data = [{'id': h.id, 'name': h.name, 'code': h.code or ''} for h in accessible_halls]

        # Resolve selected hall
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
            active_hall_name = "No Assigned Hall"
        elif selected_hall_id:
            matching = [h['name'] for h in halls_data if h['id'] == selected_hall_id]
            active_hall_name = matching[0] if matching else ("All Student Halls" if is_admin else "All My Halls")
        else:
            active_hall_name = "All Student Halls" if is_admin else "All My Halls"

        # ── Date Filter Calculation ───────────────────────────────────────
        date_domain = []
        today = date.today()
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

        # ── 3. Room & Seat KPIs ─────────────────────────────────────────
        room_domain = []
        if selected_hall_id:
            room_domain.append(('sl_id', '=', selected_hall_id))
        elif accessible_halls:
            room_domain.append(('sl_id', 'in', accessible_halls.ids))
        elif not is_admin and is_provost:
            room_domain.append(('id', '=', False))

        rooms_data = self.env['dsl.room'].sudo().search_read(room_domain, ['id', 'capacity'])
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

        occupancy_rate = round((booked_seats / total_seats * 100), 1) if total_seats > 0 else 0

        kpis = {
            'total_rooms': total_rooms,
            'total_seats': total_seats,
            'booked_seats': booked_seats,
            'available_seats': available_seats,
            'occupancy_rate': occupancy_rate,
        }

        # ── 4. Allocation Requests ──────────────────────────────────────
        alloc_base = list(date_domain)
        if selected_hall_id:
            alloc_base.append(('sl_id', '=', selected_hall_id))
        elif accessible_halls:
            alloc_base.append(('sl_id', 'in', accessible_halls.ids))
        elif not is_admin and is_provost:
            alloc_base.append(('id', '=', False))

        Alloc = self.env['dsl.sl.allocation.request'].sudo()
        alloc_pending_provost = Alloc.search_count(alloc_base + [('state', '=', 'accounts_recommended')])
        alloc_pending_total = Alloc.search_count(alloc_base + [('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended'])])
        alloc_accepted = Alloc.search_count(alloc_base + [('state', '=', 'provost_approved')])
        alloc_rejected = Alloc.search_count(alloc_base + [
            '|',
            ('provost_approve_status', '=', 'rejected'),
            '&', ('state', '=', 'cancelled'), ('sl_recommend_status', '=', 'rejected')
        ])
        alloc_cancelled = Alloc.search_count(alloc_base + [('state', 'in', ['cancelled', 'deallocated'])])

        allocations = {
            'pending_provost': alloc_pending_provost,
            'pending_total': alloc_pending_total,
            'accepted': alloc_accepted,
            'rejected': alloc_rejected,
            'cancelled': alloc_cancelled,
        }

        # ── 5. Room Transfer Requests (100% Provost Task) ───────────────
        transfer_base = list(date_domain)
        if selected_hall_id:
            transfer_base.append(('old_sl_id', '=', selected_hall_id))
        elif accessible_halls:
            transfer_base.append(('old_sl_id', 'in', accessible_halls.ids))
        elif not is_admin and is_provost:
            transfer_base.append(('id', '=', False))

        Transfer = self.env['dsl.sl.room.transfer'].sudo()
        transfer_pending = Transfer.search_count(transfer_base + [('state', '=', 'submitted')])
        transfer_approved = Transfer.search_count(transfer_base + [('state', 'in', ['approved', 'done'])])
        transfer_rejected = Transfer.search_count(transfer_base + [('state', '=', 'rejected')])
        transfer_draft = Transfer.search_count(transfer_base + [('state', '=', 'draft')])

        transfers = {
            'pending': transfer_pending,
            'approved': transfer_approved,
            'rejected': transfer_rejected,
            'draft': transfer_draft,
        }

        # ── 6. Renew Requests ───────────────────────────────────────────
        renew_base = list(date_domain)
        if selected_hall_id:
            renew_base.append(('sl_id', '=', selected_hall_id))
        elif accessible_halls:
            renew_base.append(('sl_id', 'in', accessible_halls.ids))
        elif not is_admin and is_provost:
            renew_base.append(('id', '=', False))

        Renew = self.env['dsl.sl.allocation.renew'].sudo()
        renew_pending = Renew.search_count(renew_base + [('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended'])])
        renew_accepted = Renew.search_count(renew_base + [('state', 'in', ['provost_approved', 'accounts_recommended'])])
        renew_rejected = Renew.search_count(renew_base + [
            '|',
            ('sl_recommend_status', '=', 'rejected'),
            ('accounts_recommend_status', '=', 'rejected')
        ])
        renew_cancelled = Renew.search_count(renew_base + [('state', '=', 'cancelled')])

        renewals = {
            'pending': renew_pending,
            'accepted': renew_accepted,
            'rejected': renew_rejected,
            'cancelled': renew_cancelled,
        }

        # ── 7. Cancel Requests (Clearance & Gate Pass) ──────────────────
        cancel_base = list(date_domain)
        if selected_hall_id:
            cancel_base.append(('sl_id', '=', selected_hall_id))
        elif accessible_halls:
            cancel_base.append(('sl_id', 'in', accessible_halls.ids))
        elif not is_admin and is_provost:
            cancel_base.append(('id', '=', False))

        Cancel = self.env['dsl.sl.allocation.cancel'].sudo()
        cancel_pending_provost = Cancel.search_count(cancel_base + [('state', '=', 'accounts_recommended')])
        cancel_pending_total = Cancel.search_count(cancel_base + [('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended'])])
        cancel_accepted = Cancel.search_count(cancel_base + [('state', '=', 'provost_approved')])
        cancel_rejected = Cancel.search_count(cancel_base + [('provost_approve_status', '=', 'rejected')])
        cancel_cancelled = Cancel.search_count(cancel_base + [('state', '=', 'cancelled')])

        cancellations = {
            'pending_provost': cancel_pending_provost,
            'pending_total': cancel_pending_total,
            'accepted': cancel_accepted,
            'rejected': cancel_rejected,
            'cancelled': cancel_cancelled,
        }

        # ── 8. Requisitions (Support/Facility) ──────────────────────────
        requisitions = {'pending': 0, 'responded': 0, 'in_progress': 0}
        if 'dsl.sl.core.requisition' in self.env:
            req_base = list(date_domain)
            if selected_hall_id:
                req_base.append(('sl_id', '=', selected_hall_id))
            elif accessible_halls:
                req_base.append(('sl_id', 'in', accessible_halls.ids))
            elif not is_admin and is_provost:
                req_base.append(('id', '=', False))
            Req = self.env['dsl.sl.core.requisition'].sudo()
            requisitions['pending'] = Req.search_count(req_base + [('state', 'in', ['new', 'submit'])])
            requisitions['in_progress'] = Req.search_count(req_base + [('state', '=', 'in_progress')])
            requisitions['responded'] = Req.search_count(req_base + [('state', '=', 'completed')])

        # ── 9. Complaints / Suggestions (Student Welfare) ───────────────
        complaints = {'pending': 0, 'responded': 0, 'in_progress': 0}
        if 'dsl.sl.core.complain' in self.env:
            cmp_base = list(date_domain)
            if selected_hall_id:
                cmp_base.append(('sl_id', '=', selected_hall_id))
            elif accessible_halls:
                cmp_base.append(('sl_id', 'in', accessible_halls.ids))
            elif not is_admin and is_provost:
                cmp_base.append(('id', '=', False))
            Cmp = self.env['dsl.sl.core.complain'].sudo()
            complaints['pending'] = Cmp.search_count(cmp_base + [('state', '=', 'new')])
            complaints['in_progress'] = Cmp.search_count(cmp_base + [('state', 'in', ['in_progress', 'pending'])])
            complaints['responded'] = Cmp.search_count(cmp_base + [('state', '=', 'completed')])

        # ── 10. Student Leave Status (Away from Hall) ───────────────────
        leave_status = {'pending': 0, 'away': 0, 'returned': 0}
        if 'dsl.sl.leave.status' in self.env:
            leave_base = list(date_domain)
            if selected_hall_id:
                leave_base.append(('sl_id', '=', selected_hall_id))
            elif accessible_halls:
                leave_base.append(('sl_id', 'in', accessible_halls.ids))
            elif not is_admin and is_provost:
                leave_base.append(('id', '=', False))
            Leave = self.env['dsl.sl.leave.status'].sudo()
            leave_status['pending'] = Leave.search_count(leave_base + [('state', '=', 'submitted')])
            leave_status['away'] = Leave.search_count(leave_base + [('state', '=', 'departed')])
            leave_status['returned'] = Leave.search_count(leave_base + [('state', '=', 'returned')])

        # ── 11. Quick Items Awaiting Provost Action ─────────────────────
        quick_pending_allocations = []
        pending_alloc_recs = Alloc.search(
            alloc_base + [('state', '=', 'accounts_recommended')],
            order='id desc',
            limit=5
        )
        for r in pending_alloc_recs:
            quick_pending_allocations.append({
                'id': r.id,
                'name': r.name,
                'student_name': r.student_id.name if r.student_id else '',
                'student_id': r.student_id_string or '',
                'hall': r.sl_id.name if r.sl_id else '',
                'room': r.room_id.name if r.room_id else '',
                'date': str(r.create_date.date()) if r.create_date else '',
            })

        quick_pending_transfers = []
        pending_transfer_recs = Transfer.search(
            transfer_base + [('state', '=', 'submitted')],
            order='id desc',
            limit=5
        )
        for t in pending_transfer_recs:
            quick_pending_transfers.append({
                'id': t.id,
                'name': t.name,
                'student_name': t.student_id.name if t.student_id else '',
                'from_room': t.old_room_id.name if t.old_room_id else '',
                'to_room': t.new_room_id.name if t.new_room_id else '',
                'date': str(t.transfer_date) if t.transfer_date else '',
            })

        pending_leaves = self._get_pending_leave_records()
        salary_recs = self._get_salary_recommendation_records()
        pending_salary_count = len([r for r in salary_recs if r.get('state') == 'apply'])
        my_team_data = self._get_my_team_data(accessible_halls, selected_hall_id)

        return {
            'user': user_info,
            'halls': halls_data,
            'selected_hall_id': selected_hall_id,
            'active_hall_name': active_hall_name,
            'selected_period': period,
            'kpis': kpis,
            'allocations': allocations,
            'transfers': transfers,
            'renewals': renewals,
            'cancellations': cancellations,
            'requisitions': requisitions,
            'complaints': complaints,
            'leave_status': leave_status,
            'quick_pending_allocations': quick_pending_allocations,
            'quick_pending_transfers': quick_pending_transfers,
            'pending_leave_count': len(pending_leaves),
            'pending_leaves': pending_leaves,
            'pending_salary_count': pending_salary_count,
            'salary_recommendations': salary_recs,
            'team_officers_count': len(my_team_data['officers']),
            'team_officers': my_team_data['officers'],
            'team_tasks': my_team_data['tasks'],
            'team_kpis': my_team_data['kpis'],
        }

    # ── 12. Leave Approvals for Provost ──────────────────────────────────
    def _get_pending_leave_records(self):
        if 'hr.leave' not in self.env:
            return []
        uid = self.env.uid
        has_supervisor = 'supervisor_id' in self.env['hr.employee']._fields
        domain = [
            '|',
            ('employee_id.parent_id.user_id', '=', uid),
            ('employee_id.leave_manager_id', '=', uid),
            ('state', '=', 'confirm')
        ]
        leaves = self.env['hr.leave'].sudo().search(domain, order='date_from desc, id desc', limit=50)
        if has_supervisor:
            supervisor_pending = self.env['hr.leave'].sudo().search([
                ('employee_id.supervisor_id.user_id', '=', uid),
                ('state', '=', 'validate1')
            ], order='date_from desc, id desc', limit=50)
            leaves = (leaves | supervisor_pending)

        data = []
        for l in leaves:
            state_label = "To Approve" if l.state == 'confirm' else ("Second Approval" if l.state == 'validate1' else l.state)
            data.append({
                'id': l.id,
                'employee_name': l.employee_id.name if l.employee_id else '-',
                'department': l.employee_id.department_id.name if (l.employee_id and l.employee_id.department_id) else '-',
                'leave_type': l.holiday_status_id.name if l.holiday_status_id else '-',
                'date_from': l.date_from.strftime('%d %b %Y') if l.date_from else '',
                'date_to': l.date_to.strftime('%d %b %Y') if l.date_to else '',
                'duration': f"{l.number_of_days} Days" if l.number_of_days else f"{l.number_of_hours} Hours",
                'reason': l.name or '-',
                'state': l.state,
                'state_label': state_label,
            })
        return data

    @api.model
    def get_pending_leaves_data(self):
        """API for Provost Leave Approval desk"""
        records = self._get_pending_leave_records()
        return {
            'count': len(records),
            'records': records,
        }

    @api.model
    def approve_leave_request(self, leave_id):
        """Approve leave request from Provost desk"""
        if 'hr.leave' not in self.env:
            return {'status': 'error', 'message': 'Leave model not found'}
        leave = self.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Leave record not found'}
        try:
            if leave.state == 'confirm':
                leave.action_approve()
            elif leave.state == 'validate1':
                leave.action_validate()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def refuse_leave_request(self, leave_id):
        """Refuse leave request from Provost desk"""
        if 'hr.leave' not in self.env:
            return {'status': 'error', 'message': 'Leave model not found'}
        leave = self.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Leave record not found'}
        try:
            leave.action_refuse()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    # ── 13. Salary Recommendations for Provost ────────────────────────────
    def _get_salary_recommendation_records(self):
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return []
        uid = self.env.uid
        records = self.env['diu_payroll.salary_apply_approve'].sudo().search(
            [('approve_employee_id.user_id', '=', uid)],
            order='id desc',
            limit=50
        )
        data = []
        for r in records:
            state_label = {
                'draft': 'Draft',
                'apply': 'Applied (Pending)',
                'approve': 'Approved',
                'process': 'Processing',
                'done': 'Done',
                'close': 'Closed'
            }.get(r.state, r.state)
            data.append({
                'id': r.id,
                'name': r.name or f"Salary - {r.id}",
                'employee_name': r.apply_employee_id.name if r.apply_employee_id else '-',
                'department': r.apply_employee_id.department_id.name if (r.apply_employee_id and r.apply_employee_id.department_id) else '-',
                'sheet_name': r.payslip_sheet_id.name if r.payslip_sheet_id else '-',
                'payment_type': r.payment_type or 'Bank',
                'state': r.state,
                'state_label': state_label,
                'can_approve': (r.state == 'apply'),
                'start_date': r.start_date.strftime('%d %b %Y') if r.start_date else '',
                'end_date': r.end_date.strftime('%d %b %Y') if r.end_date else '',
            })
        return data

    @api.model
    def get_salary_recommendations_data(self):
        """API for Provost Salary Recommendation desk"""
        records = self._get_salary_recommendation_records()
        pending = [r for r in records if r.get('state') == 'apply']
        return {
            'count': len(pending),
            'total_count': len(records),
            'records': records,
        }

    @api.model
    def approve_salary_recommendation(self, record_id):
        """Approve / Recommend salary request from Provost desk"""
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return {'status': 'error', 'message': 'Payroll model not found'}
        rec = self.env['diu_payroll.salary_apply_approve'].sudo().browse(int(record_id))
        if not rec.exists():
            return {'status': 'error', 'message': 'Salary record not found'}
        try:
            rec.salary_approve()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    # ── 14. My Team (Responsible Hall Officers & Task Assignment) ─────────
    def _get_my_team_data(self, accessible_halls, selected_hall_id=None):
        """
        Fetches Responsible Hall Officers from the Provost's assigned halls
        (filtered by selected_hall_id if active) along with their assigned tasks
        and workload KPIs.
        """
        if selected_hall_id:
            target_halls = accessible_halls.filtered(lambda h: h.id == selected_hall_id)
        else:
            target_halls = accessible_halls

        officers_map = {}
        all_hall_names_map = {h.name: h.id for h in accessible_halls if h.name}
        has_hr_employee = 'hr.employee' in self.env
        has_custom_emp_id = has_hr_employee and ('employee_id' in self.env['hr.employee']._fields)

        for hall in target_halls:
            for officer in hall.responsible_sl_officer_ids:
                if not officer.active:
                    continue
                if officer.id not in officers_map:
                    emp = None
                    if has_hr_employee:
                        emp = self.env['hr.employee'].sudo().search([('user_id', '=', officer.id)], limit=1)

                    emp_code = ''
                    if emp:
                        emp_code = (
                            getattr(emp, 'employee_id', False)
                            if has_custom_emp_id
                            else getattr(emp, 'identification_id', False)
                        ) or ''

                    designation = 'Hall Officer'
                    if emp and (emp.job_id or emp.job_title):
                        designation = emp.job_id.name or emp.job_title

                    department = (emp.department_id.name if (emp and emp.department_id) else '') or 'Hall Management'
                    email = (emp.work_email if emp else '') or officer.email or officer.login or ''
                    phone = (
                        (emp.work_phone or emp.mobile_phone if emp else '')
                        or (officer.partner_id.phone if officer.partner_id else '')
                        or (officer.partner_id.mobile if officer.partner_id else '')
                        or ''
                    )

                    officers_map[officer.id] = {
                        'id': officer.id,
                        'name': emp.name if emp else officer.name,
                        'user_name': officer.name,
                        'emp_code': emp_code,
                        'designation': designation,
                        'department': department,
                        'email': email,
                        'phone': phone,
                        'avatar_url': f'/web/image/res.users/{officer.id}/avatar_128',
                        'halls': [],
                        'hall_names': '',
                        'task_counts': {
                            'total': 0,
                            'todo': 0,
                            'in_progress': 0,
                            'completed': 0,
                            'assigned_by_me': 0,
                        },
                    }

                existing_hids = [h['id'] for h in officers_map[officer.id]['halls']]
                if hall.id not in existing_hids:
                    officers_map[officer.id]['halls'].append({
                        'id': hall.id,
                        'name': hall.name,
                        'code': hall.code or '',
                    })

        for off_data in officers_map.values():
            off_data['hall_names'] = ', '.join(h['name'] for h in off_data['halls'])

        tasks_list = []
        kpis = {
            'total_officers': len(officers_map),
            'total_tasks': 0,
            'pending_tasks': 0,
            'in_progress_tasks': 0,
            'completed_tasks': 0,
            'assigned_by_me_count': 0,
        }

        if officers_map and 'project.task' in self.env:
            uid = self.env.uid
            is_admin = self.env.is_admin() or self.env.user.has_group('project.group_project_manager')
            officer_uids = list(officers_map.keys())
            Task = self.env['project.task'].sudo()
            has_general_task_field = 'general_task' in Task._fields

            task_recs = Task.search(
                [('user_ids', 'in', officer_uids), ('active', '=', True)],
                order='id desc',
                limit=100,
            )

            today_date = date.today()
            for t in task_recs:
                stage_name = t.stage_id.name if t.stage_id else 'To Do'
                stage_lower = stage_name.lower()
                is_folded = bool(t.stage_id and t.stage_id.fold)
                t_state = getattr(t, 'state', '') or ''

                if is_folded or stage_lower in ('completed', 'done', 'closed', 'cancelled', 'cancel') or t_state in ('1_done', '1_canceled'):
                    status_category = 'completed'
                elif stage_lower in ('in progress', 'in review', 'progress', 'review'):
                    status_category = 'in_progress'
                else:
                    status_category = 'todo'

                is_assigned_by_me = bool(t.create_uid and t.create_uid.id == uid)

                # Update officer-level task counters
                matched_officers = [u.id for u in t.user_ids if u.id in officers_map]
                for o_uid in matched_officers:
                    tc = officers_map[o_uid]['task_counts']
                    tc['total'] += 1
                    tc[status_category] += 1
                    if is_assigned_by_me:
                        tc['assigned_by_me'] += 1

                # Update global team KPIs
                kpis['total_tasks'] += 1
                if status_category == 'todo':
                    kpis['pending_tasks'] += 1
                elif status_category == 'in_progress':
                    kpis['in_progress_tasks'] += 1
                elif status_category == 'completed':
                    kpis['completed_tasks'] += 1
                if is_assigned_by_me:
                    kpis['assigned_by_me_count'] += 1

                # Resolve Hall Name from tags or officer's halls
                hall_name = ''
                if t.tag_ids:
                    for tag in t.tag_ids:
                        if tag.name in all_hall_names_map:
                            hall_name = tag.name
                            break
                        if tag.name and tag.name.startswith('Hall: '):
                            hall_name = tag.name.replace('Hall: ', '', 1).strip()
                            break
                if not hall_name and matched_officers:
                    hall_name = officers_map[matched_officers[0]]['hall_names']

                # Resolve deadline & overdue check
                deadline_str = ''
                is_overdue = False
                if t.date_deadline:
                    dl_date = t.date_deadline.date() if isinstance(t.date_deadline, datetime) else t.date_deadline
                    deadline_str = dl_date.strftime('%d %b %Y')
                    if dl_date < today_date and status_category != 'completed':
                        is_overdue = True

                # Clean plain text snippet from HTML description
                raw_desc = str(t.description or '')
                plain_desc = re.sub(r'<[^>]+>', ' ', raw_desc)
                plain_desc = html.unescape(re.sub(r'\s+', ' ', plain_desc)).strip()

                if has_general_task_field and t.general_task:
                    task_type_label = dict(t._fields['general_task'].selection).get(t.general_task, 'General')
                else:
                    task_type_label = t.project_id.name if t.project_id else 'General'

                primary_officer_id = matched_officers[0] if matched_officers else (t.user_ids[0].id if t.user_ids else False)
                officer_names = ', '.join(officers_map[o_id]['name'] for o_id in matched_officers) if matched_officers else ', '.join(t.user_ids.mapped('name'))

                tasks_list.append({
                    'id': t.id,
                    'name': t.name or 'Untitled Task',
                    'officer_ids': matched_officers,
                    'primary_officer_id': primary_officer_id,
                    'officer_names': officer_names or '-',
                    'officer_avatar': f'/web/image/res.users/{primary_officer_id}/avatar_128' if primary_officer_id else '',
                    'hall_name': hall_name or '-',
                    'task_type': task_type_label,
                    'priority': t.priority or '0',
                    'priority_label': 'High Priority' if t.priority == '1' else 'Normal',
                    'deadline': deadline_str,
                    'is_overdue': is_overdue,
                    'allocated_hours': round(float(t.allocated_hours or 0.0), 2),
                    'stage_name': stage_name,
                    'status_category': status_category,
                    'description_plain': plain_desc,
                    'assigned_by': t.create_uid.name if t.create_uid else '-',
                    'is_assigned_by_me': is_assigned_by_me,
                    'can_open_form': bool(is_admin or is_assigned_by_me or (uid in t.user_ids.ids)),
                    'create_date': t.create_date.strftime('%d %b %Y') if t.create_date else '',
                })

        officers_list = sorted(officers_map.values(), key=lambda x: x['name'].lower())
        return {
            'officers': officers_list,
            'tasks': tasks_list,
            'kpis': kpis,
        }

    @api.model
    def assign_task_to_officer(
        self,
        officer_user_id,
        title,
        hall_id=None,
        task_type='general',
        priority='0',
        deadline=None,
        allocated_hours=0.0,
        description='',
    ):
        """
        Creates a General / Value Addition Task (project.task) assigned to the
        specified Responsible Hall Officer from the Provost Portal.
        """
        if 'project.task' not in self.env:
            return {'status': 'error', 'message': _('Project / Task module is not available in this system.')}

        clean_title = (title or '').strip()
        if not clean_title:
            return {'status': 'error', 'message': _('Please provide a task title.')}

        try:
            officer_uid = int(officer_user_id)
        except (ValueError, TypeError):
            return {'status': 'error', 'message': _('Please select a valid Responsible Hall Officer.')}

        officer = self.env['res.users'].sudo().browse(officer_uid)
        if not officer.exists() or not officer.active:
            return {'status': 'error', 'message': _('Selected Hall Officer account was not found or is inactive.')}

        # Verify Hall Provost / Hall Admin authorization
        user = self.env.user
        is_admin = user.has_group('dsl_hall_core.group_hall_admin') or self.env.is_admin()
        is_provost = user.has_group('dsl_hall_core.group_hall_provost')

        if not is_admin:
            if is_provost:
                provost_halls = self.env['dsl.sl'].sudo().search([('responsible_provost_ids', 'in', user.id)])
            else:
                provost_halls = self.env['dsl.sl'].sudo().search([
                    '|',
                    ('responsible_provost_ids', 'in', user.id),
                    ('responsible_sl_officer_ids', 'in', user.id),
                ])
            allowed_officer_ids = provost_halls.mapped('responsible_sl_officer_ids').ids
            if officer.id not in allowed_officer_ids:
                return {
                    'status': 'error',
                    'message': _('Access Denied: You can only assign tasks to Responsible Hall Officers of your assigned halls.'),
                }

        Task = self.env['project.task'].sudo()
        t_type = task_type if task_type in ('general', 'valueaddition') else 'general'

        # Resolve target project (General Task or Value Addition)
        if t_type == 'valueaddition':
            project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        else:
            project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)

        if not project:
            ProjectModel = self.env['project.project'].sudo()
            if 'genera_task_project' in ProjectModel._fields:
                project = ProjectModel.search([('genera_task_project', '=', True)], limit=1)
            if not project:
                project = ProjectModel.search([('name', 'ilike', 'General Task')], limit=1)

        # Resolve initial 'To Do' stage
        stage = self.env.ref('dsl_task_timesheet.default_project_task_type1', raise_if_not_found=False)
        if not stage and project and project.sudo().type_ids:
            stage = project.sudo().type_ids[0]

        # Resolve Hall & Tags
        hall_rec = None
        tag_commands = []
        if hall_id and str(hall_id) not in ('', 'all', 'false', 'none', '0'):
            try:
                hall_rec = self.env['dsl.sl'].sudo().browse(int(hall_id)).exists()
            except (ValueError, TypeError):
                hall_rec = None

        if hall_rec and 'project.tags' in self.env:
            Tag = self.env['project.tags'].sudo()
            tag = Tag.search([('name', '=', hall_rec.name)], limit=1)
            if not tag:
                tag = Tag.create({'name': hall_rec.name})
            tag_commands = [(4, tag.id)]

        # Build formatted HTML description
        desc_parts = []
        if hall_rec:
            desc_parts.append(f"<p><strong>Assigned Hall:</strong> {html.escape(hall_rec.name)}</p>")
        clean_desc = (description or '').strip()
        if clean_desc:
            escaped_lines = '<br/>'.join(html.escape(line) for line in clean_desc.splitlines())
            desc_parts.append(f"<p>{escaped_lines}</p>")
        html_description = Markup(''.join(desc_parts)) if desc_parts else False

        # Resolve deadline value
        deadline_val = False
        if deadline:
            try:
                parsed_date = fields.Date.from_string(str(deadline))
                if Task._fields['date_deadline'].type == 'datetime':
                    deadline_val = datetime.combine(parsed_date, datetime.max.time().replace(microsecond=0))
                else:
                    deadline_val = parsed_date
            except Exception:
                deadline_val = False

        # Resolve allocated hours
        try:
            hours_val = max(float(allocated_hours or 0.0), 0.0)
        except (ValueError, TypeError):
            hours_val = 0.0

        vals = {
            'name': clean_title,
            'user_ids': [(6, 0, [officer.id])],
            'priority': '1' if str(priority) == '1' else '0',
        }
        if html_description:
            vals['description'] = html_description
        if 'general_task' in Task._fields:
            vals['general_task'] = t_type
        if project:
            vals['project_id'] = project.id
        if stage:
            vals['stage_id'] = stage.id
        if deadline_val:
            vals['date_deadline'] = deadline_val
        if hours_val > 0 and 'allocated_hours' in Task._fields:
            vals['allocated_hours'] = hours_val
            if 'auto_update_planned_hour' in Task._fields:
                vals['auto_update_planned_hour'] = False
        if tag_commands and 'tag_ids' in Task._fields:
            vals['tag_ids'] = tag_commands

        try:
            new_task = Task.create(vals)
            # Ensure default_get in dsl_task_timesheet did not overwrite user_ids with self.env.user
            if new_task.user_ids.ids != [officer.id]:
                new_task.write({'user_ids': [(6, 0, [officer.id])]})
            return {
                'status': 'success',
                'task_id': new_task.id,
                'message': _('Task "%s" has been assigned to %s.') % (clean_title, officer.name),
            }
        except Exception as e:
            return {'status': 'error', 'message': str(e)}
