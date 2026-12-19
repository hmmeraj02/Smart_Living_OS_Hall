# -*- coding: utf-8 -*-
# © 2018-Today Aktiv Software (http://aktivsoftware.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import datetime
import pytz

from odoo import _, api, fields, models


class HolidaysRequest(models.Model):
    _inherit = "hr.leave"

    sandwich_rule = fields.Boolean(
        string="Sandwich Rule",
        compute="_compute_duration",
        store=True,
        copy=False,
        help="Indicates whether Sandwich Rule has been applied on this leave request."
    )
    hr_consider_sandwich_rule = fields.Boolean(
        string="Apply Sandwich Rule",
        default=True,
        copy=False,
        tracking=True,
        help="Check this to include non-working days (week-offs and public holidays) in the leave count as per Sandwich Rule."
    )

    def _calculate_sandwich_days(self):
        """Calculate the count of sandwich days (week offs and public holidays)
        within the leave duration."""
        self.ensure_one()
        if not self.employee_id or not self.date_from or not self.date_to:
            return 0

        calendar_id = (
            self.resource_calendar_id
            or self.employee_id.resource_calendar_id
            or self.company_id.resource_calendar_id
            or self.env.company.resource_calendar_id
        )
        if not calendar_id:
            return 0

        # Working days: '0' = Monday, ..., '6' = Sunday in Odoo attendance_ids
        working_days = set(calendar_id.attendance_ids.mapped('dayofweek'))

        user_tz = pytz.timezone(self.tz or self.env.user.tz or 'UTC')

        if self.request_date_from and self.request_date_to:
            start_date = self.request_date_from
            end_date = self.request_date_to
        else:
            dt_from = pytz.utc.localize(self.date_from) if self.date_from.tzinfo is None else self.date_from
            dt_to = pytz.utc.localize(self.date_to) if self.date_to.tzinfo is None else self.date_to
            start_date = dt_from.astimezone(user_tz).date()
            end_date = dt_to.astimezone(user_tz).date()

        if start_date > end_date:
            return 0

        apply_global_sandwich = calendar_id.apply_sandwich_on_global_leave
        include_public_holidays = bool(self.holiday_status_id.include_public_holidays_in_duration)

        global_leaves_dates = set()
        if apply_global_sandwich and not include_public_holidays:
            global_leaves = self.env['resource.calendar.leaves'].search([
                ('calendar_id', 'in', [False, calendar_id.id]),
                ('resource_id', '=', False),
                ('date_to', '>=', self.date_from),
                ('date_from', '<=', self.date_to),
            ])
            for g_leave in global_leaves:
                g_from = pytz.utc.localize(g_leave.date_from) if g_leave.date_from.tzinfo is None else g_leave.date_from
                g_to = pytz.utc.localize(g_leave.date_to) if g_leave.date_to.tzinfo is None else g_leave.date_to
                g_curr = g_from.astimezone(user_tz).date()
                g_end = g_to.astimezone(user_tz).date()
                while g_curr <= g_end:
                    global_leaves_dates.add(g_curr)
                    g_curr += datetime.timedelta(days=1)

        sandwich_days = 0
        current_date = start_date
        while current_date <= end_date:
            day_str = str(current_date.weekday())
            is_week_off = day_str not in working_days
            is_global_leave = current_date in global_leaves_dates

            if is_week_off or is_global_leave:
                sandwich_days += 1

            current_date += datetime.timedelta(days=1)

        return sandwich_days

    @api.depends(
        'date_from',
        'date_to',
        'resource_calendar_id',
        'holiday_status_id.request_unit',
        'holiday_status_id.include_public_holidays_in_duration',
        'hr_consider_sandwich_rule',
        'employee_id',
    )
    def _compute_duration(self):
        """Override to include sandwich days (weekly offs and global leaves)
        in the leave duration when Sandwich Rule is applied."""
        super()._compute_duration()
        for holiday in self:
            if (
                not holiday.hr_consider_sandwich_rule
                or not holiday.employee_id
                or not holiday.date_from
                or not holiday.date_to
                or holiday.request_unit_half
                or holiday.request_unit_hours
            ):
                holiday.sandwich_rule = False
                continue

            sandwich_days = holiday._calculate_sandwich_days()
            if sandwich_days > 0:
                holiday.sandwich_rule = True
                holiday.number_of_days += sandwich_days
                calendar_id = (
                    holiday.resource_calendar_id
                    or holiday.employee_id.resource_calendar_id
                    or holiday.company_id.resource_calendar_id
                    or holiday.env.company.resource_calendar_id
                )
                hours_per_day = calendar_id.hours_per_day if calendar_id else 8.0
                holiday.number_of_hours += sandwich_days * hours_per_day
            else:
                holiday.sandwich_rule = False

    @api.model
    def get_time_off_dashboard_data(self):
        """Returns data for the Time Off Dashboard."""
        uid = self.env.user.id
        employee = self.env['hr.employee'].search([('user_id', '=', uid)], limit=1)

        data = {
            'leave_balances': [],
            'public_holidays': [],
            'leave_policy': False,
        }

        if employee:
            # 1. Leave Balances - try using existing method or calculate directly
            if hasattr(self, 'get_leave_data_with_allocation'):
                try:
                    today = fields.Date.today()
                    date_from = today.replace(month=1, day=1)
                    date_to = today.replace(month=12, day=31)
                    balances = self.get_leave_data_with_allocation(employee.id, date_from, date_to)
                    for b in balances:
                        data['leave_balances'].append({
                            'leave_type': b.get('name', 'Leave'),
                            'allocated': b.get('allocated_leaves', 0),
                            'used': b.get('number_of_days', 0),
                            'remaining': b.get('remaining_leaves', 0),
                        })
                except Exception:
                    pass

            # Fallback if no balances yet
            if not data['leave_balances']:
                allocations = self.env['hr.leave.allocation'].search([
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'validate'),
                ])
                for alloc in allocations:
                    used = sum(
                        self.search([
                            ('employee_id', '=', employee.id),
                            ('holiday_status_id', '=', alloc.holiday_status_id.id),
                            ('state', '=', 'validate'),
                        ]).mapped('number_of_days')
                    )
                    allocated = alloc.number_of_days_display if hasattr(alloc, 'number_of_days_display') else alloc.number_of_days
                    data['leave_balances'].append({
                        'leave_type': alloc.holiday_status_id.name,
                        'allocated': allocated,
                        'used': used,
                        'remaining': allocated - used,
                    })

            # 2. Public Holidays (Global Leaves)
            if employee.resource_calendar_id:
                cal = employee.resource_calendar_id

                upcoming_holidays = self.env['resource.calendar.leaves'].search([
                    ('calendar_id', '=', cal.id),
                    ('resource_id', '=', False),
                    ('date_from', '>=', fields.Datetime.now()),
                ], order='date_from asc', limit=20)

                for h in upcoming_holidays:
                    duration = max(1, (h.date_to - h.date_from).days + 1)
                    data['public_holidays'].append({
                        'name': h.name,
                        'date_from': h.date_from.strftime('%d %b %Y'),
                        'date_to': h.date_to.strftime('%d %b %Y'),
                        'duration': duration,
                    })

        return data
