# -*- coding: utf-8 -*-

from datetime import datetime
import pytz

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDslOvertimeRule(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tz = pytz.timezone('Asia/Dhaka')
        cls.company = cls.env.company
        cls.company.write({
            'attendance_overtime_validation': 'no_validation',
            'overtime_company_threshold': 0,
            'overtime_employee_threshold': 0,
        })

        # Sunday (6) to Thursday (3): 08:00 - 16:00 (8 hours/day, no lunch break)
        # Friday (4) & Saturday (5): Weekend / Off-day
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Test 8h Sun-Thu Schedule',
            'tz': 'Asia/Dhaka',
            'hours_per_day': 8.0,
            'attendance_ids': [
                (0, 0, {'name': f'Day {dow}', 'dayofweek': str(dow), 'hour_from': 8.0, 'hour_to': 16.0})
                for dow in (6, 0, 1, 2, 3)
            ],
        })

        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Overtime Employee',
            'company_id': cls.company.id,
            'resource_calendar_id': cls.calendar.id,
            'tz': 'Asia/Dhaka',
        })

    def _to_utc_naive(self, year, month, day, hour, minute=0, second=0):
        local_dt = self.tz.localize(datetime(year, month, day, hour, minute, second))
        return local_dt.astimezone(pytz.utc).replace(tzinfo=None)

    def _create_attendance(self, year, month, day, in_h, in_m, out_h, out_m):
        return self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': self._to_utc_naive(year, month, day, in_h, in_m),
            'check_out': self._to_utc_naive(year, month, day, out_h, out_m),
        })

    def test_regular_workday_overtime_floor_and_cap(self):
        # 2026-12-06 is Sunday (working day)
        # 7h 09m worked -> short hours -> 0.0
        att_short = self._create_attendance(2026, 12, 6, 9, 14, 16, 23)
        self.assertEqual(att_short.validated_overtime_hours, 0.0)

        # 2026-12-07 is Monday: 8h 47m worked -> <1h OT -> 0.0
        att_partial = self._create_attendance(2026, 12, 7, 8, 0, 16, 47)
        self.assertEqual(att_partial.validated_overtime_hours, 0.0)

        # 2026-12-08 is Tuesday: 9h 30m worked -> 1.5h OT -> 1.0
        att_9_5 = self._create_attendance(2026, 12, 8, 8, 0, 17, 30)
        self.assertEqual(att_9_5.validated_overtime_hours, 1.0)

        # 2026-12-09 is Wednesday: 10h 00m worked -> 2.0h OT -> 2.0
        att_10 = self._create_attendance(2026, 12, 9, 8, 0, 18, 0)
        self.assertEqual(att_10.validated_overtime_hours, 2.0)

        # 2026-12-10 is Thursday: 11h 00m worked -> 3.0h OT -> 3.0
        att_11 = self._create_attendance(2026, 12, 10, 8, 0, 19, 0)
        self.assertEqual(att_11.validated_overtime_hours, 3.0)

        # 2026-12-13 is Sunday: 13h 18m worked -> 5.3h OT -> capped at 3.0
        att_13 = self._create_attendance(2026, 12, 13, 8, 0, 21, 18)
        self.assertEqual(att_13.validated_overtime_hours, 3.0)

    def test_weekend_and_public_holiday_zero_overtime(self):
        # 2026-12-05 is Saturday (Weekend / Off-day): 8h worked -> 0.0
        att_weekend = self._create_attendance(2026, 12, 5, 15, 0, 23, 0)
        self.assertEqual(att_weekend.validated_overtime_hours, 0.0)

        # 2026-12-16 is Wednesday, make it a Public Holiday
        self.env['resource.calendar.leaves'].create({
            'name': 'Victory Day',
            'company_id': self.company.id,
            'calendar_id': False,
            'resource_id': False,
            'date_from': self._to_utc_naive(2026, 12, 16, 0, 0, 0),
            'date_to': self._to_utc_naive(2026, 12, 16, 23, 59, 59),
        })
        att_holiday = self._create_attendance(2026, 12, 16, 8, 0, 20, 0)
        self.assertEqual(att_holiday.validated_overtime_hours, 0.0)

    def test_checkout_update_recomputes_validated_overtime(self):
        # 2026-12-14 is Monday: initially 9h 30m -> 1.0
        att = self._create_attendance(2026, 12, 14, 8, 0, 17, 30)
        self.assertEqual(att.validated_overtime_hours, 1.0)

        # Update check_out to 10h 30m -> should recompute to 2.0
        att.write({'check_out': self._to_utc_naive(2026, 12, 14, 18, 30)})
        self.assertEqual(att.validated_overtime_hours, 2.0)

        # Update check_out to 12h 00m -> should cap at 3.0
        att.write({'check_out': self._to_utc_naive(2026, 12, 14, 20, 0)})
        self.assertEqual(att.validated_overtime_hours, 3.0)

    def test_report_wizard_overtime_matches_rule(self):
        wizard = self.env['dsl.hr.attendance.report.wizard'].new({})
        sched_in = self.tz.localize(datetime(2026, 12, 6, 8, 0))
        sched_out = self.tz.localize(datetime(2026, 12, 6, 16, 0))

        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=7.5, scheduled_in=sched_in, is_scheduled=True), 0.0)
        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=8.9, scheduled_in=sched_in, is_scheduled=True), 0.0)
        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=9.5, scheduled_in=sched_in, is_scheduled=True), 1.0)
        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=10.0, scheduled_in=sched_in, is_scheduled=True), 2.0)
        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=11.0, scheduled_in=sched_in, is_scheduled=True), 3.0)
        self.assertEqual(wizard._get_overtime_hours([], sched_out, worked_hours=13.5, scheduled_in=sched_in, is_scheduled=True), 3.0)
        # Weekend / Public Holiday (is_scheduled=False) -> 0.0
        self.assertEqual(wizard._get_overtime_hours([], False, worked_hours=10.0, scheduled_in=False, is_scheduled=False), 0.0)
