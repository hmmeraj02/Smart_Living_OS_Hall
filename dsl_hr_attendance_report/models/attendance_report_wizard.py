# -*- coding: utf-8 -*-

import math
from collections import defaultdict
from calendar import monthrange
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DslHrAttendanceReportWizard(models.TransientModel):
    _name = 'dsl.hr.attendance.report.wizard'
    _description = 'Attendance Report Wizard'

    report_type = fields.Selection(
        [
            ('individual', 'Individual Attendance Report'),
            ('monthly', 'Monthly Attendance report'),
        ],
        string='Report Type',
        default='individual',
        required=True,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
    )
    department_ids = fields.Many2many(
        'hr.department',
        string='Departments',
    )
    from_date = fields.Date(
        string='From Date',
        required=True,
        default=lambda self: self._default_from_date(),
    )
    to_date = fields.Date(
        string='To Date',
        required=True,
        default=lambda self: self._default_to_date(),
    )

    def _default_from_date(self):
        today = fields.Date.context_today(self)
        return today.replace(day=1)

    def _default_to_date(self):
        today = fields.Date.context_today(self)
        return today.replace(day=monthrange(today.year, today.month)[1])

    month = fields.Selection([
        ('1', 'January'),
        ('2', 'February'),
        ('3', 'March'),
        ('4', 'April'),
        ('5', 'May'),
        ('6', 'June'),
        ('7', 'July'),
        ('8', 'August'),
        ('9', 'September'),
        ('10', 'October'),
        ('11', 'November'),
        ('12', 'December'),
    ], string='Month', default=lambda self: str(fields.Date.context_today(self).month))

    year = fields.Selection([
        (str(y), str(y)) for y in range(2020, 2036)
    ], string='Year', default=lambda self: str(fields.Date.context_today(self).year))

    @api.onchange('month', 'year', 'report_type')
    def _onchange_month_year(self):
        if self.report_type == 'monthly' and self.month and self.year:
            year_int = int(self.year)
            month_int = int(self.month)
            num_days = monthrange(year_int, month_int)[1]
            self.from_date = datetime(year_int, month_int, 1).date()
            self.to_date = datetime(year_int, month_int, num_days).date()
            self.employee_id = False
        elif self.report_type == 'monthly':
            self.employee_id = False

    @api.constrains('from_date', 'to_date')
    def _check_date_range(self):
        for wizard in self:
            if wizard.from_date and wizard.to_date and wizard.to_date < wizard.from_date:
                raise ValidationError(_('To Date cannot be earlier than From Date.'))

    @api.constrains('report_type', 'employee_id')
    def _check_employee_required_for_individual(self):
        for wizard in self:
            if wizard.report_type == 'individual' and not wizard.employee_id:
                raise ValidationError(_('Employee is required for Individual Attendance Report.'))

    def action_generate_pdf(self):
        self.ensure_one()
        if self.report_type == 'monthly':
            if not self.month or not self.year:
                raise ValidationError(_('Please select Month and Year.'))
            year_int = int(self.year)
            month_int = int(self.month)
            num_days = monthrange(year_int, month_int)[1]
            self.from_date = datetime(year_int, month_int, 1).date()
            self.to_date = datetime(year_int, month_int, num_days).date()
            return self.env.ref(
                'dsl_hr_attendance_report.action_report_monthly_attendance'
            ).report_action(self)
        return self.env.ref(
            'dsl_hr_attendance_report.action_report_individual_attendance'
        ).report_action(self)

    def _get_employee_code(self):
        self.ensure_one()
        employee = self.employee_id
        for field_name in ('employee_id', 'identification_id', 'barcode'):
            if field_name in employee._fields and employee[field_name]:
                return employee[field_name]
        return ''

    def _get_report_period(self):
        self.ensure_one()
        date_from = fields.Date.from_string(self.from_date)
        date_to = fields.Date.from_string(self.to_date)
        return '%s - %s' % (
            date_from.strftime('%d %B %Y'),
            date_to.strftime('%d %B %Y'),
        )

    def _get_generated_metadata(self):
        self.ensure_one()
        generated_on = fields.Datetime.context_timestamp(
            self,
            fields.Datetime.now(),
        )
        return {
            'generated_by': self.env.user.name or '',
            'generated_on': generated_on.strftime('%d %B %Y %I:%M %p'),
        }

    def _get_employee_calendar(self, employee):
        if not employee:
            calendar = self.env.company.resource_calendar_id
            return calendar[:1] if calendar else False

        if 'resource_calendar_ids' in employee._fields and employee.resource_calendar_ids:
            return employee.resource_calendar_ids[:1]

        if employee.resource_calendar_id:
            return employee.resource_calendar_id[:1]

        if 'contract_id' in employee._fields and employee.contract_id and employee.contract_id.resource_calendar_id:
            return employee.contract_id.resource_calendar_id[:1]

        if 'contract_ids' in employee._fields and employee.contract_ids:
            open_contracts = employee.contract_ids.filtered(lambda c: c.state == 'open' and c.resource_calendar_id)
            if open_contracts:
                return open_contracts[0].resource_calendar_id[:1]
            any_contracts = employee.contract_ids.filtered(lambda c: c.resource_calendar_id)
            if any_contracts:
                return any_contracts[0].resource_calendar_id[:1]

        if employee.resource_id and employee.resource_id.calendar_id:
            return employee.resource_id.calendar_id[:1]

        calendar = (employee.company_id and employee.company_id.resource_calendar_id) or self.env.company.resource_calendar_id
        return calendar[:1] if calendar else False

    def _get_report_values_data(self):
        self.ensure_one()
        employee = self.employee_id
        calendar = self._get_employee_calendar(employee)
        tz_name = (calendar and calendar.tz) or employee.tz or self.env.user.tz or 'UTC'
        tz = pytz.timezone(tz_name)

        date_from = fields.Date.from_string(self.from_date)
        date_to = fields.Date.from_string(self.to_date)
        start_local = tz.localize(datetime.combine(date_from, time.min))
        end_local = tz.localize(datetime.combine(date_to, time.max))
        start_utc = start_local.astimezone(pytz.utc).replace(tzinfo=None)
        end_utc = end_local.astimezone(pytz.utc).replace(tzinfo=None)

        company = (employee.company_id or self.env.company).sudo()
        rows = self._get_employee_daily_rows(employee, date_from, date_to)

        scheduled_rows = [r for r in rows if r['scheduled']]
        present_days = sum(1 for r in scheduled_rows if r['has_attendance'])
        leave_days = sum(1 for r in scheduled_rows if not r['has_attendance'] and r['leave_name'])
        absent_days = sum(1 for r in scheduled_rows if not r['has_attendance'] and not r['leave_name'])
        weekend_days = max(len(rows) - len(scheduled_rows), 0)
        late_days = sum(1 for r in scheduled_rows if r['late_minutes'] > 0)
        early_days = sum(1 for r in scheduled_rows if r['early_exit_minutes'] > 0)
        total_late_minutes = int(sum(r['late_minutes'] for r in scheduled_rows))
        total_early_minutes = int(sum(r['early_exit_minutes'] for r in scheduled_rows))
        total_worked_hours = sum(r['working_hours_float'] for r in scheduled_rows)
        total_ot_hours = sum(r['overtime_hours_float'] for r in rows)

        summary = {
            'total_days': len(rows),
            'working_days': len(scheduled_rows),
            'present_days': present_days,
            'absent_days': absent_days,
            'leave_days': leave_days,
            'weekend_days': weekend_days,
            'late_days': late_days,
            'early_days': early_days,
            'total_late_minutes': total_late_minutes,
            'total_early_minutes': total_early_minutes,
            'total_working_hours': self._format_duration(total_worked_hours),
            'total_overtime_hours': self._format_duration(total_ot_hours),
        }

        return {
            'company': company,
            'employee': employee,
            'employee_code': self._get_employee_code(),
            'period': self._get_report_period(),
            'generated': self._get_generated_metadata(),
            'rows': rows,
            'summary': summary,
        }

    def _get_monthly_report_values_data(self):
        self.ensure_one()
        date_from = fields.Date.from_string(self.from_date)
        date_to = fields.Date.from_string(self.to_date)
        company = self.env.company.sudo()
        order = 'employee_id, name' if 'employee_id' in self.env['hr.employee']._fields else 'name'
        
        domain = [
            '|',
            ('company_id', '=', company.id),
            ('company_id', '=', False),
        ]
        if self.department_ids:
            domain.append(('department_id', 'in', self.department_ids.ids))

        employees = self.env['hr.employee'].search(domain, order=order)

        rows = []
        for employee in employees:
            rows.append(self._prepare_monthly_row(employee, date_from, date_to))

        return {
            'company': company,
            'period': self._get_report_period(),
            'generated': self._get_generated_metadata(),
            'rows': rows,
        }

    def _get_employee_daily_rows(self, employee, date_from, date_to):
        calendar = self._get_employee_calendar(employee)
        tz_name = (calendar and calendar.tz) or employee.tz or self.env.user.tz or 'UTC'
        tz = pytz.timezone(tz_name)
        start_local = tz.localize(datetime.combine(date_from, time.min))
        end_local = tz.localize(datetime.combine(date_to, time.max))
        start_utc = start_local.astimezone(pytz.utc).replace(tzinfo=None)
        end_utc = end_local.astimezone(pytz.utc).replace(tzinfo=None)

        schedule_by_day = self._get_schedule_by_day(calendar, employee, start_local, end_local, tz)
        attendance_by_day = self._get_attendance_by_day(employee, start_utc, end_utc, tz)
        leave_by_day = self._get_leave_by_day(employee, date_from, date_to)
        holiday_by_day = self._get_holiday_by_day(start_utc, end_utc, date_from, date_to, tz)

        rows = []
        current_date = date_from
        while current_date <= date_to:
            schedule = schedule_by_day.get(current_date, {})
            attendances = attendance_by_day.get(current_date, [])
            leave_name = leave_by_day.get(current_date)
            holiday_name = holiday_by_day.get(current_date)
            rows.append(self._prepare_day_row(current_date, schedule, attendances, leave_name, calendar, holiday_name=holiday_name))
            current_date += timedelta(days=1)
        return rows

    def _prepare_monthly_row(self, employee, date_from, date_to):
        rows = self._get_employee_daily_rows(employee, date_from, date_to)
        scheduled_rows = [row for row in rows if row['scheduled']]
        present_days = sum(1 for row in scheduled_rows if row['has_attendance'])
        leave_days = sum(1 for row in scheduled_rows if not row['has_attendance'] and row['leave_name'])
        absent_days = sum(
            1 for row in scheduled_rows
            if not row['has_attendance'] and not row['leave_name']
        )
        total_days = (date_to - date_from).days + 1
        scheduled_days = len(scheduled_rows)
        weekend_days = max(total_days - scheduled_days, 0)
        late_days = sum(1 for row in scheduled_rows if row['late_minutes'] > 0)
        early_days = sum(1 for row in scheduled_rows if row['early_exit_minutes'] > 0)
        regular_worked_hours = sum(row['working_hours_float'] for row in scheduled_rows)
        worked_present_days = sum(1 for row in scheduled_rows if row['working_hours_float'] > 0)
        total_overtime_hours = sum(row['overtime_hours_float'] for row in rows)
        avg_hours = regular_worked_hours / worked_present_days if worked_present_days else 0.0

        return {
            'employee_code': self._get_employee_code_for(employee),
            'name': employee.name or '',
            'department': employee.department_id.name or '',
            'work_days': str(scheduled_days),
            'present': present_days,
            'leave': leave_days,
            'absent': absent_days,
            'late_days': late_days,
            'early_days': early_days,
            'avg_hours': self._format_decimal_hours(avg_hours),
            'ot_hours': self._format_decimal_hours(total_overtime_hours),
            'remarks': '',
        }

    def _float_to_time(self, hours):
        if hours >= 24.0:
            return time(23, 59, 59)
        fractional, integral = math.modf(hours)
        minute = int(round(60 * fractional))
        hour = int(integral)
        if minute >= 60:
            hour += 1
            minute = 0
        return time(min(hour, 23), min(minute, 59), 0)

    def _format_float_hour(self, hours):
        if hours is False or hours is None:
            return '-'
        t = self._float_to_time(hours)
        hour = t.hour % 12 or 12
        period = 'AM' if t.hour < 12 else 'PM'
        return '%s:%02d %s' % (hour, t.minute, period)

    def _get_schedule_by_day(self, calendar, employee, start_local, end_local, tz):
        schedule_by_day = defaultdict(lambda: {
            'start': False,
            'end': False,
            'start_str': False,
            'end_str': False,
            'hours': 0.0,
        })
        if not calendar:
            return schedule_by_day

        for attendance in calendar.attendance_ids.filtered(lambda a: not a.display_type):
            weekday = int(attendance.dayofweek)
            current = start_local.date()
            while current <= end_local.date():
                if current.weekday() == weekday:
                    day_schedule = schedule_by_day[current]
                    dt_start = tz.localize(datetime.combine(current, self._float_to_time(attendance.hour_from)))
                    dt_end = tz.localize(datetime.combine(current, self._float_to_time(attendance.hour_to)))
                    
                    if not day_schedule['start'] or dt_start < day_schedule['start']:
                        day_schedule['start'] = dt_start
                        day_schedule['start_str'] = self._format_float_hour(attendance.hour_from)

                    if not day_schedule['end'] or dt_end > day_schedule['end']:
                        day_schedule['end'] = dt_end
                        day_schedule['end_str'] = self._format_float_hour(attendance.hour_to)

                    day_schedule['hours'] += (attendance.hour_to - attendance.hour_from)
                current += timedelta(days=1)

        return schedule_by_day

    def _get_attendance_by_day(self, employee, start_utc, end_utc, tz):
        attendance_by_day = defaultdict(list)
        attendances = self.env['hr.attendance'].search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', start_utc),
            ('check_in', '<=', end_utc),
        ], order='check_in asc')

        for attendance in attendances:
            if not attendance.check_in:
                continue
            local_check_in = pytz.utc.localize(
                fields.Datetime.to_datetime(attendance.check_in)
            ).astimezone(tz)
            day = local_check_in.date()

            local_check_out = False
            if attendance.check_out:
                candidate_out = pytz.utc.localize(
                    fields.Datetime.to_datetime(attendance.check_out)
                ).astimezone(tz)
                # Only accept check_out on the same local calendar day and strictly after check_in
                if candidate_out.date() == day and (candidate_out - local_check_in).total_seconds() >= 60:
                    local_check_out = candidate_out

            worked_hours = (
                (local_check_out - local_check_in).total_seconds() / 3600.0
                if local_check_out else 0.0
            )
            attendance_by_day[day].append({
                'check_in': local_check_in,
                'check_out': local_check_out,
                'worked_hours': worked_hours,
            })

        return attendance_by_day

    def _get_leave_by_day(self, employee, date_from, date_to):
        leave_by_day = {}
        leaves = self.env['hr.leave'].search([
            ('employee_id', '=', employee.id),
            ('state', '=', 'validate'),
            ('request_date_from', '<=', date_to),
            ('request_date_to', '>=', date_from),
        ])

        for leave in leaves:
            leave_start = fields.Date.from_string(leave.request_date_from)
            leave_end = fields.Date.from_string(leave.request_date_to)
            if not leave_start and leave.date_from:
                leave_start = fields.Datetime.to_datetime(leave.date_from).date()
            if not leave_end and leave.date_to:
                leave_end = fields.Datetime.to_datetime(leave.date_to).date()
            if not leave_start or not leave_end:
                continue
            current_date = max(leave_start, date_from)
            last_date = min(leave_end, date_to)
            while current_date <= last_date:
                leave_by_day[current_date] = leave.holiday_status_id.name or _('Leave')
                current_date += timedelta(days=1)

        return leave_by_day

    def _get_holiday_by_day(self, start_utc, end_utc, date_from, date_to, tz):
        holiday_by_day = {}
        search_start = datetime.combine(date_from - timedelta(days=1), time.min)
        search_end = datetime.combine(date_to + timedelta(days=1), time.max)
        holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('date_from', '<=', search_end),
            ('date_to', '>=', search_start),
        ])
        for holiday in holidays:
            if not holiday.date_from or not holiday.date_to:
                continue
            holiday_tz_name = self.env.user.tz or (holiday.create_uid and holiday.create_uid.tz) or 'Asia/Dhaka'
            holiday_tz = pytz.timezone(holiday_tz_name)
            h_start = pytz.utc.localize(
                fields.Datetime.to_datetime(holiday.date_from)
            ).astimezone(holiday_tz).date()
            h_end = pytz.utc.localize(
                fields.Datetime.to_datetime(holiday.date_to)
            ).astimezone(holiday_tz).date()
            current_date = max(h_start, date_from)
            last_date = min(h_end, date_to)
            while current_date <= last_date:
                holiday_by_day[current_date] = holiday.name or _('Public Holiday')
                current_date += timedelta(days=1)
        return holiday_by_day

    def _prepare_day_row(self, day, schedule, attendances, leave_name, calendar, holiday_name=None):
        check_ins = [item['check_in'] for item in attendances if item.get('check_in')]
        first_check_in = min(check_ins) if check_ins else False

        valid_out_candidates = []
        if first_check_in:
            for item in attendances:
                for key in ('check_in', 'check_out'):
                    ts = item.get(key)
                    if ts and ts.date() == day and (ts - first_check_in).total_seconds() >= 60:
                        valid_out_candidates.append(ts)
        last_check_out = max(valid_out_candidates) if valid_out_candidates else False

        scheduled_in = schedule.get('start')
        scheduled_out = schedule.get('end')
        is_scheduled = bool((scheduled_in or scheduled_out) and not holiday_name)

        worked_hours = self._sum_worked_hours(attendances, first_check_in=first_check_in, last_check_out=last_check_out)
        if is_scheduled:
            late_minutes = self._get_late_minutes(first_check_in, scheduled_in, calendar)
            early_exit_minutes = self._get_positive_minutes(scheduled_out, last_check_out)
        else:
            late_minutes = 0
            early_exit_minutes = 0

        overtime_hours = self._get_overtime_hours(
            attendances,
            scheduled_out,
            worked_hours=worked_hours,
            scheduled_in=scheduled_in,
            is_scheduled=is_scheduled,
        )

        remarks = '-'
        if leave_name and not attendances:
            remarks = leave_name
        elif holiday_name:
            remarks = holiday_name
        elif not scheduled_in and not scheduled_out:
            remarks = 'Weekend'

        return {
            'date': day.strftime('%d %b'),
            'day': day.strftime('%a'),
            'scheduled_in': schedule.get('start_str') or '-',
            'scheduled_out': schedule.get('end_str') or '-',
            'check_in': self._format_time(first_check_in),
            'check_out': self._format_time(last_check_out),
            'working_hours': self._format_duration(worked_hours),
            'late_minutes': int(late_minutes),
            'early_exit_minutes': int(early_exit_minutes),
            'overtime_hours': self._format_duration(overtime_hours),
            'remarks': remarks,
            'scheduled': is_scheduled,
            'has_attendance': bool(attendances),
            'leave_name': leave_name or '',
            'holiday_name': holiday_name or '',
            'working_hours_float': worked_hours,
            'overtime_hours_float': overtime_hours,
        }

    def _sum_worked_hours(self, attendances, first_check_in=False, last_check_out=False):
        if first_check_in and last_check_out and last_check_out > first_check_in:
            return (last_check_out - first_check_in).total_seconds() / 3600.0
        if first_check_in and not last_check_out:
            return 0.0
        check_ins = [item['check_in'] for item in attendances if item.get('check_in')]
        if not check_ins:
            return 0.0
        earliest_in = min(check_ins)
        day = earliest_in.date()
        candidates = [
            ts for item in attendances
            for ts in (item.get('check_in'), item.get('check_out'))
            if ts and ts.date() == day and (ts - earliest_in).total_seconds() >= 60
        ]
        if not candidates:
            return 0.0
        return (max(candidates) - earliest_in).total_seconds() / 3600.0

    def _get_overtime_hours(self, attendances, scheduled_out, worked_hours=None, scheduled_in=False, is_scheduled=True):
        if worked_hours is None:
            worked_hours = self._sum_worked_hours(attendances)
        if not worked_hours or worked_hours <= 0.0:
            return 0.0
        if not is_scheduled:
            # Weekend / Off-Day or Public Holiday: holiday bill applies, no overtime
            return 0.0
        if not scheduled_in or not scheduled_out or scheduled_out <= scheduled_in:
            return 0.0
        scheduled_hours = (scheduled_out - scheduled_in).total_seconds() / 3600.0
        raw_overtime = worked_hours - scheduled_hours
        if raw_overtime <= 0.0:
            return 0.0
        return self.env['hr.attendance']._dsl_cap_overtime_hours(raw_overtime)

    def _get_positive_minutes(self, later, earlier):
        if not later or not earlier or later <= earlier:
            return 0
        return (later - earlier).total_seconds() // 60

    def _get_late_minutes(self, check_in, scheduled_in, calendar):
        if not check_in or not scheduled_in:
            return 0
        late_start = scheduled_in + timedelta(minutes=self._get_late_buffer_minutes(calendar))
        if check_in <= late_start:
            return 0
        return (check_in - late_start).total_seconds() // 60

    def _get_late_buffer_minutes(self, calendar):
        if calendar:
            for field_name in ('late_check_in_buffer', 'late_checkin_buffer'):
                if field_name in calendar._fields and calendar[field_name]:
                    return calendar[field_name]
        return 15

    def _format_time(self, value):
        if not value:
            return '-'
        hour = value.hour % 12 or 12
        period = 'AM' if value.hour < 12 else 'PM'
        return '%s:%02d %s' % (hour, value.minute, period)

    def _format_duration(self, hours):
        if not hours:
            return '0'
        total_minutes = int(round(hours * 60))
        hour_value = total_minutes // 60
        minute_value = total_minutes % 60
        if minute_value:
            return '%s:%02d' % (hour_value, minute_value)
        return str(hour_value)

    def _format_decimal_hours(self, hours):
        if not hours:
            return '0'
        value = round(hours, 1)
        if value == int(value):
            return str(int(value))
        return '%.1f' % value

    def _get_employee_code_for(self, employee):
        for field_name in ('employee_id', 'identification_id', 'barcode'):
            if field_name in employee._fields and employee[field_name]:
                return employee[field_name]
        return ''


class ReportIndividualAttendance(models.AbstractModel):
    _name = 'report.dsl_hr_attendance_report.report_individual_attendance'
    _description = 'Individual Attendance Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        wizard = self.env['dsl.hr.attendance.report.wizard'].browse(docids).ensure_one()
        report_data = wizard._get_report_values_data()
        return {
            'doc_ids': docids,
            'doc_model': 'dsl.hr.attendance.report.wizard',
            'docs': wizard,
            'data': report_data,
        }


class ReportMonthlyAttendance(models.AbstractModel):
    _name = 'report.dsl_hr_attendance_report.report_monthly_attendance'
    _description = 'Monthly Attendance Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        wizard = self.env['dsl.hr.attendance.report.wizard'].browse(docids).ensure_one()
        report_data = wizard._get_monthly_report_values_data()
        return {
            'doc_ids': docids,
            'doc_model': 'dsl.hr.attendance.report.wizard',
            'docs': wizard,
            'data': report_data,
        }
