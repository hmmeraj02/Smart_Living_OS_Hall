# -*- coding: utf-8 -*-

from collections import defaultdict
from datetime import datetime, time, timedelta
import math
import pytz

from odoo import api, fields, models
from odoo.osv.expression import AND, OR


MAX_DAILY_OVERTIME_HOURS = 3.0
OVERTIME_FLOAT_EPSILON = 1e-6


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    @api.model
    def _dsl_cap_overtime_hours(self, hours):
        """Return only completed full overtime hours, capped at 3 hours/day.

        - Negative or < 1 hour -> 0.0
        - 1h <= hours < 2h     -> 1.0
        - 2h <= hours < 3h     -> 2.0
        - hours >= 3h          -> 3.0
        """
        if not hours or hours <= 0.0:
            return 0.0
        completed_hours = float(math.floor(hours + OVERTIME_FLOAT_EPSILON))
        return min(completed_hours, MAX_DAILY_OVERTIME_HOURS)

    def _dsl_get_local_date(self, employee, dt):
        tz_name = employee._get_tz() or 'UTC'
        tz = pytz.timezone(tz_name)
        dt_val = fields.Datetime.to_datetime(dt)
        if not dt_val.tzinfo:
            dt_val = pytz.utc.localize(dt_val)
        return dt_val.astimezone(tz).date()

    def _dsl_is_weekend_or_public_holiday(self, employee, local_date, prefetched_holidays=None):
        """Return True if local_date is a non-working day (weekend/off-day)
        or a public holiday for the employee.

        Employees working on weekends or public holidays receive a holiday bill
        rather than overtime, so validated overtime must be 0.0 on those days.
        """
        if not employee or not local_date:
            return False

        calendar = employee.resource_calendar_id or employee.company_id.resource_calendar_id
        if not calendar:
            return True

        tz_name = employee._get_tz() or calendar.tz or 'UTC'
        tz = pytz.timezone(tz_name)
        day_start_local = tz.localize(datetime.combine(local_date, time.min))
        day_end_local = tz.localize(datetime.combine(local_date, time.max))

        resource = employee.resource_id
        resource_key = resource.id if resource else False
        work_intervals = calendar._attendance_intervals_batch(
            day_start_local,
            day_end_local,
            resources=resource or None,
            tz=tz,
        )[resource_key]

        # No scheduled working intervals on this day => Weekend / Off-day
        if not work_intervals:
            return True

        # Check global / company / calendar public holidays (resource_id = False)
        day_start_utc = day_start_local.astimezone(pytz.utc).replace(tzinfo=None)
        day_end_utc = day_end_local.astimezone(pytz.utc).replace(tzinfo=None)
        if prefetched_holidays is not None:
            public_holidays = [
                h for h in prefetched_holidays
                if h.date_from and h.date_to
                and (not h.company_id or h.company_id.id == employee.company_id.id)
                and (not h.calendar_id or h.calendar_id.id == calendar.id)
                and h.date_from <= day_end_utc
                and h.date_to >= day_start_utc
            ]
        else:
            public_holidays = self.env['resource.calendar.leaves'].sudo().search([
                ('resource_id', '=', False),
                ('company_id', 'in', [False, employee.company_id.id]),
                ('calendar_id', 'in', [False, calendar.id]),
                ('date_from', '<=', day_end_utc),
                ('date_to', '>=', day_start_utc),
            ])
        for holiday in public_holidays:
            if not holiday.date_from or not holiday.date_to:
                continue
            h_start = pytz.utc.localize(fields.Datetime.to_datetime(holiday.date_from)).astimezone(tz)
            h_end = pytz.utc.localize(fields.Datetime.to_datetime(holiday.date_to)).astimezone(tz)
            if any(h_start < w_end and h_end > w_start for w_start, w_end, _ in work_intervals):
                return True

        return False

    def _dsl_allocate_daily_validated_overtime(self, employee, local_date, day_attendances, prefetched_holidays=None):
        """Return {attendance_id: validated_hours} for a single employee/day."""
        if not day_attendances:
            return {}

        if self._dsl_is_weekend_or_public_holiday(employee, local_date, prefetched_holidays=prefetched_holidays):
            return {att.id: 0.0 for att in day_attendances}

        # Consider attendances in check_in DESC order (matches core hr.attendance)
        ordered = day_attendances.sorted(key=lambda a: (a.check_in or datetime.min, a.id or 0), reverse=True)
        eligible = ordered.filtered(lambda a: a.overtime_status != 'refused' and a.check_out)

        daily_raw_ot = sum(att.overtime_hours for att in eligible)
        remaining_ot = self._dsl_cap_overtime_hours(daily_raw_ot)

        result = {att.id: 0.0 for att in ordered}
        if remaining_ot <= 0.0:
            return result

        for att in eligible:
            if remaining_ot <= 0.0:
                break
            att_capacity = max(att.worked_hours or 0.0, 0.0)
            allocated = min(remaining_ot, att_capacity)
            result[att.id] = allocated
            remaining_ot -= allocated

        return result

    @api.depends('employee_id', 'overtime_status', 'overtime_hours', 'check_in', 'check_out', 'worked_hours')
    def _compute_validated_overtime_hours(self):
        # Group attendances that should be computed by (employee, local_date)
        # so the 3-hour daily cap and full-hour floor apply accurately per day.
        to_compute_by_day = defaultdict(lambda: self.env['hr.attendance'])
        new_records = self.env['hr.attendance']

        for attendance in self:
            company_mode = attendance.employee_id.company_id.attendance_overtime_validation
            if company_mode == 'no_validation':
                if isinstance(attendance.id, models.NewId):
                    continue
                if not attendance.employee_id or not attendance.check_in or not attendance.check_out:
                    attendance.validated_overtime_hours = 0.0
                    continue
                local_date = self._dsl_get_local_date(attendance.employee_id, attendance.check_in)
                to_compute_by_day[(attendance.employee_id, local_date)] |= attendance
            else:
                if attendance.overtime_status == 'refused':
                    attendance.validated_overtime_hours = 0.0
                elif attendance.overtime_status == 'to_approve':
                    if isinstance(attendance.id, models.NewId):
                        new_records |= attendance
                    elif not attendance.employee_id or not attendance.check_in or not attendance.check_out:
                        attendance.validated_overtime_hours = 0.0
                    else:
                        local_date = self._dsl_get_local_date(attendance.employee_id, attendance.check_in)
                        to_compute_by_day[(attendance.employee_id, local_date)] |= attendance
                # When status == 'approved' in 'by_manager' mode, keep existing approved value.

        # Handle unsaved NewId records in 'by_manager' mode without DB queries
        for attendance in new_records:
            if not attendance.employee_id or not attendance.check_in or not attendance.check_out:
                attendance.validated_overtime_hours = 0.0
                continue
            local_date = self._dsl_get_local_date(attendance.employee_id, attendance.check_in)
            if self._dsl_is_weekend_or_public_holiday(attendance.employee_id, local_date):
                attendance.validated_overtime_hours = 0.0
            else:
                attendance.validated_overtime_hours = self._dsl_cap_overtime_hours(attendance.overtime_hours)

        if not to_compute_by_day:
            return

        # Batch prefetch public holidays & same-day attendances to avoid N+1 queries on bulk recompute
        all_dates = [local_date for _emp, local_date in to_compute_by_day]
        all_employee_ids = list({emp.id for emp, _dt in to_compute_by_day})
        min_date = min(all_dates)
        max_date = max(all_dates)
        range_start_utc = datetime.combine(min_date - timedelta(days=1), time.min)
        range_end_utc = datetime.combine(max_date + timedelta(days=1), time.max)

        prefetched_holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('date_from', '<=', range_end_utc),
            ('date_to', '>=', range_start_utc),
        ])

        fetched_atts = self.sudo().search([
            ('employee_id', 'in', all_employee_ids),
            ('check_in', '>=', range_start_utc),
            ('check_in', '<=', range_end_utc),
        ])
        atts_by_emp_day = defaultdict(lambda: self.env['hr.attendance'])
        for att in fetched_atts:
            if att.employee_id and att.check_in:
                att_day = self._dsl_get_local_date(att.employee_id, att.check_in)
                atts_by_emp_day[(att.employee_id, att_day)] |= att

        # Compute persisted records grouped by (employee, local_date)
        for (employee, local_date), batch_atts in to_compute_by_day.items():
            all_day_atts = atts_by_emp_day[(employee, local_date)] | batch_atts
            allocations = self._dsl_allocate_daily_validated_overtime(
                employee,
                local_date,
                all_day_atts,
                prefetched_holidays=prefetched_holidays,
            )
            for att in batch_atts:
                att.validated_overtime_hours = allocations.get(att.id, 0.0)

    def _update_overtime(self, employee_attendance_dates=None):
        if employee_attendance_dates is None:
            employee_attendance_dates = self._get_attendances_dates()
        res = super()._update_overtime(employee_attendance_dates=employee_attendance_dates)
        if employee_attendance_dates:
            domains = []
            for emp, attendance_dates in employee_attendance_dates.items():
                if emp.company_id.attendance_overtime_validation != 'no_validation' or not attendance_dates:
                    continue
                date_domains = [
                    [('check_in', '>=', day_start), ('check_in', '<', day_start + timedelta(hours=24))]
                    for day_start, _day_date in attendance_dates
                ]
                domains.append(AND([[('employee_id', '=', emp.id)], OR(date_domains)]))
            if domains:
                affected = self.search(OR(domains))
                if affected:
                    # Core _update_overtime skips recomputing validated_overtime_hours when it
                    # differs from overtime_hours (which is normal under our floor/cap/holiday rule).
                    self.env.add_to_compute(self._fields['validated_overtime_hours'], affected)
        return res

    @api.model
    def _recompute_all_validated_overtime_hours(self):
        """Recompute validated_overtime_hours for all existing attendances."""
        attendances = self.sudo().with_context(tracking_disable=True).search([])
        if attendances:
            self.env.add_to_compute(self._fields['validated_overtime_hours'], attendances)
            attendances.flush_recordset(['validated_overtime_hours'])
