# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import _, api, fields, models
from .roster_constants import (
    DAY_BN,
    distribute_ground_stars,
    distribute_rooms_with_star,
    format_date_bn,
    seeded_rng,
    to_bn_num,
)
from .roster_post import FLOOR_POST_TYPES

EPOCH_BASE_ISO = '2026-11-14'


class DslHallCleaningSchedule(models.Model):
    _name = 'dsl.hall.cleaning.schedule'
    _description = 'Hall Monthly Floor Schedule Line'
    _order = 'hall_id, floor_key asc, date asc, id asc'

    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster Period', required=True, ondelete='cascade', index=True)
    hall_id = fields.Many2one('dsl.sl', related='config_id.hall_id', store=True, readonly=True, index=True)
    company_id = fields.Many2one('res.company', related='config_id.company_id', store=True, readonly=True)
    post_id = fields.Many2one('dsl.hall.cleaning.post', string='Floor / Post', ondelete='cascade', index=True)
    floor_key = fields.Char(string='Floor Key', required=True, index=True)
    date = fields.Date(string='Date', required=True, index=True)
    day_index = fields.Integer(string='Day #')
    date_display_bn = fields.Char(string='Date (BN)')
    date_short_bn = fields.Char(string='Short Date (BN)')
    day_name_en = fields.Char(string='Day (EN)')
    day_name_bn = fields.Char(string='Day (BN)')
    week_number = fields.Integer(string='Week #')
    morning_rooms = fields.Char(string='Regular Rooms')
    star_room = fields.Char(string='★ Star Room (Fans & Windows)')
    is_weekly_off = fields.Boolean(string='Weekly Off?')
    active_worker_name = fields.Char(string='Assigned Worker (EN)')
    active_worker_name_bn = fields.Char(string='Assigned Worker (BN)')
    active_worker_id_code = fields.Char(string='Worker ID')
    substitute_note_bn = fields.Char(string='Note / Substitute (BN)')
    substitute_note = fields.Char(string='Note / Substitute (EN)')
    special_task_bn = fields.Char(string='Special Task (BN)')
    special_task = fields.Char(string='Special Task (EN)')

    @api.model
    def generate_all_floor_schedules(self, config):
        """Dynamically generate monthly floor schedules for ALL floors of config.hall_id."""
        start = config.roster_start_date
        end = config.roster_end_date
        if not start or not end or end < start or not config.hall_id:
            return

        dates_meta = []
        cur = start
        idx = 1
        while cur <= end:
            day_en = cur.strftime('%A')
            dates_meta.append({
                'date': cur,
                'day_index': idx,
                'date_iso': cur.isoformat(),
                'date_display_bn': format_date_bn(cur, full_month=True, with_year=True),
                'date_short_bn': format_date_bn(cur, full_month=False, with_year=False),
                'day_name_en': day_en,
                'day_name_bn': DAY_BN.get(day_en, day_en),
                'week_number': ((idx - 1) // 7) + 1,
            })
            cur += timedelta(days=1)
            idx += 1

        hall = config.hall_id
        floor_posts = self.env['dsl.hall.cleaning.post'].search([
            ('hall_id', '=', hall.id),
            ('post_type', 'in', list(FLOOR_POST_TYPES)),
            ('active', '=', True),
        ], order='sequence asc')

        staff_by_post = {
            s.post_id.id: s
            for s in self.env['dsl.hall.cleaning.staff'].search([('hall_id', '=', hall.id), ('active', '=', True)])
            if s.post_id
        }
        staff_by_fk = {
            s.floor_key: s
            for s in self.env['dsl.hall.cleaning.staff'].search([('hall_id', '=', hall.id), ('active', '=', True)])
        }

        self.search([('config_id', '=', config.id)]).unlink()
        vals_list = []
        num_days = len(dates_meta)
        epoch_dt = fields.Date.from_string(EPOCH_BASE_ISO)

        for post in floor_posts:
            fk = post.code
            staff = staff_by_post.get(post.id) or staff_by_fk.get(fk)
            rooms = post.get_rooms_list(lang='bn')
            if post.post_type == 'ground':
                g_stars = distribute_ground_stars(rooms, dates_meta)
                reg_rooms_map, star_rooms_map = None, None
            else:
                try:
                    fnum = int(fk)
                    offset = ((fnum - 1) * 7) % max(1, len(rooms))
                except (TypeError, ValueError):
                    offset = 0
                reg_per_day = 1 if post.post_type == 'floor_1' else 3
                reg_rooms_map, star_rooms_map = distribute_rooms_with_star(rooms, num_days, reg_per_day, offset)
                g_stars = None

            for d_idx, dm in enumerate(dates_meta):
                days_since_epoch = max(0, (dm['date'] - epoch_dt).days)
                is_off = bool(staff and staff.weekly_off == dm['day_name_en'])
                is_swap = bool(config.enable_weekly_swap and dm['week_number'] % 2 == 0)
                worker_bn = staff.name_bn if staff else 'নির্ধারিত কর্মী'
                worker_en = staff.name if staff else 'Assigned Cleaner'
                worker_id = staff.employee_id_code if staff else ''
                note_bn = 'নিয়মিত দায়িত্ব'
                note_en = 'Regular Duty'

                if staff:
                    if is_off:
                        worker_bn = staff.designated_substitute_bn or 'বদলি কর্মী'
                        worker_en = staff.designated_substitute or 'Substitute'
                        worker_id = staff.substitute_id_code or ''
                        note_bn = f"সাপ্তাহিক ছুটি ({staff.name_bn}) — বদলি দায়িত্ব: {worker_bn}"
                        note_en = f"Weekly Off ({staff.name}) — Relief: {worker_en}"
                    elif is_swap and dm['day_name_en'] != 'Friday':
                        note_bn = f"সাপ্তাহিক দায়িত্ব সমন্বয় রোটেশন (সপ্তাহ-{to_bn_num(dm['week_number'])})"
                        note_en = f"Weekly Coordination Swap (Week {dm['week_number']})"

                if post.post_type == 'ground':
                    is_dustbin = dm['day_name_en'] in ('Sunday', 'Wednesday')
                    star_r = g_stars[d_idx] or ''
                    morning_r = [r for r in rooms if r != star_r]
                    special_bn = (
                        'সকাল ০৯:৩০–১১:১০: কমন ডাস্টবিন এলাকা (সামনের ও পেছনের কর্মীর সাথে)'
                        if is_dustbin
                        else 'মূল প্রবেশপথ লবি ও অভ্যর্থনা কক্ষ পরিপাটি রাখা'
                    )
                    special_en = (
                        '09:30–11:10: Common Dustbin Area (with Exterior Front & Back)'
                        if is_dustbin
                        else 'Maintain main entrance lobby & reception'
                    )
                elif post.post_type == 'floor_1':
                    star_r = star_rooms_map[d_idx]
                    reg_list = reg_rooms_map[d_idx]
                    daily_zones = ['অফিস-১০১ ও অফিস-১০২', 'অফিস-১০৩, অফিস-১০৪ ও লবি']
                    morning_r = (reg_list[:1] + daily_zones + reg_list[1:]) if reg_list else daily_zones
                    special_bn = 'অফিসের সামনের লবি ও কাচের দরজা পরিপাটি রাখা'
                    special_en = 'Clean 4 admin offices, lobby & glass doors'
                else:
                    star_r = star_rooms_map[d_idx]
                    morning_r = reg_rooms_map[d_idx]
                    if rooms:
                        rack_start = (days_since_epoch % 6) * 5 + 1
                        if rack_start <= len(rooms):
                            rack_end = min(len(rooms), rack_start + 4)
                            r_a, r_b = rooms[rack_start - 1], rooms[rack_end - 1]
                            special_bn = f"জুতার র‍্যাকের বাইরের অংশ (কক্ষ {r_a}–{r_b}) ও পানির ফিল্টার পর্যবেক্ষণ"
                            special_en = f"Shoe racks ({r_a}–{r_b}) & water filter check"
                        else:
                            special_bn = 'জুতার র‍্যাক ও পানির ফিল্টার পর্যবেক্ষণ'
                            special_en = 'Shoe racks & water filter check'
                    else:
                        special_bn = 'নিয়মিত তদারকি'
                        special_en = 'Regular supervision'

                vals_list.append({
                    'config_id': config.id,
                    'post_id': post.id,
                    'floor_key': fk,
                    'date': dm['date'],
                    'day_index': dm['day_index'],
                    'date_display_bn': dm['date_display_bn'],
                    'date_short_bn': dm['date_short_bn'],
                    'day_name_en': dm['day_name_en'],
                    'day_name_bn': dm['day_name_bn'],
                    'week_number': dm['week_number'],
                    'morning_rooms': ', '.join(morning_r),
                    'star_room': star_r,
                    'is_weekly_off': is_off,
                    'active_worker_name': worker_en,
                    'active_worker_name_bn': worker_bn,
                    'active_worker_id_code': worker_id,
                    'substitute_note': note_en,
                    'substitute_note_bn': note_bn,
                    'special_task': special_en,
                    'special_task_bn': special_bn,
                })

        if vals_list:
            self.create(vals_list)


class DslHallCleaningSupervisorLine(models.Model):
    _name = 'dsl.hall.cleaning.supervisor.line'
    _description = 'Daily Supervisor Inspection Schedule & Checklist'
    _order = 'config_id, date asc, id asc'

    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster Period', required=True, ondelete='cascade', index=True)
    hall_id = fields.Many2one('dsl.sl', related='config_id.hall_id', store=True, readonly=True)
    date = fields.Date(string='Date', required=True, index=True)
    day_index = fields.Integer(string='Day #')
    date_display_bn = fields.Char(string='Date (BN)')
    date_short_bn = fields.Char(string='Short Date (BN)')
    day_name_en = fields.Char(string='Day (EN)')
    day_name_bn = fields.Char(string='Day (BN)')
    is_off = fields.Boolean(string='Supervisor Weekly Off?')
    group_key = fields.Selection([('A', 'Group A'), ('B', 'Group B'), ('C', 'Group C')], string='Group')
    inspection_order = fields.Char(string='Shuffled Visit Order (EN)')
    inspection_order_bn = fields.Char(string='Shuffled Visit Order (BN)')
    surprise_post_id = fields.Many2one('dsl.hall.cleaning.post', string='Surprise Point', ondelete='set null')
    surprise_check = fields.Char(string='Surprise Check (EN)')
    surprise_check_bn = fields.Char(string='Surprise Check (BN)')
    # Daily execution checklist
    corridor_ok = fields.Boolean(string='Corridors & Bins Checked')
    washroom_ok = fields.Boolean(string='2 Washroom Zones Clean & Dry')
    room_card_signed = fields.Boolean(string='1 Room Verified & Card Signed')
    stairs_ok = fields.Boolean(string='Stairs & Surprise Point Checked')
    notes = fields.Text(string='Inspection Notes')

    @api.model
    def generate_supervisor_schedule(self, config, off_day='Friday'):
        """Generate seeded shuffled 3-group inspection schedule for config.hall_id."""
        start = config.roster_start_date
        end = config.roster_end_date
        if not start or not end or end < start or not config.hall_id:
            return

        posts = self.env['dsl.hall.cleaning.post'].search([
            ('hall_id', '=', config.hall_id.id),
            ('post_type', 'in', ['ground', 'floor_1', 'residential', 'exterior']),
            ('active', '=', True),
        ], order='sequence asc')

        groups = {
            'A': [p for p in posts if p.inspection_group == 'A'],
            'B': [p for p in posts if p.inspection_group == 'B'],
            'C': [p for p in posts if p.inspection_group == 'C'],
        }
        non_empty_keys = [k for k in ('A', 'B', 'C') if groups[k]]
        if not non_empty_keys and posts:
            groups['A'] = list(posts)
            non_empty_keys = ['A']

        self.search([('config_id', '=', config.id)]).unlink()
        epoch_dt = fields.Date.from_string(EPOCH_BASE_ISO)
        cur = start
        idx = 1
        work_idx = 0
        vals_list = []

        while cur <= end:
            day_en = cur.strftime('%A')
            day_bn = DAY_BN.get(day_en, day_en)
            date_disp_bn = format_date_bn(cur, True, True)
            date_short_bn = format_date_bn(cur, False, False)

            if day_en == off_day or not non_empty_keys:
                vals_list.append({
                    'config_id': config.id,
                    'date': cur,
                    'day_index': idx,
                    'date_display_bn': date_disp_bn,
                    'date_short_bn': date_short_bn,
                    'day_name_en': day_en,
                    'day_name_bn': day_bn,
                    'is_off': True,
                    'group_key': False,
                    'inspection_order': 'Weekly Off',
                    'inspection_order_bn': 'সাপ্তাহিক ছুটি',
                    'surprise_check': '',
                    'surprise_check_bn': '',
                })
            else:
                gkey = non_empty_keys[work_idx % len(non_empty_keys)]
                work_idx += 1
                rng = seeded_rng(f"{cur.isoformat()}|{(cur - epoch_dt).days}")
                order_posts = list(groups[gkey])
                for i in range(len(order_posts) - 1, 0, -1):
                    j = int(rng() * (i + 1))
                    order_posts[i], order_posts[j] = order_posts[j], order_posts[i]

                other_posts = [p for k in non_empty_keys if k != gkey for p in groups[k]]
                surprise_post = other_posts[int(rng() * len(other_posts))] if other_posts else False

                order_en = '  '.join(f"{i + 1}) {p.name}" for i, p in enumerate(order_posts))
                order_bn = '  '.join(
                    f"{to_bn_num(i + 1)}) {(p.name_bn or p.name).replace(' তলা', '')}"
                    for i, p in enumerate(order_posts)
                )
                vals_list.append({
                    'config_id': config.id,
                    'date': cur,
                    'day_index': idx,
                    'date_display_bn': date_disp_bn,
                    'date_short_bn': date_short_bn,
                    'day_name_en': day_en,
                    'day_name_bn': day_bn,
                    'is_off': False,
                    'group_key': gkey,
                    'inspection_order': order_en,
                    'inspection_order_bn': order_bn,
                    'surprise_post_id': surprise_post.id if surprise_post else False,
                    'surprise_check': surprise_post.name if surprise_post else '',
                    'surprise_check_bn': (surprise_post.name_bn or surprise_post.name) if surprise_post else '',
                })
            cur += timedelta(days=1)
            idx += 1

        if vals_list:
            self.create(vals_list)


class DslHallCleaningDailyAttendance(models.Model):
    _name = 'dsl.hall.cleaning.daily.attendance'
    _description = 'Daily Cleaner Roll Call & Emergency Backup Dispatch'
    _order = 'date desc, id asc'

    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster Period', required=True, ondelete='cascade', index=True)
    hall_id = fields.Many2one('dsl.sl', related='config_id.hall_id', store=True, readonly=True)
    date = fields.Date(string='Date', required=True, index=True)
    staff_id = fields.Many2one('dsl.hall.cleaning.staff', string='Scheduled Cleaner', required=True, ondelete='cascade')
    post_id = fields.Many2one('dsl.hall.cleaning.post', string='Post', ondelete='set null')
    status = fields.Selection([
        ('present', 'Present'),
        ('weekly_off', 'Weekly Off'),
        ('absent_covered', 'Absent (Backup Dispatched)'),
        ('absent_uncovered', 'Absent (Uncovered)'),
    ], string='Attendance Status', required=True, default='present')
    backup_staff_id = fields.Many2one(
        'dsl.hall.cleaning.staff',
        string='Backup / Substitute Cleaner',
        ondelete='set null',
        help="Assigned Reliever or Deep Clean Squad worker covering an absence.",
    )
    note = fields.Char(string='Remark')

    _sql_constraints = [
        ('uniq_att_day_staff', 'unique(config_id, date, staff_id)', 'Attendance already logged for this cleaner on this date!'),
    ]


class DslHallCleaningRoomLog(models.Model):
    _name = 'dsl.hall.cleaning.room.log'
    _description = 'Room Cleaning Execution & Exception Log'
    _order = 'date desc, room_code asc, id asc'

    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster Period', required=True, ondelete='cascade', index=True)
    schedule_id = fields.Many2one('dsl.hall.cleaning.schedule', string='Floor Schedule Line', ondelete='cascade')
    hall_id = fields.Many2one('dsl.sl', related='config_id.hall_id', store=True, readonly=True)
    post_id = fields.Many2one('dsl.hall.cleaning.post', string='Floor Post', ondelete='set null')
    room_id = fields.Many2one('dsl.room', string='Hall Room', ondelete='set null')
    room_code = fields.Char(string='Room #', required=True, index=True)
    date = fields.Date(string='Scheduled Date', required=True, index=True)
    time_slot = fields.Char(string='Time Slot')
    is_star_clean = fields.Boolean(string='★ Fan & Window Deep Clean', default=False)
    assigned_staff_id = fields.Many2one('dsl.hall.cleaning.staff', string='Assigned Cleaner', ondelete='set null')
    state = fields.Selection([
        ('pending', 'Pending'),
        ('cleaned', 'Cleaned'),
        ('student_absent', 'Resident Absent (No Reschedule)'),
        ('staff_busy', 'Cleaner Unavailable (Reschedule Needed)'),
        ('rescheduled', 'Rescheduled & Cleaned'),
    ], string='Status', required=True, default='pending')
    rescheduled_date = fields.Date(string='Next Rescheduled Date')
    rescheduled_staff_id = fields.Many2one('dsl.hall.cleaning.staff', string='Rescheduled Worker', ondelete='set null')
    supervisor_signed = fields.Boolean(string='Supervisor Verified & Signed', default=False)
    note = fields.Char(string='Remarks')

    _sql_constraints = [
        ('uniq_room_log', 'unique(config_id, date, room_code, is_star_clean)', 'Room cleaning log already exists for this date!'),
    ]
