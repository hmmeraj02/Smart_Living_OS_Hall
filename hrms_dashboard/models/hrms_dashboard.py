# -*- coding: utf-8 -*-

import logging
from collections import defaultdict
from datetime import timedelta, datetime, date
from dateutil.relativedelta import relativedelta
import pandas as pd
from pytz import utc
from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_utils

_logger = logging.getLogger(__name__)
ROUNDING_FACTOR = 16


# NOTE (v13 -> v18 migration): the original module declared `duration_display`
# here with compute='_compute_duration_display' but defined NO such method
# anywhere in this codebase - it only worked in v13 by silently inheriting
# whatever compute Odoo core supplied for that field name. Core `hr.leave`
# has shipped its own native `duration_display` field (same name, same
# purpose) since Odoo 14, so this override is now redundant. Leaving it
# declared is harmless (it resolves through the combined class same as
# before) but adds nothing. Recommend dropping this class entirely unless
# you can confirm a real customization was intended here - flagging for
# your confirmation rather than deleting silently.
class HrLeave(models.Model):
    _inherit = 'hr.leave'


class Employee(models.Model):
    _inherit = 'hr.employee'

    birthday = fields.Date('Date of Birth', groups="base.group_user", help="Birthday")

    @api.model
    def get_user_employee_details(self):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search_read([('user_id', '=', uid)], limit=1)
        
        # Get user's own employee id
        own_emp_id = employee[0]['id'] if employee else False

        # Employees where I'm Manager, Leave Manager, or Supervisor
        has_supervisor = 'supervisor_id' in self.env['hr.employee']._fields
        domain_managed = [
            '|',
            ('parent_id.user_id', '=', uid),
            ('leave_manager_id', '=', uid),
        ]
        if has_supervisor:
            domain_managed = ['|'] + domain_managed + [('supervisor_id.user_id', '=', uid)]
        my_managed = self.env['hr.employee'].sudo().search(domain_managed)

        # Target employees for leave counts
        target_employee_ids = list(set(my_managed.ids))
        if own_emp_id and own_emp_id not in target_employee_ids:
            target_employee_ids.append(own_emp_id)

        # 1. leaves_to_approve — pending for Manager (confirm) + Supervisor (validate1)
        manager_pending = self.env['hr.leave'].sudo().search([
            '|',
            ('employee_id.parent_id.user_id', '=', uid),
            ('employee_id.leave_manager_id', '=', uid),
            ('state', '=', 'confirm')
        ])
        leaves_to_approve_ids = list(set(manager_pending.ids))
        if has_supervisor:
            supervisor_pending = self.env['hr.leave'].sudo().search([
                ('employee_id.supervisor_id.user_id', '=', uid),
                ('state', '=', 'validate1')
            ])
            leaves_to_approve_ids = list(set(leaves_to_approve_ids + supervisor_pending.ids))
        leaves_to_approve = len(leaves_to_approve_ids)

        # 2. leaves_alloc_req / job_applications counts
        leaves_alloc_req = self.env['hr.leave.allocation'].sudo().search_count([
            ('state', 'in', ['confirm', 'validate1']),
            ('employee_id', 'in', target_employee_ids)
        ])
        is_hr = self.env.user.has_group('hr_holidays.group_hr_holidays_user') or self.env.user.has_group('hr_holidays.group_hr_holidays_manager')
        can_use_requisition = (
            self.env.user.has_group('dsl_general_requisition.group_requisition_user')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_dept_manager')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        )
        can_approve_requisition = (
            self.env.user.has_group('dsl_general_requisition.group_requisition_dept_manager')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        )
        team_employee_count = self.env['hr.employee'].sudo().search_count([
            ('parent_id.user_id', '=', uid)
        ])
        can_view_team_attendance = bool(team_employee_count)
        pending_requisition_ids = []
        pending_requisition_count = 0
        if 'dsl.general.requisition' in self.env:
            if can_approve_requisition:
                pending_requisitions = self.env['dsl.general.requisition'].sudo().search([
                    ('state', '=', 'confirmed')
                ])
                pending_requisition_ids = pending_requisitions.ids
                pending_requisition_count = len(pending_requisition_ids)
            elif team_employee_count > 0:
                managed_emps = self.env['hr.employee'].sudo().search([('parent_id.user_id', '=', uid)])
                pending_requisitions = self.env['dsl.general.requisition'].sudo().search([
                    ('employee_id', 'in', managed_emps.ids),
                    ('state', '=', 'confirmed')
                ])
                if pending_requisitions:
                    can_approve_requisition = True
                    pending_requisition_ids = pending_requisitions.ids
                    pending_requisition_count = len(pending_requisition_ids)
        if is_hr and 'hr.applicant' in self.env:
            job_applications = self.env['hr.applicant'].sudo().search_count([])
        else:
            job_applications = 0

        # 3. leaves_today (validated leaves for target_employee_ids overlapping today)
        today = fields.Date.today()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())

        leaves_today_records = self.env['hr.leave'].sudo().search([
            ('employee_id', 'in', target_employee_ids),
            ('state', '=', 'validate'),
            ('date_from', '<=', today_end),
            ('date_to', '>=', today_start)
        ])
        leaves_today_ids = leaves_today_records.ids
        leaves_today = [[len(leaves_today_ids)]]

        # 4. leaves_this_month (validated leaves for target_employee_ids overlapping this month)
        first_day = date.today().replace(day=1)
        last_day = (date.today() + relativedelta(months=1, day=1)) - timedelta(1)
        first_day_start = datetime.combine(first_day, datetime.min.time())
        last_day_end = datetime.combine(last_day, datetime.max.time())

        leaves_this_month_records = self.env['hr.leave'].sudo().search([
            ('employee_id', 'in', target_employee_ids),
            ('state', '=', 'validate'),
            ('date_from', '<=', last_day_end),
            ('date_to', '>=', first_day_start)
        ])
        leaves_this_month_ids = leaves_this_month_records.ids
        leaves_this_month = [[len(leaves_this_month_ids)]]

        timesheet_count = self.env['account.analytic.line'].sudo().search_count(
            [('project_id', '!=', False), ('user_id', '=', uid)])
        timesheet_form_view = self.env.ref('hr_timesheet.hr_timesheet_line_form', raise_if_not_found=False)
        timesheet_form_view_id = timesheet_form_view.id if timesheet_form_view else False
        
        if employee:
            sql = """select broad_factor from hr_employee_broad_factor where id =%s"""
            self.env.cr.execute(sql, (employee[0]['id'],))
            result = self.env.cr.dictfetchall()
            broad_factor = result[0]['broad_factor'] if result else 0
            if employee[0].get('birthday'):
                diff = relativedelta(datetime.today(), employee[0]['birthday'])
                age = diff.years
            else:
                age = False
            emp_obj = self.env['hr.employee'].sudo().browse(employee[0]['id'])

            # Determine Joining Date directly from Contract Start Date (date_start)
            contract_start_date = False
            if emp_obj.contract_id and emp_obj.contract_id.date_start:
                contract_start_date = emp_obj.contract_id.date_start
            elif emp_obj.contract_ids:
                running_contracts = emp_obj.contract_ids.filtered(lambda c: c.state in ('open', 'running') and c.date_start)
                if running_contracts:
                    contract_start_date = running_contracts[0].date_start
                else:
                    active_contracts = emp_obj.contract_ids.filtered(lambda c: c.state != 'cancel' and c.date_start).sorted('date_start', reverse=True)
                    if active_contracts:
                        contract_start_date = active_contracts[0].date_start

            # Fallback to first_contract_date or stored joining_date if no contract found
            if not contract_start_date:
                contract_start_date = emp_obj.first_contract_date or getattr(emp_obj, 'joining_date', False) or employee[0].get('joining_date')

            if contract_start_date:
                diff = relativedelta(datetime.today(), contract_start_date)
                years = diff.years
                months = diff.months
                days = diff.days
                experience = '{} years {} months {} days'.format(years, months, days)
                joining_date_val = fields.Date.to_string(contract_start_date)
                if hasattr(emp_obj, 'joining_date') and emp_obj.joining_date != contract_start_date:
                    try:
                        emp_obj.write({'joining_date': contract_start_date})
                    except Exception:
                        pass
            else:
                experience = False
                joining_date_val = False

            if employee:
                # Get active check-in time for attendance timer
                last_attendance = self.env['hr.attendance'].sudo().search([
                    ('employee_id', '=', employee[0]['id']),
                    ('check_out', '=', False)
                ], limit=1, order='check_in desc')
                last_check_in = False
                if last_attendance:
                    last_check_in = fields.Datetime.to_string(last_attendance.check_in)

                daily_work_hours = 8.0
                if emp_obj.resource_calendar_id:
                    daily_work_hours = emp_obj.resource_calendar_id.hours_per_day or 8.0

                data = {
                    'joining_date': joining_date_val,
                    'contract_start_date': joining_date_val,
                    'broad_factor': broad_factor if broad_factor else 0,
                    'leaves_to_approve': leaves_to_approve,
                    'leaves_to_approve_ids': leaves_to_approve_ids,
                    'leaves_today': leaves_today,
                    'leaves_today_ids': leaves_today_ids,
                    'leaves_this_month': leaves_this_month,
                    'leaves_this_month_ids': leaves_this_month_ids,
                    'leaves_alloc_req': leaves_alloc_req,
                    'emp_timesheets': timesheet_count,
                    'job_applications': job_applications,
                    'timesheet_form_view_id': timesheet_form_view_id,
                    'experience': experience,
                    'age': age,
                    'is_manager': is_hr or bool(my_managed),
                    'can_use_requisition': can_use_requisition,
                    'can_approve_requisition': can_approve_requisition,
                    'pending_requisition_ids': pending_requisition_ids,
                    'pending_requisition_count': pending_requisition_count,
                    'can_view_team_attendance': can_view_team_attendance,
                    'team_employee_count': team_employee_count,
                    'last_check_in': last_check_in,
                    'daily_work_hours': daily_work_hours,
                }
                # Fetch Resume Lines if hr_skills is installed
                resume_lines = []
                if 'hr.resume.line' in self.env:
                    resume_lines = self.env['hr.resume.line'].sudo().search_read([('employee_id', '=', employee[0]['id'])], ['name', 'description', 'date_start', 'date_end', 'line_type_id'])
                data['resume_lines'] = resume_lines
                
                # Fetch Dynamic Leave Balances
                # FIX (v18 runtime error): `hr.leave.type.get_employees_days(employee_ids)`
                # no longer exists on v18 - confirmed by the actual server
                # traceback you sent (AttributeError). Odoo replaced the
                # batch dict-returning helper with per-employee context-
                # dependent fields on hr.leave.type itself: `max_leaves`,
                # `leaves_taken`, `remaining_leaves`, `virtual_remaining_leaves`
                # become employee-specific once you set the `employee_id`
                # key in the recordset's context. This is the officially
                # tested pattern (hr_holidays' own test suite reads these
                # same fields the same way), so it's used here instead of a
                # private batch method whose v18 signature/return shape I
                # can't fully verify without a live instance.
                leave_balances = []
                leave_types = self.env['hr.leave.type'].sudo().with_context(
                    employee_id=employee[0]['id']
                ).search([])
                for lt in leave_types:
                    max_l = lt.max_leaves or 0.0
                    taken_l = lt.leaves_taken or 0.0
                    rem_l = lt.virtual_remaining_leaves or 0.0

                    if max_l > 0 or taken_l > 0 or rem_l > 0 or rem_l < 0:
                        leave_balances.append({
                            'name': lt.name,
                            'max_leaves': max_l,
                            'leaves_taken': taken_l,
                            'remaining_leaves': rem_l
                        })
                data['leave_balances'] = leave_balances
                
                # Fetch countries and jobs for edit profile dropdowns
                countries = self.env['res.country'].sudo().search([])
                data['country_list'] = [{'id': c.id, 'name': c.name} for c in countries]
                
                jobs = self.env['hr.job'].sudo().search([])
                data['job_list'] = [{'id': j.id, 'name': j.name} for j in jobs]

                # FIX (v18 runtime error): `hr.employee.work_location` was a
                # plain Char field in old Odoo; modern Odoo replaced it with
                # `work_location_id`, a Many2one to `hr.work.location`
                # (confirmed by the actual write() error you got:
                # ValueError: Invalid field 'work_location' on model
                # 'hr.employee'). search_read() with no explicit field list
                # already returns `work_location_id` as a [id, name] tuple
                # for free (that's why nothing crashed on read - only the
                # write of the old field name crashed). Added a dropdown
                # source list here to match the country/job pattern.
                work_locations = self.env['hr.work.location'].sudo().search([])
                data['work_location_list'] = [{'id': w.id, 'name': w.name} for w in work_locations]
                
                employee[0].update(data)
            return employee
        else:
            return False

    @api.model
    def get_dashboard_attendance_stats(self):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return False

        import pytz
        from datetime import datetime, timedelta, time
        from dateutil.relativedelta import relativedelta

        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        now_utc = datetime.now(pytz.utc).replace(tzinfo=None)
        local_now = pytz.utc.localize(now_utc).astimezone(user_tz)
        local_today = local_now.date()
        
        def local_to_utc(dt_local):
            return dt_local.astimezone(pytz.utc).replace(tzinfo=None)

        start_of_today_local = user_tz.localize(datetime.combine(local_today, time.min))
        end_of_today_local = user_tz.localize(datetime.combine(local_today, time.max))
        start_of_today_utc = local_to_utc(start_of_today_local)
        end_of_today_utc = local_to_utc(end_of_today_local)
        
        start_of_week_local = user_tz.localize(datetime.combine(local_today - timedelta(days=local_today.weekday()), time.min))
        start_of_week_utc = local_to_utc(start_of_week_local)
        
        start_of_month_local = user_tz.localize(datetime.combine(local_today.replace(day=1), time.min))
        start_of_month_utc = local_to_utc(start_of_month_local)
        
        start_of_year_local = user_tz.localize(datetime.combine(local_today.replace(month=1, day=1), time.min))
        start_of_year_utc = local_to_utc(start_of_year_local)

        Attendance = self.env['hr.attendance'].sudo()
        
        def get_hours_and_days(domain):
            records = Attendance.search(domain)
            total = 0.0
            days = set()
            for r in records:
                check_in_local = pytz.utc.localize(r.check_in).astimezone(user_tz).date()
                days.add(check_in_local)
                if r.check_out:
                    total += r.worked_hours
                else:
                    total += (now_utc - r.check_in).total_seconds() / 3600.0
            return total, len(days)

        today_hours, _ = get_hours_and_days([('employee_id', '=', employee.id), ('check_in', '>=', start_of_today_utc), ('check_in', '<=', end_of_today_utc)])
        week_hours, week_days = get_hours_and_days([('employee_id', '=', employee.id), ('check_in', '>=', start_of_week_utc)])
        month_hours, month_days = get_hours_and_days([('employee_id', '=', employee.id), ('check_in', '>=', start_of_month_utc)])
        year_hours, year_days = get_hours_and_days([('employee_id', '=', employee.id), ('check_in', '>=', start_of_year_utc)])
        
        avg_week = week_hours / week_days if week_days else 0.0
        avg_month = month_hours / month_days if month_days else 0.0
        avg_year = year_hours / year_days if year_days else 0.0

        calendar = employee.resource_calendar_id
        standard_hours = calendar.hours_per_day if (calendar and getattr(calendar, 'hours_per_day', 0)) else 8.0
        today_productive = min(today_hours, standard_hours)
        today_extratime = max(0.0, today_hours - standard_hours)

        today_records = Attendance.search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', start_of_today_utc),
            ('check_in', '<=', end_of_today_utc)
        ], order='check_in asc')
        
        today_intervals = []
        for r in today_records:
            in_local = pytz.utc.localize(r.check_in).astimezone(user_tz)
            if r.check_out:
                out_local = pytz.utc.localize(r.check_out).astimezone(user_tz)
                dur = r.worked_hours
                is_current = False
            else:
                out_local = local_now
                dur = max(0.0, (now_utc - r.check_in).total_seconds() / 3600.0)
                is_current = True
            
            in_float = round(in_local.hour + in_local.minute / 60.0 + in_local.second / 3600.0, 4)
            out_float = round(out_local.hour + out_local.minute / 60.0 + out_local.second / 3600.0, 4)
            
            dur_h = int(dur)
            dur_m = int(round((dur - dur_h) * 60))
            if dur_m >= 60:
                dur_h += 1
                dur_m -= 60
            dur_str = f"{dur_h:02d}:{dur_m:02d}"
            
            today_intervals.append({
                'in_str': in_local.strftime('%I:%M %p'),
                'out_str': out_local.strftime('%I:%M %p') if r.check_out else 'Now',
                'in_hour_float': in_float,
                'out_hour_float': out_float,
                'duration_str': dur_str,
                'is_current': is_current,
            })

        # Last 7 days attendance
        last_7_days_start_local = user_tz.localize(datetime.combine(local_today - timedelta(days=6), time.min))
        last_7_days_start_utc = local_to_utc(last_7_days_start_local)
        
        recent_attendances = Attendance.search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', last_7_days_start_utc)
        ], order='check_in desc')

        attendance_log = []
        for r in recent_attendances:
            in_local = pytz.utc.localize(r.check_in).astimezone(user_tz)
            out_local = pytz.utc.localize(r.check_out).astimezone(user_tz) if r.check_out else None
            
            target_weekday = str(in_local.weekday())
            work_hour_from = 0.0
            work_hour_to = 0.0
            
            if calendar:
                attendances_sched = calendar.attendance_ids.filtered(lambda a: a.dayofweek == target_weekday)
                if attendances_sched:
                    work_hour_from = min(attendances_sched.mapped('hour_from'))
                    work_hour_to = max(attendances_sched.mapped('hour_to'))

            is_late = False
            is_early = False
            if work_hour_from > 0:
                in_float = in_local.hour + in_local.minute / 60.0
                if in_float > work_hour_from + 0.25:
                    is_late = True
                    
            if work_hour_to > 0 and out_local:
                out_float = out_local.hour + out_local.minute / 60.0
                if out_float < work_hour_to:
                    is_early = True
                    
            if is_late and is_early:
                human_remark = "Late & Early Out"
            elif is_late:
                human_remark = "Late"
            elif is_early:
                human_remark = "Early Out"
            else:
                human_remark = "On Time"
                
            attendance_log.append({
                'date_str': in_local.strftime('%-d %b, %Y'),
                'day_str': in_local.strftime('%A'),
                'in_time': in_local.strftime('%I:%M %p'),
                'out_time': out_local.strftime('%I:%M %p') if out_local else '',
                'remarks': human_remark
            })

        # My Requests (Leaves)
        Leave = self.env['hr.leave'].sudo()
        my_leaves = Leave.search([('employee_id', '=', employee.id)], order='create_date desc', limit=10)
        requests_log = []
        for l in my_leaves:
            df = getattr(l, 'date_from', None)
            if df:
                if isinstance(df, datetime):
                    df_local = pytz.utc.localize(df).astimezone(user_tz).strftime('%-d %b, %Y')
                else:
                    df_local = df.strftime('%-d %b, %Y')
            else:
                df_local = ''
                
            status_map = dict(l._fields['state'].selection)
            status_str = status_map.get(l.state, l.state) if hasattr(l, 'state') else ''
            
            requests_log.append({
                'type': l.holiday_status_id.name if getattr(l, 'holiday_status_id', None) else '',
                'type_id': l.holiday_status_id.id if getattr(l, 'holiday_status_id', None) else 0,
                'color': getattr(l.holiday_status_id, 'color', 0) if getattr(l, 'holiday_status_id', None) else 0,
                'day': df_local,
                'reason': l.name or '',
                'status': status_str.capitalize() if status_str else ''
            })

        return {
            'today_hours': today_hours,
            'today_productive': today_productive,
            'today_extratime': today_extratime,
            'today_intervals': today_intervals,
            'week_hours': week_hours,
            'month_hours': month_hours,
            'year_hours': year_hours,
            'avg_week': avg_week,
            'avg_month': avg_month,
            'avg_year': avg_year,
            'attendance_log': attendance_log,
            'requests_log': requests_log,
        }

    def _get_attendance_rows_for_employee(self, employee, date_from=None, date_to=None, status_filter='all'):
        import pytz
        from datetime import datetime, timedelta, time

        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        now_utc = datetime.now(pytz.utc).replace(tzinfo=None)
        local_now = pytz.utc.localize(now_utc).astimezone(user_tz)
        local_today = local_now.date()

        def local_to_utc(dt_local):
            return dt_local.astimezone(pytz.utc).replace(tzinfo=None)

        def float_to_time_str(f):
            if not f: return ''
            hours = int(f)
            minutes = int(round((f - hours) * 60))
            if minutes >= 60:
                hours += 1
                minutes -= 60
            period = 'AM'
            if hours >= 12:
                period = 'PM'
                if hours > 12:
                    hours -= 12
            if hours == 0:
                hours = 12
            return "%02d:%02d:00 %s" % (hours, minutes, period)

        calendar = employee.resource_calendar_id
        
        if date_from and date_to:
            start_d = datetime.strptime(date_from, '%Y-%m-%d').date()
            end_d = datetime.strptime(date_to, '%Y-%m-%d').date()
            days_diff = (end_d - start_d).days
            if days_diff < 0: days_diff = 0
            if days_diff > 365: days_diff = 365
            loop_days = [end_d - timedelta(days=i) for i in range(days_diff + 1)]
        else:
            loop_days = [local_today - timedelta(days=i) for i in range(10)]

        public_holidays = self.env['resource.calendar.leaves'].sudo()
        if loop_days:
            range_start_utc = local_to_utc(user_tz.localize(datetime.combine(min(loop_days), time.min)))
            range_end_utc = local_to_utc(user_tz.localize(datetime.combine(max(loop_days), time.max)))
            public_holidays = self.env['resource.calendar.leaves'].sudo().search([
                ('resource_id', '=', False),
                ('date_from', '<=', range_end_utc),
                ('date_to', '>=', range_start_utc),
            ])

        rows = []
        sl = 1
        for target_date in loop_days:
            target_weekday = str(target_date.weekday())
            date_str = target_date.strftime('%d %b %Y')
            schedule_str = '—'
            work_hour_from = 0.0
            work_hour_to = 0.0
            is_weekend = True
            
            if calendar:
                attendances = calendar.attendance_ids.filtered(lambda a: a.dayofweek == target_weekday)
                if attendances:
                    is_weekend = False
                    work_hour_from = min(attendances.mapped('hour_from'))
                    work_hour_to = max(attendances.mapped('hour_to'))
                    schedule_str = "%s - %s" % (float_to_time_str(work_hour_from), float_to_time_str(work_hour_to))

            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = user_tz.localize(datetime.combine(target_date, time.max))
            start_utc = local_to_utc(start_local)
            end_utc = local_to_utc(end_local)

            # Check Global Time Off (Public Holiday - applies to everyone)
            is_holiday = bool(public_holidays.filtered(lambda l: l.date_from <= end_utc and l.date_to >= start_utc))

            att_record = self.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', start_utc),
                ('check_in', '<=', end_utc)
            ], order='check_in asc', limit=1)

            record_status = 'Present'
            late_y_n = "N"
            early_y_n = "N"
            total_h = 0.0

            if att_record:
                in_local = pytz.utc.localize(att_record.check_in).astimezone(user_tz)
                out_local = pytz.utc.localize(att_record.check_out).astimezone(user_tz) if att_record.check_out else None

                in_str = in_local.strftime('%I:%M:%S %p')
                out_str = out_local.strftime('%I:%M:%S %p') if out_local else '—'
                check_in_out = "%s - %s" % (in_str, out_str)

                if att_record.check_out:
                    total_h = att_record.worked_hours
                else:
                    total_h = (now_utc - att_record.check_in).total_seconds() / 3600.0

                h = int(total_h)
                m = int((total_h - h) * 60)
                s = int(((total_h - h) * 60 - m) * 60)
                total_hour_str = "%02d:%02d:%02d" % (h, m, s)

                if work_hour_from > 0:
                    in_float = in_local.hour + in_local.minute / 60.0
                    if in_float > work_hour_from + 0.25:
                        late_y_n = "Y"
                        record_status = 'Late'
                if work_hour_to > 0 and out_local:
                    out_float = out_local.hour + out_local.minute / 60.0
                    if out_float < work_hour_to:
                        early_y_n = "Y"
                        if record_status != 'Late':
                            record_status = 'Early'
                
                status_html = '<span class="ess-badge ess-badge-late">LATE: %s, EARLY: %s</span>' % (late_y_n, early_y_n)
                
                type_map = {
                    'system': 'System',
                    'attendance_device': 'Biometric',
                    'auto': 'Auto',
                    False: '—',
                    '': '—',
                    None: '—'
                }
                
                in_loc = getattr(att_record, 'check_in_location', False)
                out_loc = getattr(att_record, 'check_out_location', False)

                if not in_loc and (
                    getattr(att_record, 'biotime_in_log_id', False)
                    or getattr(att_record, 'biotime_daily_managed', False)
                ):
                    in_loc = 'attendance_device'
                if not out_loc and getattr(att_record, 'biotime_out_log_id', False):
                    out_loc = 'attendance_device'
                
                check_in_type = type_map.get(in_loc, str(in_loc) if in_loc else '—')
                if not in_loc and att_record.check_in: check_in_type = 'System'
                
                check_out_type = type_map.get(out_loc, str(out_loc) if out_loc else '—')
                if not out_loc and att_record.check_out: check_out_type = 'System'

                item = {
                    'sl': sl,
                    'date': date_str,
                    'schedule': schedule_str,
                    'check_in_out': check_in_out,
                    'total_hour': total_hour_str,
                    'status': status_html,
                    'check_in_type': '<span class="ess-badge ess-badge-type">%s</span>' % check_in_type,
                    'check_out_type': '<span class="ess-badge ess-badge-type">%s</span>' % check_out_type,
                    'status_key': record_status,
                    'late': late_y_n == 'Y',
                    'early': early_y_n == 'Y',
                    'total_hour_float': round(total_h, 2),
                }
            else:
                leaves = self.env['hr.leave'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'validate'),
                    ('date_from', '<=', end_utc),
                    ('date_to', '>=', start_utc)
                ])
                if leaves:
                    record_status = 'Leave'
                    status_html = '<span class="ess-badge ess-badge-leave">LEAVE</span>'
                elif is_holiday:
                    record_status = 'Holiday'
                    status_html = '<span class="ess-badge ess-badge-holiday" style="background:#17a2b8; color:white;">HOLIDAY</span>'
                elif is_weekend:
                    record_status = 'Weekend'
                    status_html = '<span class="ess-badge ess-badge-weekend">WEEKEND</span>'
                else:
                    record_status = 'Absent'
                    status_html = '<span class="ess-badge ess-badge-absent">ABSENT</span>'

                item = {
                    'sl': sl,
                    'date': date_str,
                    'schedule': schedule_str,
                    'check_in_out': '—',
                    'total_hour': '00:00:00',
                    'status': status_html,
                    'check_in_type': '—',
                    'check_out_type': '—',
                    'status_key': record_status,
                    'late': False,
                    'early': False,
                    'total_hour_float': 0.0,
                }

            if status_filter != 'all':
                if status_filter == 'Late' and late_y_n == 'N': continue
                if status_filter == 'Early' and early_y_n == 'N': continue
                if status_filter not in ['Late', 'Early'] and record_status != status_filter: continue

            item['sl'] = sl
            sl += 1
            rows.append(item)

        return rows

    def _summarize_attendance_rows(self, rows):
        total_hours = sum(row.get('total_hour_float', 0.0) for row in rows)
        present_days = len([row for row in rows if row.get('status_key') in ('Present', 'Late', 'Early')])
        total_days = len(rows)
        return {
            'total_days': total_days,
            'present_days': present_days,
            'absent_days': len([row for row in rows if row.get('status_key') == 'Absent']),
            'late_days': len([row for row in rows if row.get('late')]),
            'early_days': len([row for row in rows if row.get('early')]),
            'leave_days': len([row for row in rows if row.get('status_key') == 'Leave']),
            'weekend_days': len([row for row in rows if row.get('status_key') == 'Weekend']),
            'holiday_days': len([row for row in rows if row.get('status_key') == 'Holiday']),
            'total_hours': round(total_hours, 2),
            'avg_hours': round(total_hours / present_days, 2) if present_days else 0.0,
        }

    @api.model
    def get_my_attendances(self, date_from=None, date_to=None, status_filter='all'):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return []

        return self._get_attendance_rows_for_employee(employee, date_from, date_to, status_filter)

    @api.model
    def get_team_attendance_employees(self, date_from=None, date_to=None, status_filter='all'):
        uid = self.env.uid
        employees = self.env['hr.employee'].sudo().search([
            ('parent_id.user_id', '=', uid)
        ], order='name')

        employee_lines = []
        team_rows = []
        for idx, employee in enumerate(employees, start=1):
            rows = self._get_attendance_rows_for_employee(employee, date_from, date_to, status_filter)
            summary = self._summarize_attendance_rows(rows)
            team_rows += rows
            employee_lines.append({
                'sl': idx,
                'id': employee.id,
                'name': employee.name or '',
                'department': employee.department_id.name if employee.department_id else '—',
                'job': employee.job_id.name if employee.job_id else '—',
                'work_email': employee.work_email or '—',
                'work_phone': employee.work_phone or employee.mobile_phone or '—',
                'present_days': summary['present_days'],
                'absent_days': summary['absent_days'],
                'late_days': summary['late_days'],
                'avg_hours': summary['avg_hours'],
                'total_hours': summary['total_hours'],
            })

        team_summary = self._summarize_attendance_rows(team_rows)
        team_summary.update({
            'team_members': len(employees),
        })
        return {
            'summary': team_summary,
            'employees': employee_lines,
        }

    @api.model
    def get_team_employee_attendance(self, employee_id, date_from=None, date_to=None, status_filter='all'):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().browse(int(employee_id))
        if not employee.exists() or employee.parent_id.user_id.id != uid:
            return {
                'status': 'error',
                'message': 'Employee not found or not authorized',
                'summary': {},
                'rows': [],
            }

        rows = self._get_attendance_rows_for_employee(employee, date_from, date_to, status_filter)
        return {
            'status': 'success',
            'employee': {
                'id': employee.id,
                'name': employee.name or '',
                'department': employee.department_id.name if employee.department_id else '—',
                'job': employee.job_id.name if employee.job_id else '—',
                'work_email': employee.work_email or '—',
            },
            'summary': self._summarize_attendance_rows(rows),
            'rows': rows,
        }


    @api.model
    def get_upcoming(self):
        cr = self._cr
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)

        cr.execute("""select *, 
        (to_char(dob,'ddd')::int-to_char(now(),'ddd')::int+total_days)%total_days as dif
        from (select he.id, he.name, to_char(he.birthday, 'Month dd') as birthday,
        hj.name as job_id , he.birthday as dob,
        (to_char((to_char(now(),'yyyy')||'-12-31')::date,'ddd')::int) as total_days
        FROM hr_employee he
        left join hr_job hj
        on hj.id = he.job_id
        ) birth
        where (to_char(dob,'ddd')::int-to_char(now(),'DDD')::int+total_days)%total_days between 0 and 15
        order by dif;""")
        birthday = cr.fetchall()
        cr.execute("""select e.name, e.date_begin, e.date_end, rc.name as location , e.is_online 
        from event_event e
        left join res_partner rp
        on e.address_id = rp.id
        left join res_country rc
        on rc.id = rp.country_id
        where (e.active = true or e.active is null)
        and ((e.date_begin >= now()
        and e.date_begin <= now() + interval '15 day')
        or (e.date_end >= now()
        and e.date_end <= now() + interval '15 day'))
        order by e.date_begin """)
        event = cr.fetchall()
        announcement = []
        if employee and 'hr.announcement' in self.env:
            department = employee.department_id
            job_id = employee.job_id
            sql = """select ha.name, ha.announcement_reason
            from hr_announcement ha
            left join hr_employee_announcements hea
            on hea.announcement = ha.id
            left join hr_department_announcements hda
            on hda.announcement = ha.id
            left join hr_job_position_announcements hpa
            on hpa.announcement = ha.id
            where ha.state = 'approved' and 
            ha.date_start <= now()::date and
            ha.date_end >= now()::date and
            (ha.is_announcement = True or
            (ha.is_announcement = False
            and ha.announcement_type = 'employee'
            and hea.employee = %s)""" % employee.id
            if department:
                sql += """ or
                (ha.is_announcement = False and
                ha.announcement_type = 'department'
                and hda.department = %s)""" % department.id
            if job_id:
                sql += """ or
                (ha.is_announcement = False and
                ha.announcement_type = 'job_position'
                and hpa.job_position = %s)""" % job_id.id
            sql += ')'
            cr.execute(sql)
            announcement = cr.fetchall()
        return {
            'birthday': birthday,
            'event': event,
            'announcement': announcement
        }

    @api.model
    def get_dept_employee(self):
        if not (self.env.user.has_group('hr_holidays.group_hr_holidays_user') or self.env.user.has_group('hr_holidays.group_hr_holidays_manager')):
            return []
        cr = self._cr
        cr.execute("""select department_id, hr_department.name,count(*) 
from hr_employee join hr_department on hr_department.id=hr_employee.department_id 
group by hr_employee.department_id,hr_department.name""")
        dat = cr.fetchall()
        data = []
        for i in range(0, len(dat)):
            data.append({'label': dat[i][1], 'value': dat[i][2]})
        return data

    @api.model
    def update_profile_section(self, section, payload):
        """Securely updates the current user's employee record."""
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee not found.'}
            
        if section == 'work_info' or section == 'private_info':
            # Allow updating specifically chosen fields in Personal Details
            # FIX: 'work_location' -> 'work_location_id' (Many2one in
            # modern Odoo, see comment in get_user_employee_details above).
            allowed_fields = ['mobile_phone', 'emergency_contact', 'emergency_phone', 'marital', 'gender', 'country_id', 'job_id', 'work_location_id', 'birthday']
            update_data = {}
            for k, v in payload.items():
                if k in allowed_fields:
                    if k in ['country_id', 'job_id', 'work_location_id']:
                        update_data[k] = int(v) if v else False
                    elif k == 'birthday':
                        update_data[k] = v if v else False
                    else:
                        update_data[k] = v
            employee.sudo().write(update_data)
            return {'status': 'success'}
            
        return {'status': 'error', 'message': 'Unknown section.'}

    @api.model
    def update_profile_image(self, base64_image):
        """Updates the current user's employee profile picture."""
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee not found.'}
        
        try:
            employee.sudo().write({'image_1920': base64_image})
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def get_department_leave(self):
        if not (self.env.user.has_group('hr_holidays.group_hr_holidays_user') or self.env.user.has_group('hr_holidays.group_hr_holidays_manager')):
            return [], []
        month_list = []
        graph_result = []
        for i in range(5, -1, -1):
            last_month = datetime.now() - relativedelta(months=i)
            text = format(last_month, '%B %Y')
            month_list.append(text)
        self.env.cr.execute("""select id, name from hr_leave_type where active=True """)
        leave_types = self.env.cr.dictfetchall()
        leave_type_list = [x['name'] for x in leave_types]
        for month in month_list:
            leave = {}
            for lt in leave_types:
                leave[lt['name']] = 0
            vals = {
                'l_month': month,
                'leave': leave
            }
            graph_result.append(vals)
        sql = """
        SELECT h.id, h.employee_id, h.holiday_status_id, t.name as leave_type_name
             , extract('month' FROM y)::int AS leave_month
             , to_char(y, 'Month YYYY') as month_year
             , GREATEST(y                    , h.date_from) AS date_from
             , LEAST   (y + interval '1 month', h.date_to)   AS date_to
        FROM  (select * from hr_leave where state = 'validate') h
             JOIN hr_leave_type t ON t.id = h.holiday_status_id
             , generate_series(date_trunc('month', date_from::timestamp)
                             , date_trunc('month', date_to::timestamp)
                             , interval '1 month') y
        where date_trunc('month', GREATEST(y , h.date_from)) >= date_trunc('month', now()) - interval '6 month' and
        date_trunc('month', GREATEST(y , h.date_from)) <= date_trunc('month', now())
        and h.holiday_status_id is not null
        """
        self.env.cr.execute(sql)
        results = self.env.cr.dictfetchall()
        leave_lines = []
        for line in results:
            employee = self.sudo().browse(line['employee_id'])
            from_dt = fields.Datetime.from_string(line['date_from'])
            to_dt = fields.Datetime.from_string(line['date_to'])
            days = employee.get_work_days_dashboard(from_dt, to_dt)
            line['days'] = days
            vals = {
                'leave_type': line['leave_type_name'],
                'l_month': line['month_year'],
                'days': days
            }
            leave_lines.append(vals)
        if leave_lines:
            df = pd.DataFrame(leave_lines)
            rf = df.groupby(['l_month', 'leave_type']).sum()
            result_lines = rf.to_dict('index')
            for month in month_list:
                for line in result_lines:
                    if month.replace(' ', '') == line[0].replace(' ', ''):
                        match = list(filter(lambda d: d['l_month'] in [month], graph_result))[0]['leave']
                        type_name = line[1]
                        if match is not None and type_name in match:
                            match[type_name] = result_lines[line]['days']
        for result in graph_result:
            result['l_month'] = result['l_month'].split(' ')[:1][0].strip()[:3] + " " + \
                                result['l_month'].split(' ')[1:2][0]
        return graph_result, leave_type_list

    def get_work_days_dashboard(self, from_datetime, to_datetime, compute_leaves=False, calendar=None, domain=None):
        if not self:
            return 0.0
        try:
            work_days_data = self._get_work_days_data_batch(
                from_datetime, to_datetime, compute_leaves=compute_leaves, calendar=calendar, domain=domain
            )
            return work_days_data.get(self.id, {}).get('days', 0.0)
        except Exception:
            if not from_datetime or not to_datetime:
                return 0.0
            from_d = from_datetime.date() if hasattr(from_datetime, 'date') else from_datetime
            to_d = to_datetime.date() if hasattr(to_datetime, 'date') else to_datetime
            diff = (to_d - from_d).days + 1
            return max(float(diff), 0.0)

    @api.model
    def employee_leave_trend(self):
        leave_lines = []
        month_list = []
        graph_result = []
        for i in range(5, -1, -1):
            last_month = datetime.now() - relativedelta(months=i)
            text = format(last_month, '%B %Y')
            month_list.append(text)
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search_read([('user_id', '=', uid)], limit=1)
        for month in month_list:
            vals = {
                'l_month': month,
                'leave': 0
            }
            graph_result.append(vals)
        sql = """
                SELECT h.id, h.employee_id
                     , extract('month' FROM y)::int AS leave_month
                     , to_char(y, 'Month YYYY') as month_year
                     , GREATEST(y                    , h.date_from) AS date_from
                     , LEAST   (y + interval '1 month', h.date_to)   AS date_to
                FROM  (select * from hr_leave where state = 'validate') h
                     , generate_series(date_trunc('month', date_from::timestamp)
                                     , date_trunc('month', date_to::timestamp)
                                     , interval '1 month') y
                where date_trunc('month', GREATEST(y , h.date_from)) >= date_trunc('month', now()) - interval '6 month' and
                date_trunc('month', GREATEST(y , h.date_from)) <= date_trunc('month', now())
                and h.employee_id = %s
                """
        self.env.cr.execute(sql, (employee[0]['id'],))
        results = self.env.cr.dictfetchall()
        for line in results:
            employee = self.sudo().browse(line['employee_id'])
            from_dt = fields.Datetime.from_string(line['date_from'])
            to_dt = fields.Datetime.from_string(line['date_to'])
            days = employee.get_work_days_dashboard(from_dt, to_dt)
            line['days'] = days
            vals = {
                'l_month': line['month_year'],
                'days': days
            }
            leave_lines.append(vals)
        if leave_lines:
            df = pd.DataFrame(leave_lines)
            rf = df.groupby(['l_month']).sum()
            result_lines = rf.to_dict('index')
            for line in result_lines:
                match = list(filter(lambda d: d['l_month'].replace(' ', '') == line.replace(' ', ''), graph_result))
                if match:
                    match[0]['leave'] = result_lines[line]['days']
        for result in graph_result:
            result['l_month'] = result['l_month'].split(' ')[:1][0].strip()[:3] + " " + \
                                result['l_month'].split(' ')[1:2][0]
        return graph_result

    @api.model
    def join_resign_trends(self):
        if not (self.env.user.has_group('hr_holidays.group_hr_holidays_user') or self.env.user.has_group('hr_holidays.group_hr_holidays_manager')):
            return []
        cr = self._cr
        month_list = []
        join_trend = []
        resign_trend = []
        for i in range(11, -1, -1):
            last_month = datetime.now() - relativedelta(months=i)
            text = format(last_month, '%B %Y')
            month_list.append(text)
        for month in month_list:
            vals = {
                'l_month': month,
                'count': 0
            }
            join_trend.append(vals)
        for month in month_list:
            vals = {
                'l_month': month,
                'count': 0
            }
            resign_trend.append(vals)
        cr.execute('''select to_char(joining_date, 'Month YYYY') as l_month, count(id) from hr_employee 
        WHERE joining_date BETWEEN CURRENT_DATE - INTERVAL '12 months'
        AND CURRENT_DATE + interval '1 month - 1 day'
        group by l_month''')
        join_data = cr.fetchall()
        cr.execute('''select to_char(resign_date, 'Month YYYY') as l_month, count(id) from hr_employee 
        WHERE resign_date BETWEEN CURRENT_DATE - INTERVAL '12 months'
        AND CURRENT_DATE + interval '1 month - 1 day'
        group by l_month;''')
        resign_data = cr.fetchall()

        for line in join_data:
            match = list(filter(lambda d: d['l_month'].replace(' ', '') == line[0].replace(' ', ''), join_trend))
            if match:
                match[0]['count'] = line[1]
        for line in resign_data:
            match = list(filter(lambda d: d['l_month'].replace(' ', '') == line[0].replace(' ', ''), resign_trend))
            if match:
                match[0]['count'] = line[1]
        for join in join_trend:
            join['l_month'] = join['l_month'].split(' ')[:1][0].strip()[:3]
        for resign in resign_trend:
            resign['l_month'] = resign['l_month'].split(' ')[:1][0].strip()[:3]
        graph_result = [{
            'name': 'Join',
            'values': join_trend
        }, {
            'name': 'Resign',
            'values': resign_trend
        }]
        return graph_result

    @api.model
    def get_attrition_rate(self):
        if not (self.env.user.has_group('hr_holidays.group_hr_holidays_user') or self.env.user.has_group('hr_holidays.group_hr_holidays_manager')):
            return []
        month_attrition = []
        monthly_join_resign = self.join_resign_trends()
        month_join = monthly_join_resign[0]['values']
        month_resign = monthly_join_resign[1]['values']
        sql = """
        SELECT (date_trunc('month', CURRENT_DATE))::date - interval '1' month * s.a AS month_start
        FROM generate_series(0,11,1) AS s(a);"""
        self._cr.execute(sql)
        month_start_list = self._cr.fetchall()
        for month_date in month_start_list:
            m_date = month_date[0]
            self._cr.execute("""select count(id), to_char(%s::date, 'Month YYYY') as l_month from hr_employee
            where (resign_date > %s::date or resign_date is null) and joining_date < %s::date
            """, (m_date, m_date, m_date))
            month_emp = self._cr.fetchone()
            # month_emp = (month_emp[0], month_emp[1].split(' ')[:1][0].strip()[:3])
            match_join = \
                list(filter(lambda d: d['l_month'] == month_emp[1].split(' ')[:1][0].strip()[:3], month_join))[0][
                    'count']
            match_resign = \
                list(filter(lambda d: d['l_month'] == month_emp[1].split(' ')[:1][0].strip()[:3], month_resign))[0][
                    'count']
            month_avg = (month_emp[0] + match_join - match_resign + month_emp[0]) / 2
            attrition_rate = (match_resign / month_avg) * 100 if month_avg != 0 else 0
            vals = {
                # 'month': month_emp[1].split(' ')[:1][0].strip()[:3] + ' ' + month_emp[1].split(' ')[-1:][0],
                'month': month_emp[1].split(' ')[:1][0].strip()[:3],
                'attrition_rate': round(float(attrition_rate), 2)
            }
            month_attrition.append(vals)
        return month_attrition

    @api.model
    # RESOLVED (v18 migration): now backed by the "Open HRMS Attendance
    # Regularization" module (attendance.regular / reg.categories).
    # Field/model names matched the original calls exactly; the only
    # discrepancy was the action method names, which this v18 version
    # prefixes with "action_" (submit_reg -> action_submit_reg,
    # regular_approval -> action_regular_approval, regular_rejection ->
    # action_regular_rejection) - fixed at each call site below.
    def get_manual_attendance_data(self):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        
        # Fetch Categories (Types) and Locations
        categories = self.env['reg.categories'].sudo().search([])
        category_list = [{'id': cat.id, 'name': cat.type} for cat in categories]
        locations = self.env['reg.location'].sudo().search([])
        location_list = [{'id': loc.id, 'name': loc.name} for loc in locations]
        
        history_list = []
        if employee:
            requests = self.env['attendance.regular'].sudo().search([('employee_id', '=', employee.id)], order='create_date desc')
            
            # Map state to display string
            state_map = {
                'draft': 'Draft',
                'requested': 'Requested',
                'reject': 'Rejected',
                'approved': 'Approved'
            }
            
            import pytz
            user_tz = pytz.timezone(self.env.user.tz or 'UTC')
            
            for req in requests:
                # Convert UTC dates to local for display
                from_dt = pytz.utc.localize(req.from_date).astimezone(user_tz).strftime('%d %b %Y %I:%M %p') if req.from_date else ''
                to_dt = pytz.utc.localize(req.to_date).astimezone(user_tz).strftime('%d %b %Y %I:%M %p') if req.to_date else ''
                
                history_list.append({
                    'id': req.id,
                    'category': req.reg_category.type if req.reg_category else '',
                    'location': req.location_id.name if req.location_id else '',
                    'reason': req.reg_reason or '',
                    'from_date': from_dt,
                    'to_date': to_dt,
                    'state': state_map.get(req.state_select, req.state_select)
                })
                
        return {
            'categories': category_list,
            'locations': location_list,
            'history': history_list
        }

    @api.model
    def submit_manual_attendance(self, category_id, from_date, to_date, reason, location_id=False):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee not found'}
        if not location_id:
            return {'status': 'error', 'message': 'Location is required'}
            
        import pytz
        from datetime import datetime
        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        
        # Convert the received string times (assumed local) to UTC datetime objects
        # Format from HTML datetime-local is usually 'YYYY-MM-DDTHH:MM'
        try:
            from_dt_local = datetime.strptime(from_date, '%Y-%m-%dT%H:%M')
            to_dt_local = datetime.strptime(to_date, '%Y-%m-%dT%H:%M')
            
            from_dt_utc = user_tz.localize(from_dt_local).astimezone(pytz.utc).replace(tzinfo=None)
            to_dt_utc = user_tz.localize(to_dt_local).astimezone(pytz.utc).replace(tzinfo=None)
        except Exception as e:
            return {'status': 'error', 'message': 'Invalid date format'}
            
        # Create record
        new_req = self.env['attendance.regular'].sudo().create({
            'employee_id': employee.id,
            'reg_category': int(category_id),
            'location_id': int(location_id),
            'from_date': from_dt_utc,
            'to_date': to_dt_utc,
            'reg_reason': reason,
            'state_select': 'draft' # Starts as draft
        })
        
        # Immediately submit it
        new_req.action_submit_reg()
        
        return {'status': 'success'}


    @api.model
    def get_employee_holidays(self):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return []
        
        calendar = employee.resource_calendar_id
        if not calendar:
            calendar = self.env.company.resource_calendar_id
            
        domain = [
            ('resource_id', '=', False),
        ]
        
        leaves = self.env['resource.calendar.leaves'].sudo().search_read(
            domain,
            ['name', 'date_from', 'date_to', 'calendar_id'],
            order='date_from desc'
        )
        return leaves

    @api.model
    def get_manual_attendance_approvals(self):
        uid = self.env.uid
        is_direct_manager = bool(self.env['hr.employee'].sudo().search_count([('parent_id.user_id', '=', uid)]))
        
        if not is_direct_manager:
            return []
            
        domain = [
            ('state_select', '=', 'requested'),
            ('employee_id.parent_id.user_id', '=', uid),
        ]

        requests = self.env['attendance.regular'].sudo().search(domain, order='from_date desc')
        
        data = []
        import pytz
        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        
        for req in requests:
            # Convert UTC times back to user's timezone for display
            from_dt = pytz.utc.localize(req.from_date).astimezone(user_tz)
            to_dt = pytz.utc.localize(req.to_date).astimezone(user_tz)
            
            data.append({
                'id': req.id,
                'employee': req.employee_id.name,
                'category': req.reg_category.type if req.reg_category else 'None',
                'location': req.location_id.name if req.location_id else '',
                'from_date': from_dt.strftime('%d %b %Y %I:%M %p'),
                'to_date': to_dt.strftime('%d %b %Y %I:%M %p'),
                'reason': req.reg_reason or '',
                'state': req.state_select
            })
        return data

    @api.model
    def approve_manual_attendance(self, req_id):
        uid = self.env.uid
        req = self.env['attendance.regular'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        is_direct_manager = req.employee_id.parent_id.user_id.id == uid
        if not is_direct_manager:
            return {'status': 'error', 'message': "Access Denied: Only the employee's Supervisor can approve this request"}
            
        req.action_regular_approval()
        return {'status': 'success'}

    @api.model
    def reject_manual_attendance(self, req_id):
        uid = self.env.uid
        req = self.env['attendance.regular'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        is_direct_manager = req.employee_id.parent_id.user_id.id == uid
        if not is_direct_manager:
            return {'status': 'error', 'message': "Access Denied: Only the employee's Supervisor can reject this request"}
            
        req.action_regular_rejection()
        return {'status': 'success'}

    @api.model
    def get_my_resignations(self):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return []
            
        requests = self.env['hr.resignation'].sudo().search([('employee_id', '=', employee.id)], order='id desc')
        
        result = []
        for req in requests:
            result.append({
                'id': req.id,
                'name': req.name,
                'expected_revealing_date': str(req.expected_revealing_date) if req.expected_revealing_date else '',
                'reason': req.reason or '',
                'state': req.state,
            })
        return result

    @api.model
    def create_resignation(self, expected_revealing_date, reason):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee record not found for the current user.'}
            
        try:
            resignation = self.env['hr.resignation'].sudo().create({
                'employee_id': employee.id,
                'expected_revealing_date': expected_revealing_date,
                'reason': reason,
                'resignation_type': 'resigned',
                # Let onchange triggers or model default handle the rest if possible
                # Wait, joined_date will be populated by onchange or we can set it explicitly:
                'joined_date': employee.joining_date if employee.joining_date else False,
            })
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def delete_my_resignation(self, req_id):
        uid = self.env.uid
        if 'hr.resignation' not in self.env:
            return {'status': 'error', 'message': 'Resignation model not found.'}
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        req = self.env['hr.resignation'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Resignation record not found.'}
        is_hr = self.env.user.has_group('hr.group_hr_user')
        if not is_hr and (not employee or req.employee_id.id != employee.id):
            return {'status': 'error', 'message': 'You can only delete your own resignation request.'}
        if req.state != 'draft':
            return {'status': 'error', 'message': 'Only Draft resignation requests can be deleted.'}
        try:
            req.unlink()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def get_my_timesheets(self, date_from=False, date_to=False, search_query=False, filter_type='today'):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'records': [], 'total_planned': '00:00', 'total_actual': '00:00', 'total_count': 0}

        domain = [('employee_id', '=', employee.id)]
        today = fields.Date.context_today(self)

        if filter_type == 'today':
            domain.append(('date', '=', today))
        elif filter_type == 'week':
            start_week = today - timedelta(days=today.weekday())
            end_week = start_week + timedelta(days=6)
            domain.extend([('date', '>=', start_week), ('date', '<=', end_week)])
        elif filter_type == 'month':
            start_month = today.replace(day=1)
            end_month = (start_month + relativedelta(months=1)) - timedelta(days=1)
            domain.extend([('date', '>=', start_month), ('date', '<=', end_month)])

        if date_from:
            domain.append(('date', '>=', date_from))
        if date_to:
            domain.append(('date', '<=', date_to))
        if search_query:
            q = str(search_query).strip()
            if q:
                domain.extend(['|', '|',
                    ('name', 'ilike', q),
                    ('task_id.name', 'ilike', q),
                    ('project_id.name', 'ilike', q),
                ])

        lines = self.env['account.analytic.line'].sudo().search(domain, order='date desc, id desc')

        has_general_task = 'general_task' in self.env['account.analytic.line']._fields
        has_planned_hour = 'planned_hour' in self.env['account.analytic.line']._fields
        has_achievement = 'achievement' in self.env['account.analytic.line']._fields
        has_so_line = 'so_line' in self.env['account.analytic.line']._fields

        task_type_dict = {}
        if has_general_task:
            task_type_dict = dict(self.env['account.analytic.line']._fields['general_task'].selection)

        records = []
        sum_planned = 0.0
        sum_actual = 0.0

        def fmt_time(val):
            if not val:
                return "00:00"
            is_neg = val < 0
            val = abs(val)
            hours = int(val)
            mins = int(round((val - hours) * 60))
            if mins >= 60:
                hours += 1
                mins = 0
            res = f"{hours:02d}:{mins:02d}"
            return f"-{res}" if is_neg else res

        for l in lines:
            p_hour = (getattr(l, 'planned_hour', 0.0) if has_planned_hour else 0.0) or 0.0
            a_hour = (l.unit_amount or 0.0)
            sum_planned += p_hour
            sum_actual += a_hour

            gt_val = getattr(l, 'general_task', False) if has_general_task else False
            gt_label = task_type_dict.get(gt_val, (gt_val.title() if gt_val else 'Project'))

            achieve = (getattr(l, 'achievement', 0.0) if has_achievement else 0.0) or 0.0
            if not achieve and p_hour > 0:
                achieve = round((100.0 * a_hour) / p_hour, 1)

            emp_img = False
            if l.employee_id and l.employee_id.image_128:
                try:
                    emp_img = l.employee_id.image_128.decode('utf-8')
                except Exception:
                    emp_img = str(l.employee_id.image_128)

            task_display = l.task_id.name if l.task_id else '-'
            if l.task_id and l.task_id.parent_id:
                task_display = f"{l.task_id.parent_id.name} / {l.task_id.name}"

            records.append({
                'id': l.id,
                'date': l.date.strftime('%m/%d/%Y') if l.date else '',
                'date_raw': str(l.date) if l.date else '',
                'employee_id': l.employee_id.id if l.employee_id else False,
                'employee_name': l.employee_id.name if l.employee_id else '',
                'employee_image': emp_img,
                'task_type': gt_val or 'project',
                'task_type_label': gt_label,
                'project_id': l.project_id.id if l.project_id else False,
                'project_name': l.project_id.name if l.project_id else '-',
                'task_id': l.task_id.id if l.task_id else False,
                'task_name': task_display,
                'description': l.name or '',
                'so_line_name': l.so_line.name if (has_so_line and l.so_line) else '',
                'planned_hour_float': p_hour,
                'actual_hour_float': a_hour,
                'planned_hour': fmt_time(p_hour),
                'actual_hour': fmt_time(a_hour),
                'achievement': round(achieve, 1),
            })

        timesheet_form_view = self.env.ref('hr_timesheet.hr_timesheet_line_form', raise_if_not_found=False)
        form_view_id = timesheet_form_view.id if timesheet_form_view else False

        return {
            'records': records,
            'total_planned': fmt_time(sum_planned),
            'total_actual': fmt_time(sum_actual),
            'total_count': len(records),
            'form_view_id': form_view_id,
        }

    @api.model
    def get_timesheet_projects_and_tasks(self):
        """Returns project and task options for timesheet quick create form, restricted to current user"""
        uid = self.env.uid
        user = self.env.user
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)

        default_gen = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        default_val = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        default_gen_id = default_gen.id if default_gen else False
        default_val_id = default_val.id if default_val else False

        # 1. Fetch only active tasks assigned to or created by the logged-in user (including their subtasks)
        task_domain = [
            ('active', '=', True),
            '|', '|', '|', '|',
            ('user_ids', 'in', [uid]),
            ('create_uid', '=', uid),
            ('parent_id.user_ids', 'in', [uid]),
            ('parent_id.create_uid', '=', uid),
            ('child_ids.user_ids', 'in', [uid]),
        ]

        # Exclude stages: 1. Pending, 2. Complete / Done, 3. Scrap
        excluded_stage_domain = [
            '|', '|', '|',
            ('name', 'ilike', 'pending'),
            ('name', 'ilike', 'complete'),
            ('name', 'ilike', 'done'),
            ('name', 'ilike', 'scrap'),
        ]
        excluded_stages = self.env['project.task.type'].sudo().search(excluded_stage_domain)
        if excluded_stages:
            task_domain.extend([
                '|',
                ('stage_id', '=', False),
                ('stage_id', 'not in', excluded_stages.ids),
            ])

        # Also exclude tasks in closed/canceled states
        task_domain.append(('state', 'not in', ['1_done', '1_canceled']))

        has_task_general_task = 'general_task' in self.env['project.task']._fields
        task_fields = ['id', 'name', 'project_id', 'parent_id']
        if has_task_general_task:
            task_fields.append('general_task')

        tasks = self.env['project.task'].sudo().search_read(
            task_domain,
            task_fields,
            order='name',
            limit=2000
        )

        # Ensure parent tasks of any fetched subtasks are included for Task -> Sub Task selection
        fetched_ids = {t['id'] for t in tasks}
        missing_parent_ids = {
            t['parent_id'][0]
            for t in tasks
            if t.get('parent_id') and t['parent_id'][0] not in fetched_ids
        }
        if missing_parent_ids:
            parent_tasks = self.env['project.task'].sudo().search_read(
                [('id', 'in', list(missing_parent_ids)), ('active', '=', True)],
                task_fields,
                order='name',
            )
            tasks.extend(parent_tasks)
            tasks.sort(key=lambda x: (x.get('name') or '').lower())

        formatted_tasks = []
        user_project_ids = set()
        for t in tasks:
            proj_id = t['project_id'][0] if t.get('project_id') else False
            parent_id = t['parent_id'][0] if t.get('parent_id') else False
            raw_gt = t.get('general_task') if has_task_general_task else False

            if raw_gt in ('general', 'valueaddition'):
                task_type = raw_gt
            elif proj_id and default_gen_id and proj_id == default_gen_id:
                task_type = 'general'
            elif proj_id and default_val_id and proj_id == default_val_id:
                task_type = 'valueaddition'
            else:
                task_type = raw_gt or 'project'

            if proj_id and task_type == 'project' and proj_id not in (default_gen_id, default_val_id):
                user_project_ids.add(proj_id)

            formatted_tasks.append({
                'id': t['id'],
                'name': t['name'],
                'project_id': proj_id,
                'parent_id': parent_id,
                'general_task': task_type,
            })

        # 2. Fetch projects: allow_timesheets=True, excluding internal General / Value Addition projects
        # Project must belong to the user (assigned tasks, project manager, creator, or follower/member)
        project_domain = [
            ('allow_timesheets', '=', True),
            ('genera_task_project', '=', False),
            '|', '|', '|',
            ('id', 'in', list(user_project_ids)),
            ('user_id', '=', uid),
            ('create_uid', '=', uid),
            ('message_partner_ids', 'in', [user.partner_id.id]),
        ]

        projects = self.env['project.project'].sudo().search_read(
            project_domain,
            ['id', 'name'],
            order='name'
        )

        return {
            'projects': projects,
            'tasks': formatted_tasks,
            'default_general_project_id': default_gen_id,
            'default_value_addition_project_id': default_val_id,
            'employee_id': employee.id if employee else False,
        }

    @api.model
    def create_my_timesheet(self, values):
        """Creates a timesheet line for the current logged-in employee"""
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee record not found for the current user.'}

        try:
            vals = {
                'employee_id': employee.id,
                'user_id': uid,
                'date': values.get('date') or fields.Date.context_today(self),
                'name': values.get('name') or '/',
                'unit_amount': float(values.get('unit_amount') or 0.0),
            }
            if 'planned_hour' in self.env['account.analytic.line']._fields and values.get('planned_hour'):
                vals['planned_hour'] = float(values.get('planned_hour') or 0.0)

            general_task = values.get('general_task') or 'project'
            if 'general_task' in self.env['account.analytic.line']._fields:
                vals['general_task'] = general_task

            project_id = values.get('project_id')
            if general_task == 'general':
                default_gen = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
                if default_gen:
                    project_id = default_gen.id
            elif general_task == 'valueaddition':
                default_val = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
                if default_val:
                    project_id = default_val.id

            if project_id:
                vals['project_id'] = int(project_id)
            task_id = values.get('subtask_id') or values.get('task_id')
            if task_id:
                vals['task_id'] = int(task_id)

            line = self.env['account.analytic.line'].sudo().create(vals)
            return {'status': 'success', 'id': line.id}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    def _compute_employee_leave_balances_list(self, employee_id):
        leave_balances = []
        leave_types = self.env['hr.leave.type'].sudo().with_context(
            employee_id=employee_id
        ).search([])
        for lt in leave_types:
            max_l = lt.max_leaves or 0.0
            taken_l = lt.leaves_taken or 0.0
            rem_l = lt.virtual_remaining_leaves or 0.0
            if max_l > 0 or taken_l > 0 or rem_l > 0 or rem_l < 0:
                leave_balances.append({
                    'name': lt.name,
                    'max_leaves': max_l,
                    'leaves_taken': taken_l,
                    'remaining_leaves': rem_l,
                })
        return leave_balances

    def _build_leave_vals_from_payload(self, employee, values):
        leave_type_id = values.get('holiday_status_id')
        if not leave_type_id:
            raise ValidationError(_("Please select a Time Off Type."))

        date_from = values.get('request_date_from')
        if not date_from:
            raise ValidationError(_("Please select a valid Start Date."))

        unit_mode = values.get('unit_mode') or 'day'
        vals = {
            'employee_id': employee.id,
            'holiday_status_id': int(leave_type_id),
            'request_date_from': date_from,
        }

        if unit_mode == 'half_day':
            vals.update({
                'request_date_to': date_from,
                'request_unit_half': True,
                'request_unit_hours': False,
                'request_date_from_period': values.get('request_date_from_period') or 'am',
            })
        elif unit_mode == 'hour':
            hour_from = float(values.get('request_hour_from') if values.get('request_hour_from') is not None else 9.0)
            hour_to = float(values.get('request_hour_to') if values.get('request_hour_to') is not None else 17.0)
            if hour_to <= hour_from:
                raise ValidationError(_("'To Hour' must be greater than 'From Hour'."))
            vals.update({
                'request_date_to': date_from,
                'request_unit_half': False,
                'request_unit_hours': True,
                'request_hour_from': hour_from,
                'request_hour_to': hour_to,
            })
        else:
            date_to = values.get('request_date_to') or date_from
            if date_to < date_from:
                raise ValidationError(_("End Date cannot be earlier than Start Date."))
            vals.update({
                'request_date_to': date_to,
                'request_unit_half': False,
                'request_unit_hours': False,
            })

        if 'hr_consider_sandwich_rule' in self.env['hr.leave']._fields:
            if self.env.user.has_group('hr.group_hr_manager') and 'hr_consider_sandwich_rule' in values:
                vals['hr_consider_sandwich_rule'] = bool(values.get('hr_consider_sandwich_rule'))
            else:
                vals['hr_consider_sandwich_rule'] = True

        reason = (values.get('reason') or '').strip()
        if reason:
            vals['name'] = reason

        return vals

    @api.model
    def get_leave_request_form_data(self, date_from=False, date_to=False):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee record not found for the current user.'}

        today_str = fields.Date.context_today(self).strftime('%Y-%m-%d')
        d_from = date_from or today_str
        d_to = date_to or d_from

        leave_types = self.env['hr.leave.type'].with_context(
            employee_id=employee.id,
            default_date_from=d_from,
            default_date_to=d_to,
            holiday_status_display_name=True,
        ).search([
            ('company_id', 'in', [employee.company_id.id, False]),
        ])

        eligible_types = []
        for lt in leave_types:
            if lt.requires_allocation != 'no':
                if not lt.has_valid_allocation:
                    continue
                if not lt.allows_negative and (lt.virtual_remaining_leaves or 0.0) <= 0:
                    continue
            rem = float_utils.float_round(lt.virtual_remaining_leaves or 0.0, precision_digits=2)
            max_l = float_utils.float_round(lt.max_leaves or 0.0, precision_digits=2)
            eligible_types.append({
                'id': lt.id,
                'name': lt.name,
                'display_name': lt.display_name,
                'requires_allocation': lt.requires_allocation,
                'request_unit': lt.request_unit or 'day',
                'remaining_leaves': rem,
                'max_leaves': max_l,
                'support_document': bool(getattr(lt, 'support_document', False)),
                'enable_sick_leave_doc': bool(getattr(lt, 'enable_sick_leave_doc', False)),
                'min_sick_leave_days': float(getattr(lt, 'min_sick_leave_days', 0.0) or 0.0),
            })

        default_hour_from = 9.0
        default_hour_to = 17.0
        cal = employee.resource_calendar_id or employee.company_id.resource_calendar_id
        if cal and cal.attendance_ids:
            default_hour_from = min(cal.attendance_ids.mapped('hour_from'))
            default_hour_to = max(cal.attendance_ids.mapped('hour_to'))

        return {
            'status': 'success',
            'today': today_str,
            'is_hr_manager': self.env.user.has_group('hr.group_hr_manager'),
            'has_sandwich_module': 'hr_consider_sandwich_rule' in self.env['hr.leave']._fields,
            'leave_types': eligible_types,
            'default_hour_from': default_hour_from,
            'default_hour_to': default_hour_to,
        }

    @api.model
    def preview_leave_duration(self, values):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee or not values.get('holiday_status_id') or not values.get('request_date_from'):
            return {
                'status': 'success',
                'duration_display': '--',
                'number_of_days': 0.0,
                'sandwich_applied': False,
                'doc_required': False,
                'show_doc_upload': False,
            }

        try:
            vals = self._build_leave_vals_from_payload(employee, values)
            holiday = self.env['hr.leave'].new(vals)
            holiday._compute_resource_calendar_id()
            holiday._compute_date_from_to()
            holiday._compute_duration()
            if hasattr(holiday, '_compute_duration_display'):
                holiday._compute_duration_display()
            if hasattr(holiday, '_compute_is_sick_leave_doc_required'):
                holiday._compute_is_sick_leave_doc_required()

            duration_display = holiday.duration_display or f"{holiday.number_of_days or 0:g} days"
            return {
                'status': 'success',
                'duration_display': duration_display,
                'number_of_days': holiday.number_of_days or 0.0,
                'sandwich_applied': bool(getattr(holiday, 'sandwich_rule', False)),
                'doc_required': bool(getattr(holiday, 'is_sick_leave_doc_required', False)),
                'show_doc_upload': bool(
                    getattr(holiday, 'leave_type_support_document', False)
                    or getattr(holiday, 'enable_sick_leave_doc', False)
                ),
            }
        except Exception as e:
            msg = e.args[0] if getattr(e, 'args', None) else str(e)
            return {'status': 'error', 'message': msg}

    @api.model
    def submit_my_leave_request(self, values):
        uid = self.env.uid
        employee = self.env['hr.employee'].sudo().search([('user_id', '=', uid)], limit=1)
        if not employee:
            return {'status': 'error', 'message': 'Employee record not found for the current user.'}

        try:
            vals = self._build_leave_vals_from_payload(employee, values)
            attachments_payload = values.get('attachments') or []
            with self.env.cr.savepoint():
                att_ids = []
                for att in attachments_payload:
                    if att.get('datas') and att.get('name'):
                        created_att = self.env['ir.attachment'].sudo().create({
                            'name': att['name'],
                            'datas': att['datas'],
                            'mimetype': att.get('mimetype') or 'application/octet-stream',
                            'res_model': 'hr.leave',
                            'res_id': 0,
                        })
                        att_ids.append(created_att.id)
                if att_ids:
                    vals['supported_attachment_ids'] = [(6, 0, att_ids)]

                leave = self.env['hr.leave'].create(vals)

            leave_balances = self._compute_employee_leave_balances_list(employee.id)
            return {
                'status': 'success',
                'id': leave.id,
                'leave_balances': leave_balances,
            }
        except (UserError, ValidationError, AccessError) as e:
            return {'status': 'error', 'message': e.args[0] if e.args else str(e)}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def get_pending_leave_approvals(self):
        uid = self.env.uid
        has_supervisor = 'supervisor_id' in self.env['hr.employee']._fields
        domain = [
            '|',
            ('employee_id.parent_id.user_id', '=', uid),
            ('employee_id.leave_manager_id', '=', uid),
            ('state', '=', 'confirm')
        ]
        leaves = self.env['hr.leave'].sudo().search(domain, order='date_from desc, id desc')
        if has_supervisor:
            supervisor_pending = self.env['hr.leave'].sudo().search([
                ('employee_id.supervisor_id.user_id', '=', uid),
                ('state', '=', 'validate1')
            ], order='date_from desc, id desc')
            leaves = (leaves | supervisor_pending)

        data = []
        for l in leaves:
            data.append({
                'id': l.id,
                'employee_name': l.employee_id.name if l.employee_id else '-',
                'leave_type': l.holiday_status_id.name if l.holiday_status_id else '-',
                'date_from': l.date_from.strftime('%d %b %Y') if l.date_from else '',
                'date_to': l.date_to.strftime('%d %b %Y') if l.date_to else '',
                'duration': f"{l.number_of_days} Days" if l.number_of_days else f"{l.number_of_hours} Hours",
                'reason': l.name or '-',
                'state': l.state,
            })
        return data

    @api.model
    def approve_leave_request(self, leave_id):
        leave = self.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Record not found'}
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
        leave = self.env['hr.leave'].sudo().browse(int(leave_id))
        if not leave.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            leave.action_refuse()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def get_my_payslip_records(self):
        uid = self.env.uid
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return []
        records = self.env['diu_payroll.salary_apply_approve'].sudo().search(
            [('apply_employee_id.user_id', '=', uid)],
            order='id desc'
        )
        data = []
        for r in records:
            data.append({
                'id': r.id,
                'name': r.name or f"Salary - {r.id}",
                'sheet_name': r.payslip_sheet_id.name if r.payslip_sheet_id else '-',
                'state': r.state,
                'start_date': r.start_date.strftime('%d %b %Y') if r.start_date else '',
                'end_date': r.end_date.strftime('%d %b %Y') if r.end_date else '',
            })
        return data

    @api.model
    def get_payslip_recommendation_records(self):
        uid = self.env.uid
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return []
        records = self.env['diu_payroll.salary_apply_approve'].sudo().search(
            [('approve_employee_id.user_id', '=', uid)],
            order='id desc'
        )
        data = []
        for r in records:
            data.append({
                'id': r.id,
                'name': r.name or f"Salary - {r.id}",
                'employee_name': r.apply_employee_id.name if r.apply_employee_id else '-',
                'sheet_name': r.payslip_sheet_id.name if r.payslip_sheet_id else '-',
                'state': r.state,
                'start_date': r.start_date.strftime('%d %b %Y') if r.start_date else '',
                'end_date': r.end_date.strftime('%d %b %Y') if r.end_date else '',
            })
        return data

    @api.model
    def action_apply_my_payslip(self, record_id):
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return {'status': 'error', 'message': 'Payroll model not found'}
        rec = self.env['diu_payroll.salary_apply_approve'].sudo().browse(int(record_id))
        if not rec.exists():
            return {'status': 'error', 'message': 'Record not found'}
        rec.salary_apply()
        return {'status': 'success'}

    @api.model
    def action_approve_payslip_recommendation(self, record_id):
        if 'diu_payroll.salary_apply_approve' not in self.env:
            return {'status': 'error', 'message': 'Payroll model not found'}
        rec = self.env['diu_payroll.salary_apply_approve'].sudo().browse(int(record_id))
        if not rec.exists():
            return {'status': 'error', 'message': 'Record not found'}
        rec.salary_approve()
        return {'status': 'success'}

    @api.model
    def get_resignation_approvals(self):
        uid = self.env.uid
        if 'hr.resignation' not in self.env:
            return []
        requests = self.env['hr.resignation'].sudo().search([
            ('employee_id.parent_id.user_id', '=', uid),
            ('state', 'in', ['draft', 'confirm'])
        ], order='id desc')
        data = []
        for req in requests:
            data.append({
                'id': req.id,
                'name': req.name,
                'employee_name': req.employee_id.name if req.employee_id else '-',
                'expected_revealing_date': str(req.expected_revealing_date) if req.expected_revealing_date else '',
                'reason': req.reason or '',
                'state': req.state,
            })
        return data

    @api.model
    def approve_employee_resignation(self, req_id):
        if 'hr.resignation' not in self.env:
            return {'status': 'error', 'message': 'Resignation model not found'}
        req = self.env['hr.resignation'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            req.action_approve_resignation()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def reject_employee_resignation(self, req_id):
        if 'hr.resignation' not in self.env:
            return {'status': 'error', 'message': 'Resignation model not found'}
        req = self.env['hr.resignation'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            req.action_reject_resignation()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def get_my_requisitions(self):
        uid = self.env.uid
        if 'dsl.general.requisition' not in self.env:
            return []
        records = self.env['dsl.general.requisition'].sudo().search(
            [('employee_id.user_id', '=', uid)],
            order='requisition_date desc, id desc'
        )
        data = []
        for r in records:
            loc_name = '-'
            if r.hall_location_id:
                loc_name = r.hall_location_id.name
            elif r.destination_location_id:
                loc_name = r.destination_location_id.name

            data.append({
                'id': r.id,
                'name': r.name or _('New'),
                'requisition_date': str(r.requisition_date) if r.requisition_date else '',
                'location_name': loc_name,
                'total_qty_required': r.total_qty_required or 0.0,
                'total_qty_received': r.total_qty_received or 0.0,
                'state': r.state,
                'lines_count': len(r.line_ids),
                'rejection_reason': r.rejection_reason or '',
            })
        return data

    @api.model
    def get_department_requisitions(self):
        uid = self.env.uid
        if 'dsl.general.requisition' not in self.env:
            return []

        can_approve = (
            self.env.user.has_group('dsl_general_requisition.group_requisition_dept_manager')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        )
        if not can_approve:
            managed_emps = self.env['hr.employee'].sudo().search([('parent_id.user_id', '=', uid)])
            if not managed_emps:
                return []
            domain = [('employee_id', 'in', managed_emps.ids), ('state', '=', 'confirmed')]
        else:
            domain = [('state', '=', 'confirmed')]

        records = self.env['dsl.general.requisition'].sudo().search(
            domain,
            order='requisition_date desc, id desc'
        )
        data = []
        for r in records:
            loc_name = '-'
            if r.hall_location_id:
                loc_name = r.hall_location_id.name
            elif r.destination_location_id:
                loc_name = r.destination_location_id.name

            data.append({
                'id': r.id,
                'name': r.name or _('New'),
                'employee_name': r.employee_id.name if r.employee_id else '-',
                'department_name': r.employee_id.department_id.name if (r.employee_id and r.employee_id.department_id) else '-',
                'requisition_date': str(r.requisition_date) if r.requisition_date else '',
                'location_name': loc_name,
                'total_qty_required': r.total_qty_required or 0.0,
                'state': r.state,
                'lines_count': len(r.line_ids),
                'notes': r.notes or '',
            })
        return data

    @api.model
    def action_dept_approve_requisition(self, req_id):
        if 'dsl.general.requisition' not in self.env:
            return {'status': 'error', 'message': 'Requisition model not found'}
        req = self.env['dsl.general.requisition'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            req.action_dept_approve()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def action_dept_reject_requisition(self, req_id, reason=None):
        if 'dsl.general.requisition' not in self.env:
            return {'status': 'error', 'message': 'Requisition model not found'}
        req = self.env['dsl.general.requisition'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            if reason:
                req.write({'rejection_reason': reason})
            req.action_reject()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    @api.model
    def action_confirm_requisition(self, req_id):
        if 'dsl.general.requisition' not in self.env:
            return {'status': 'error', 'message': 'Requisition model not found'}
        req = self.env['dsl.general.requisition'].sudo().browse(int(req_id))
        if not req.exists():
            return {'status': 'error', 'message': 'Record not found'}
        try:
            req.action_confirm()
            return {'status': 'success'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}
    # ===== SELF-LEARNING (E-LEARNING / WEBSITE_SLIDES INTEGRATION) =====

    @api.model
    def get_self_learning_courses(self, *args, **kwargs):
        """Returns eLearning courses for Self-Learning dashboard"""
        if 'slide.channel' not in self.env:
            return {'status': 'not_installed', 'courses': [], 'categories': []}

        # Flexible argument extraction to handle [filter_type, category_id] or legacy [[], filter_type, category_id]
        filter_type = kwargs.get('filter_type')
        category_id = kwargs.get('category_id')

        clean_args = [a for a in args if not isinstance(a, (list, tuple))]
        if filter_type is None and len(clean_args) >= 1:
            filter_type = clean_args[0]
        if category_id is None and len(clean_args) >= 2:
            category_id = clean_args[1]

        if not filter_type or filter_type not in ('self', 'all'):
            filter_type = 'self'

        try:
            user = self.env.user
            partner = user.partner_id

            # 1. Fetch Categories (slide.channel.tag)
            tags = []
            if 'slide.channel.tag' in self.env:
                tag_records = self.env['slide.channel.tag'].sudo().search_read([], ['id', 'name'], order='name')
                tags = [{'id': t['id'], 'name': t['name']} for t in tag_records]

            # 2. Domain for courses
            domain = [('active', '=', True)]
            if 'is_published' in self.env['slide.channel']._fields:
                domain.append(('is_published', '=', True))
            elif 'website_published' in self.env['slide.channel']._fields:
                domain.append(('website_published', '=', True))

            if category_id and category_id != 'all':
                try:
                    cat_id_int = int(category_id)
                    domain.append(('tag_ids', 'in', [cat_id_int]))
                except Exception:
                    pass

            all_channels = self.env['slide.channel'].sudo().search(domain, order='sequence, id desc')

            # 3. User progress and enrollment
            channel_partners = self.env['slide.channel.partner'].sudo().search([
                ('partner_id', '=', partner.id),
                ('channel_id', 'in', all_channels.ids)
            ])
            cp_dict = {cp.channel_id.id: cp for cp in channel_partners}

            courses = []
            for ch in all_channels:
                cp = cp_dict.get(ch.id)
                completion = cp.completion if cp else 0
                completed_slides = cp.completed_slides_count if cp else 0
                is_enrolled = bool(cp)

                # In 'self' mode: if user has enrolled courses, prioritize them;
                # if user hasn't enrolled in anything yet, show all published tutorials so they can start!
                if filter_type == 'self' and not is_enrolled and len(channel_partners) > 0:
                    continue

                has_cover = bool(getattr(ch, 'image_1920', False) or getattr(ch, 'image_1024', False) or getattr(ch, 'image_512', False))
                cover_img = f"/web/image/slide.channel/{ch.id}/image_512" if has_cover else False

                # Extract code or subtitle
                code = False
                if hasattr(ch, 'code') and ch.code:
                    code = ch.code
                elif ch.tag_ids:
                    code = ch.tag_ids[0].name

                name_lower = (ch.name or '').lower()
                icon = 'fa fa-graduation-cap'
                if 'profile' in name_lower or 'employee' in name_lower:
                    icon = 'fa fa-user'
                elif 'attendance' in name_lower or 'time' in name_lower:
                    icon = 'fa fa-clock-o'
                elif 'leave' in name_lower or 'holiday' in name_lower:
                    icon = 'fa fa-calendar'
                elif 'helpdesk' in name_lower or 'ticket' in name_lower:
                    icon = 'fa fa-headphones'
                elif 'settlement' in name_lower or 'resignation' in name_lower:
                    icon = 'fa fa-file-text-o'
                elif 'payroll' in name_lower or 'salary' in name_lower:
                    icon = 'fa fa-money'
                elif 'dashboard' in name_lower or 'hr' in name_lower:
                    icon = 'fa fa-bar-chart'
                elif 'erp' in name_lower or 'doc' in name_lower or 'tree' in name_lower:
                    icon = 'fa fa-book'

                import html
                import re
                desc_text = ""
                raw_desc = ch.description_short or ch.description or ""
                if raw_desc:
                    desc_text = re.sub(r'<[^>]+>', '', str(raw_desc)).strip()
                    desc_text = html.unescape(desc_text)
                if not desc_text:
                    desc_text = f"By this tutorial you will learn about {ch.name}."

                total_s = ch.total_slides or (len(ch.slide_content_ids) if hasattr(ch, 'slide_content_ids') else len(ch.slide_ids))

                courses.append({
                    'id': ch.id,
                    'name': ch.name,
                    'code': code or ch.name,
                    'description': desc_text,
                    'total_slides': total_s,
                    'completion': completion,
                    'completed_slides_count': completed_slides,
                    'cover_img': cover_img,
                    'icon': icon,
                    'is_enrolled': is_enrolled,
                })

            return {
                'status': 'success',
                'courses': courses,
                'categories': tags,
                'filter_type': filter_type,
                'employee_name': user.name,
            }
        except Exception as e:
            _logger.exception("Error in get_self_learning_courses: %s", e)
            return {
                'status': 'error',
                'message': str(e),
                'courses': [],
                'categories': [],
            }

    @api.model
    def get_self_learning_course_lessons(self, *args, **kwargs):
        """Returns sections and lessons for a specific course"""
        if 'slide.channel' not in self.env:
            return {'status': 'error', 'message': 'eLearning module not found'}

        channel_id = kwargs.get('channel_id')
        clean_args = [a for a in args if not isinstance(a, (list, tuple))]
        if channel_id is None and clean_args:
            channel_id = clean_args[0]

        if not channel_id:
            return {'status': 'error', 'message': 'Course ID is required'}

        try:
            channel = self.env['slide.channel'].sudo().browse(int(channel_id))
            if not channel.exists():
                return {'status': 'error', 'message': 'Course not found'}

            partner = self.env.user.partner_id

            # Enforce enrollment if not enrolled yet
            cp = self.env['slide.channel.partner'].sudo().search([
                ('channel_id', '=', channel.id),
                ('partner_id', '=', partner.id)
            ], limit=1)
            if not cp and hasattr(channel, '_action_add_members'):
                try:
                    channel._action_add_members(partner)
                except Exception:
                    pass

            # Slides
            slide_domain = [('channel_id', '=', channel.id), ('active', '=', True)]
            if 'is_published' in self.env['slide.slide']._fields:
                slide_domain.append(('is_published', '=', True))

            slides = self.env['slide.slide'].sudo().search(slide_domain, order='sequence, id asc')

            slide_partners = self.env['slide.slide.partner'].sudo().search([
                ('channel_id', '=', channel.id),
                ('partner_id', '=', partner.id),
                ('completed', '=', True)
            ])
            completed_slide_ids = set(slide_partners.mapped('slide_id.id'))

            import re
            def get_youtube_embed(url, yid=False):
                if yid:
                    return f"https://www.youtube-nocookie.com/embed/{yid}?rel=0&enablejsapi=1"
                if not url:
                    return False
                m = re.search(r'(?:youtu\.be/|youtube(?:-nocookie)?\.com/(?:embed/|v/|shorts/|live/|watch\?v=|watch\?.+&v=))([\w-]{11})', url)
                if m:
                    return f"https://www.youtube-nocookie.com/embed/{m.group(1)}?rel=0&enablejsapi=1"
                vimeo_m = re.search(r'vimeo\.com/(?:channels/(?:\w+/)?|groups/[^/]+/videos/|album/(?:\d+/)?video/|video/|)(\d+)', url)
                if vimeo_m:
                    return f"https://player.vimeo.com/video/{vimeo_m.group(1)}"
                return url

            sections = []
            current_section = {
                'id': 0,
                'name': 'Course Content',
                'is_category': True,
                'lessons': []
            }

            first_lesson = None

            for s in slides:
                if s.is_category:
                    if current_section['lessons']:
                        sections.append(current_section)
                    current_section = {
                        'id': s.id,
                        'name': s.name,
                        'is_category': True,
                        'lessons': []
                    }
                else:
                    is_comp = s.id in completed_slide_ids

                    icon = 'fa fa-file-text-o'
                    if s.slide_category == 'video':
                        icon = 'fa fa-video-camera'
                    elif s.slide_category in ('article', 'document'):
                        icon = 'fa fa-file-text-o'
                    elif s.slide_category == 'quiz':
                        icon = 'fa fa-question-circle'

                    embed_url = False
                    if s.slide_category == 'video':
                        yid = getattr(s, 'youtube_id', False)
                        vurl = getattr(s, 'video_url', False) or getattr(s, 'url', False)
                        embed_url = get_youtube_embed(vurl, yid)

                    html_content = s.html_content or s.description or False

                    lesson_data = {
                        'id': s.id,
                        'name': s.name,
                        'slide_category': s.slide_category or 'document',
                        'icon': icon,
                        'is_completed': is_comp,
                        'embed_url': embed_url,
                        'html_content': html_content,
                        'external_url': getattr(s, 'url', False),
                    }

                    current_section['lessons'].append(lesson_data)
                    if not first_lesson and not is_comp:
                        first_lesson = lesson_data

            if current_section['lessons']:
                sections.append(current_section)

            if not first_lesson and sections and sections[0]['lessons']:
                first_lesson = sections[0]['lessons'][0]

            return {
                'status': 'success',
                'channel_id': channel.id,
                'channel_name': channel.name,
                'sections': sections,
                'first_lesson': first_lesson,
            }
        except Exception as e:
            _logger.exception("Error in get_self_learning_course_lessons: %s", e)
            return {'status': 'error', 'message': str(e)}

    @api.model
    def mark_self_learning_lesson_completed(self, *args, **kwargs):
        """Marks a slide as completed for the current partner and recalculates channel progress"""
        if 'slide.slide' not in self.env:
            return {'status': 'error', 'message': 'eLearning module not found'}

        slide_id = kwargs.get('slide_id')
        clean_args = [a for a in args if not isinstance(a, (list, tuple))]
        if slide_id is None and clean_args:
            slide_id = clean_args[0]

        if not slide_id:
            return {'status': 'error', 'message': 'Invalid slide'}

        try:
            slide = self.env['slide.slide'].sudo().browse(int(slide_id))
            if not slide.exists():
                return {'status': 'error', 'message': 'Slide not found'}

            channel = slide.channel_id
            partner = self.env.user.partner_id

            # Ensure channel membership
            cp = self.env['slide.channel.partner'].sudo().search([
                ('channel_id', '=', channel.id),
                ('partner_id', '=', partner.id)
            ], limit=1)
            if not cp and hasattr(channel, '_action_add_members'):
                try:
                    channel._action_add_members(partner)
                    cp = self.env['slide.channel.partner'].sudo().search([
                        ('channel_id', '=', channel.id),
                        ('partner_id', '=', partner.id)
                    ], limit=1)
                except Exception:
                    pass

            # Mark slide partner completed
            SlidePartner = self.env['slide.slide.partner'].sudo()
            sp = SlidePartner.search([
                ('slide_id', '=', slide.id),
                ('partner_id', '=', partner.id)
            ], limit=1)
            if sp:
                sp.write({'completed': True})
            else:
                SlidePartner.create({
                    'slide_id': slide.id,
                    'channel_id': channel.id,
                    'partner_id': partner.id,
                    'completed': True
                })

            # Recalculate channel partner completion
            if cp:
                total_content = channel.total_slides or len(channel.slide_content_ids) or 1
                completed_count = SlidePartner.search_count([
                    ('channel_id', '=', channel.id),
                    ('partner_id', '=', partner.id),
                    ('completed', '=', True)
                ])
                new_completion = int(round((completed_count * 100.0) / total_content))
                if new_completion > 100:
                    new_completion = 100
                cp.write({
                    'completion': new_completion,
                    'completed_slides_count': completed_count,
                    'member_status': 'completed' if new_completion == 100 else 'ongoing'
                })
                return {
                    'status': 'success',
                    'completed': True,
                    'new_completion': new_completion,
                    'completed_slides_count': completed_count,
                }

            return {'status': 'success', 'completed': True}
        except Exception as e:
            _logger.exception("Error in mark_self_learning_lesson_completed: %s", e)
            return {'status': 'error', 'message': str(e)}


class BroadFactor(models.Model):
    _inherit = 'hr.leave.type'

    emp_broad_factor = fields.Boolean(string="Broad Factor", help="If check it will display in broad factor type")
