# -*- coding: utf-8 -*-
import calendar
from datetime import date
from dateutil.relativedelta import relativedelta
from odoo import http, fields
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class HallPortalController(CustomerPortal):
    """
    Portal routes for Hall Allocation / Renewal / Cancellation.
    Only accessible to partners with sl_partner_type == 'student'.
    """

    _BASE = '/my/hall'

    # ─────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────

    def _is_student(self):
        return request.env.user.partner_id.sl_partner_type == 'student'

    def _get_student(self):
        partner = request.env.user.partner_id
        return request.env['dsl.student'].sudo().search(
            [('partner_id', '=', partner.id)], limit=1
        )

    def _get_approved_allocations(self, student):
        return request.env['dsl.sl.allocation.request'].sudo().search([
            ('student_id', '=', student.id),
            ('state', '=', 'provost_approved'),
        ], order='id desc')

    def _resolve_student_gender(self, student):
        """
        Return the student's gender ('male' or 'female').
        If student.gender is blank, attempt to auto-detect from any existing/previous
        hall allocation (sl_id.sl_type in ('male', 'female')) and backfill student.gender.
        """
        if not student:
            return False
        if student.gender in ('male', 'female'):
            return student.gender

        prev_alloc = request.env['dsl.sl.allocation.request'].sudo().search([
            ('student_id', '=', student.id),
            ('sl_id.sl_type', 'in', ['male', 'female']),
        ], order='id desc', limit=1)
        if prev_alloc and prev_alloc.sl_id and prev_alloc.sl_id.sl_type in ('male', 'female'):
            inferred = prev_alloc.sl_id.sl_type
            try:
                student.sudo().write({'gender': inferred})
            except Exception:
                pass
            return inferred

        return False

    def _get_gender_filtered_halls(self, student):
        """
        Return (halls_recordset, student_gender) filtered for the student's gender.
        - Male student ('male')   -> Only Male / Combine Student Halls
        - Female student ('female') -> Only Female / Combine Student Halls
        - Missing gender (False)  -> Empty recordset (strict mode: student must set gender first)
        """
        stu_gender = self._resolve_student_gender(student)
        if stu_gender not in ('male', 'female'):
            return request.env['dsl.sl'], False

        domain = [
            ('sl_type_id.search_code', '=', 'SH'),
            ('sl_type', 'in', [stu_gender, 'combine']),
        ]
        halls = request.env['dsl.sl'].sudo().search(domain)
        if not halls:
            halls = request.env['dsl.sl'].sudo().search([
                ('sl_type', 'in', [stu_gender, 'combine']),
            ])
        return halls, stu_gender

    def _get_student_effective_semester(self, student):
        """
        Return (semester_type, semester, semester_year) for the student.
        For students with a Provost-Approved allocation, prefer the latest active
        renewal's semester info, then the approved allocation's semester info,
        and finally fall back to the student profile fields.
        """
        if not student:
            return False, False, False

        allocs = self._get_approved_allocations(student)
        alloc = allocs[:1]
        if alloc:
            if alloc.renew_ids:
                valid_renews = alloc.renew_ids.filtered(
                    lambda r: r.state not in ('cancelled',) and (r.semester_type_id or r.semester_id or r.semester_year)
                )
                if valid_renews:
                    latest_renew = valid_renews.sorted(lambda r: (r.start_date or date.min, r.id), reverse=True)[0]
                    sem_type = latest_renew.semester_type_id or alloc.semester_type_id or student.semester_type_id
                    sem = latest_renew.semester_id or alloc.semester_id or student.semester_id
                    sem_year = latest_renew.semester_year or alloc.semester_year or student.semester_year
                    return sem_type, sem, sem_year

            sem_type = alloc.semester_type_id or student.semester_type_id
            sem = alloc.semester_id or student.semester_id
            sem_year = alloc.semester_year or student.semester_year
            return sem_type, sem, sem_year

        return student.semester_type_id, student.semester_id, student.semester_year

    def _compute_semester_end_date(self, semester, year_val):
        """Return the last date (datetime.date) of the given dsl.semester for year_val."""
        if not semester or not semester.end_month or not year_val:
            return None
        month_map = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12,
        }
        try:
            year = int(str(year_val).strip())
        except (ValueError, TypeError):
            return None
        e_m = month_map.get(str(semester.end_month).lower())
        if not e_m:
            return None
        s_m = month_map.get(str(semester.start_month).lower(), 1) if semester.start_month else 1
        if e_m < s_m:
            year += 1
        last_day = calendar.monthrange(year, e_m)[1]
        return date(year, e_m, last_day)

    def _get_target_cancel_semester_info(self, student, allocation=None):
        """
        Return (semester_type, semester, semester_year) configured in Portal Settings
        for the student's semester type (Bi-Semester or Tri-Semester).
        When set in Portal Settings, student cancellation requests are submitted FOR
        this configured semester and year.
        """
        if not allocation and student:
            approved = self._get_approved_allocations(student)
            allocation = approved[:1]

        sem_type = (allocation and allocation.semester_type_id) or self._get_student_effective_semester(student)[0]
        sem_type_name = (sem_type.name if sem_type else '').lower()

        ICP = request.env['ir.config_parameter'].sudo()
        if 'bi' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_year') or '').strip()
        elif 'tri' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_year') or '').strip()
        else:
            cfg_sem_id = int(
                ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_id')
                or ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_id')
                or 0
            )
            cfg_year = (
                ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_year')
                or ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_year')
                or ''
            ).strip()

        cfg_sem = request.env['dsl.semester'].sudo().browse(cfg_sem_id).exists() if cfg_sem_id else request.env['dsl.semester']
        target_sem_type = (cfg_sem and cfg_sem.semester_type_id) or sem_type
        return target_sem_type, cfg_sem, (cfg_year or False)

    def _get_target_alloc_semester_info(self, student):
        """
        Return (semester_type, semester, semester_year) configured in Portal Settings
        under Portal Bookings for the student's semester type (Bi-Semester or Tri-Semester).
        When set in Portal Settings, student allocation requests are submitted FOR
        this configured target semester and year.
        """
        sem_type = student.semester_type_id if student else request.env['dsl.semester.type']
        sem_type_name = (sem_type.name if sem_type else '').lower()

        ICP = request.env['ir.config_parameter'].sudo()
        if 'bi' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_bi_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_bi_semester_year') or '').strip()
        elif 'tri' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_tri_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_tri_semester_year') or '').strip()
        else:
            cfg_sem_id = int(
                ICP.get_param('dsl_sl_portal.portal_bi_semester_id')
                or ICP.get_param('dsl_sl_portal.portal_tri_semester_id')
                or 0
            )
            cfg_year = (
                ICP.get_param('dsl_sl_portal.portal_bi_semester_year')
                or ICP.get_param('dsl_sl_portal.portal_tri_semester_year')
                or ''
            ).strip()

        cfg_sem = request.env['dsl.semester'].sudo().browse(cfg_sem_id).exists() if cfg_sem_id else request.env['dsl.semester']
        target_sem_type = (cfg_sem and cfg_sem.semester_type_id) or sem_type
        return target_sem_type, cfg_sem, (cfg_year or False)

    def _compute_alloc_semester_dates(self, semester, year_val):
        """
        Compute (start_date, end_date) for an allocation request matching
        dsl.sl.allocation.request._onchange_semester_dates:
        start_date = 1st day of semester.start_month in year_val
        end_date   = start_date + 4 years - 1 day
        """
        if not semester or not semester.start_month or not year_val:
            return None, None
        month_map = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12,
        }
        try:
            year = int(str(year_val).strip())
        except (ValueError, TypeError):
            return None, None
        s_m = month_map.get(str(semester.start_month).lower())
        if not s_m:
            return None, None
        try:
            start_d = date(year, s_m, 1)
            end_d = start_d + relativedelta(years=4, days=-1)
            return start_d, end_d
        except ValueError:
            return None, None

    def _resolve_portal_booking_type(self, year_val, room=None, sem_type=None):
        """
        Resolve the appropriate dsl.hall.booking.type record for a portal
        Normal booking based on the target allocation year and optional room/semester_type:
          - year <= 2022        -> normal_2022 ('Normal')
          - 2023 <= year <= 2025 -> normal_2023_2025 ('Normal(2023-2025)')
          - year >= 2026        -> normal_2026 ('Normal(2026)')
        Also checks room.room_type_id.rent_ids so if a room type only has rent lines
        for a specific Normal booking type, it falls back cleanly to ensure costing works.
        """
        BookingType = request.env['dsl.hall.booking.type'].sudo()
        try:
            yr = int(str(year_val).strip()) if year_val else fields.Date.context_today(request.env.user).year
        except (ValueError, TypeError):
            yr = fields.Date.context_today(request.env.user).year

        if yr <= 2022:
            preferred_codes = ['normal_2022', 'normal_2023_2025', 'normal_2026']
        elif yr <= 2025:
            preferred_codes = ['normal_2023_2025', 'normal_2026', 'normal_2022']
        else:
            preferred_codes = ['normal_2026', 'normal_2023_2025', 'normal_2022']

        candidates = BookingType.browse()
        for code in preferred_codes:
            bt = BookingType.search([('code', '=', code)], limit=1)
            if bt:
                candidates |= bt

        normal_named = BookingType.search([('name', 'ilike', 'normal')], order='sequence, id')
        for bt in normal_named:
            if bt not in candidates:
                candidates |= bt

        if room and room.room_type_id and room.room_type_id.rent_ids:
            rents = room.room_type_id.rent_ids
            if sem_type:
                sem_rents = rents.filtered(lambda r: r.semester_type_id == sem_type)
                if sem_rents:
                    rents = sem_rents
            for bt in candidates:
                if rents.filtered(lambda r: r.booking_type_id == bt):
                    return bt
            normal_rent = rents.filtered(lambda r: r.booking_type_id and 'normal' in (r.booking_type_id.name or '').lower())
            if normal_rent:
                return normal_rent[0].booking_type_id

        if candidates:
            return candidates[0]
        return BookingType.search([], order='sequence, id', limit=1)

    def _get_cancellation_max_date(self, student, allocation=None):
        """
        Determine the last date of the student's current running semester based on:
        Student's Allocation Semester Type (Bi/Tri) + Today's Month -> Current Running
        Semester's end_month -> Last Day of that Month.
        Expected Vacating Date cannot exceed the end of the current running semester.
        Returns: (max_date: datetime.date or None, semester_label: str)
        """
        MONTH_KEYS = [
            'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december',
        ]
        today_date = fields.Date.context_today(request.env.user)
        if not allocation and student:
            approved = self._get_approved_allocations(student)
            allocation = approved[:1]

        sem_type = (allocation and allocation.semester_type_id) or self._get_student_effective_semester(student)[0]

        # 1. Primary: Match today_date's month with dsl.semester configuration for student's semester_type_id
        m_idx = today_date.month
        domain = [('semester_type_id', '=', sem_type.id)] if sem_type else []
        semesters = request.env['dsl.semester'].sudo().search(domain)
        for s in semesters:
            if s.start_month and s.end_month and s.start_month in MONTH_KEYS and s.end_month in MONTH_KEYS:
                s_idx = MONTH_KEYS.index(s.start_month) + 1
                e_idx = MONTH_KEYS.index(s.end_month) + 1
                if s_idx <= e_idx:
                    if s_idx <= m_idx <= e_idx:
                        end_d = self._compute_semester_end_date(s, today_date.year)
                        if end_d:
                            return end_d, f"{s.name} {today_date.year}"
                else:
                    if m_idx >= s_idx or m_idx <= e_idx:
                        start_yr = today_date.year if m_idx >= s_idx else (today_date.year - 1)
                        end_d = self._compute_semester_end_date(s, start_yr)
                        if end_d:
                            return end_d, f"{s.name} {end_d.year}"

        # 2. Fallback: Check active renewal on allocation covering today_date
        if allocation and allocation.renew_ids:
            valid_renews = allocation.renew_ids.filtered(lambda r: r.state not in ('cancelled',))
            covering = valid_renews.filtered(
                lambda r: r.start_date and r.end_date and r.start_date <= today_date <= r.end_date
            )
            if covering:
                chosen = covering.sorted(lambda r: (r.start_date or date.min, r.id), reverse=True)[0]
                end_d = (
                    self._compute_semester_end_date(chosen.semester_id, chosen.semester_year or today_date.year)
                    if chosen.semester_id
                    else chosen.end_date
                )
                if not end_d and chosen.end_date:
                    end_d = chosen.end_date
                if end_d:
                    lbl = f"{chosen.semester_id.name} {chosen.semester_year or today_date.year}".strip() if chosen.semester_id else ''
                    return end_d, lbl

        # 3. Fallback: Check allocation's or student's semester in current year
        for sem_rec in [allocation.semester_id if allocation else None, student.semester_id if student else None]:
            if sem_rec and sem_rec.end_month:
                end_d = self._compute_semester_end_date(sem_rec, today_date.year)
                if end_d and end_d >= today_date:
                    return end_d, f"{sem_rec.name} {today_date.year}"

        return None, ''

    def _can_student_request_allocation(self, student):
        """
        Check if room allocation request is allowed from portal.
        Rules:
        1. If enable_portal_allocation is disabled (False) -> No one can request.
        2. If enable_portal_allocation is enabled:
           - If no filter fields are set (portal_bi_semester_id, portal_bi_semester_year,
             portal_tri_semester_id, portal_tri_semester_year all unset/empty)
             -> Everyone (any student) can request room allocation.
           - If filter fields ARE set for Bi-Semester or Tri-Semester:
             -> The configured Semester and Year specify the TARGET semester/year
                for which students are applying for room allocation (NOT a filter on
                the student's admission semester/year). Any running student of that
                semester type (Bi-Semester or Tri-Semester) can apply for the
                configured target semester/year.
        Returns: (can_allocate: bool, reason: str, allowed_defaults: dict)
        """
        ICP = request.env['ir.config_parameter'].sudo()
        val = ICP.get_param('dsl_sl_portal.enable_portal_allocation', False)
        if not val or str(val).strip().lower() in ('false', '0', 'none', ''):
            return False, 'Room allocation requests are currently closed.', {}

        bi_sem_id = int(ICP.get_param('dsl_sl_portal.portal_bi_semester_id') or 0)
        bi_year = (ICP.get_param('dsl_sl_portal.portal_bi_semester_year') or '').strip()
        tri_sem_id = int(ICP.get_param('dsl_sl_portal.portal_tri_semester_id') or 0)
        tri_year = (ICP.get_param('dsl_sl_portal.portal_tri_semester_year') or '').strip()

        has_bi_filter = bool(bi_sem_id or bi_year)
        has_tri_filter = bool(tri_sem_id or tri_year)
        has_filter = has_bi_filter or has_tri_filter

        defaults = {
            'bi_sem_id': bi_sem_id or False,
            'bi_year': bi_year or False,
            'tri_sem_id': tri_sem_id or False,
            'tri_year': tri_year or False,
        }

        if not has_filter:
            return True, '', defaults

        if not student:
            return False, 'Student record not found.', defaults

        sem_type_name = (student.semester_type_id.name if student.semester_type_id else '').lower()
        is_bi = 'bi' in sem_type_name
        is_tri = 'tri' in sem_type_name

        if is_bi:
            if not has_bi_filter:
                return False, 'Room allocation is currently not open for Bi-Semester students.', defaults
            return True, '', defaults
        elif is_tri:
            if not has_tri_filter:
                return False, 'Room allocation is currently not open for Tri-Semester students.', defaults
            return True, '', defaults
        else:
            return True, '', defaults

    def _can_student_request_renewal(self, student):
        """
        Check if room renewal request is allowed from portal.
        Rules:
        1. If enable_portal_renewal is disabled (False) -> No one can request renewal.
        2. If enable_portal_renewal is enabled:
           - If no filter fields are set -> All eligible students can renew.
           - If filter fields are set -> Only matching students can renew.
        """
        ICP = request.env['ir.config_parameter'].sudo()
        val = ICP.get_param('dsl_sl_portal.enable_portal_renewal', False)
        if not val or str(val).strip().lower() in ('false', '0', 'none', ''):
            return False, 'Room renewal requests are currently closed.', {}

        bi_sem_id = int(ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_id') or 0)
        bi_year = (ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_year') or '').strip()
        tri_sem_id = int(ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_id') or 0)
        tri_year = (ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_year') or '').strip()

        has_bi_filter = bool(bi_sem_id or bi_year)
        has_tri_filter = bool(tri_sem_id or tri_year)
        has_filter = has_bi_filter or has_tri_filter

        defaults = {
            'bi_sem_id': bi_sem_id or False,
            'bi_year': bi_year or False,
            'tri_sem_id': tri_sem_id or False,
            'tri_year': tri_year or False,
        }

        if not has_filter:
            return True, '', defaults

        if not student:
            return False, 'Student record not found.', defaults

        sem_type, sem, sem_year = self._get_student_effective_semester(student)
        sem_type_name = (sem_type.name if sem_type else '').lower()
        is_bi = 'bi' in sem_type_name
        is_tri = 'tri' in sem_type_name

        if is_bi:
            if not has_bi_filter:
                return False, 'Room renewal is currently not open for Bi-Semester students.', defaults
            if bi_sem_id and sem and sem.id != bi_sem_id:
                bi_sem = request.env['dsl.semester'].sudo().browse(bi_sem_id)
                return False, f'Room renewal is only open for Bi-Semester: {bi_sem.name}.', defaults
            if bi_year and sem_year and str(sem_year).strip() != bi_year:
                return False, f'Room renewal is only open for Bi-Semester year: {bi_year}.', defaults
            return True, '', defaults
        elif is_tri:
            if not has_tri_filter:
                return False, 'Room renewal is currently not open for Tri-Semester students.', defaults
            if tri_sem_id and sem and sem.id != tri_sem_id:
                tri_sem = request.env['dsl.semester'].sudo().browse(tri_sem_id)
                return False, f'Room renewal is only open for Tri-Semester: {tri_sem.name}.', defaults
            if tri_year and sem_year and str(sem_year).strip() != tri_year:
                return False, f'Room renewal is only open for Tri-Semester year: {tri_year}.', defaults
            return True, '', defaults
        else:
            if sem_year:
                allowed_years = [y for y in [bi_year, tri_year] if y]
                if allowed_years and str(sem_year).strip() not in allowed_years:
                    return False, f'Room renewal is currently restricted to year: {", ".join(allowed_years)}.', defaults
            return True, '', defaults

    def _can_student_request_cancellation(self, student):
        """
        Check if room cancellation request is allowed from portal.
        Rules:
        1. If enable_portal_cancellation is disabled (False) -> No one can request cancellation.
        2. If enable_portal_cancellation is enabled:
           - If no filter fields are set -> All eligible students can cancel.
           - If Bi-Semester and/or Tri-Semester target cancellation semester/year is set:
             -> Students belonging to that semester type (Bi or Tri) can request cancellation
                FOR that configured semester/year (regardless of their admission/allocation year).
        """
        ICP = request.env['ir.config_parameter'].sudo()
        val = ICP.get_param('dsl_sl_portal.enable_portal_cancellation', False)
        if not val or str(val).strip().lower() in ('false', '0', 'none', ''):
            return False, 'Room cancellation requests are currently closed.', {}

        bi_sem_id = int(ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_id') or 0)
        bi_year = (ICP.get_param('dsl_sl_portal.portal_cancel_bi_semester_year') or '').strip()
        tri_sem_id = int(ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_id') or 0)
        tri_year = (ICP.get_param('dsl_sl_portal.portal_cancel_tri_semester_year') or '').strip()

        has_bi_filter = bool(bi_sem_id or bi_year)
        has_tri_filter = bool(tri_sem_id or tri_year)
        has_filter = has_bi_filter or has_tri_filter

        defaults = {
            'bi_sem_id': bi_sem_id or False,
            'bi_year': bi_year or False,
            'tri_sem_id': tri_sem_id or False,
            'tri_year': tri_year or False,
        }

        if not has_filter:
            return True, '', defaults

        if not student:
            return False, 'Student record not found.', defaults

        sem_type, _sem, _sem_year = self._get_student_effective_semester(student)
        sem_type_name = (sem_type.name if sem_type else '').lower()
        is_bi = 'bi' in sem_type_name
        is_tri = 'tri' in sem_type_name

        if is_bi:
            if not has_bi_filter:
                return False, 'Room cancellation is currently not open for Bi-Semester students.', defaults
            return True, '', defaults
        elif is_tri:
            if not has_tri_filter:
                return False, 'Room cancellation is currently not open for Tri-Semester students.', defaults
            return True, '', defaults
        return True, '', defaults

    def _get_terms_values(self, student=None):
        ICP = request.env['ir.config_parameter'].sudo()

        enable_terms_alloc_param = ICP.get_param('dsl_sl_portal.enable_terms_allocation', 'False')
        enable_terms_renew_param = ICP.get_param('dsl_sl_portal.enable_terms_renewal', 'False')
        enable_terms_cancel_param = ICP.get_param('dsl_sl_portal.enable_terms_cancellation', 'False')

        is_terms_allocation_enabled = str(enable_terms_alloc_param).strip().lower() not in ('false', '0', 'none', '')
        is_terms_renewal_enabled = str(enable_terms_renew_param).strip().lower() not in ('false', '0', 'none', '') or is_terms_allocation_enabled
        is_terms_cancellation_enabled = str(enable_terms_cancel_param).strip().lower() not in ('false', '0', 'none', '') or is_terms_allocation_enabled

        terms_alloc_record = request.env['dsl.sl.terms'].sudo().search([('code', '=', 'allocation')], limit=1)
        terms_allocation = terms_alloc_record.terms if terms_alloc_record else ''

        terms_renew_record = request.env['dsl.sl.terms'].sudo().search([('code', '=', 'renewal')], limit=1)
        terms_renewal = terms_renew_record.terms if terms_renew_record else ''

        terms_cancel_record = request.env['dsl.sl.terms'].sudo().search([('code', '=', 'cancellation')], limit=1)
        terms_cancellation = terms_cancel_record.terms if terms_cancel_record else ''

        enable_portal_allocation = bool(ICP.get_param('dsl_sl_portal.enable_portal_allocation', False)) and str(ICP.get_param('dsl_sl_portal.enable_portal_allocation')).strip().lower() not in ('false', '0', 'none', '')
        enable_portal_renewal = bool(ICP.get_param('dsl_sl_portal.enable_portal_renewal', False)) and str(ICP.get_param('dsl_sl_portal.enable_portal_renewal')).strip().lower() not in ('false', '0', 'none', '')
        enable_portal_cancellation = bool(ICP.get_param('dsl_sl_portal.enable_portal_cancellation', False)) and str(ICP.get_param('dsl_sl_portal.enable_portal_cancellation')).strip().lower() not in ('false', '0', 'none', '')

        can_allocate, alloc_block_msg, alloc_defaults = self._can_student_request_allocation(student)
        can_renew, renew_block_msg, renew_defaults = self._can_student_request_renewal(student)
        can_cancel, cancel_block_msg, cancel_defaults = self._can_student_request_cancellation(student)

        return {
            'enable_terms_allocation': is_terms_allocation_enabled,
            'terms_allocation': terms_allocation,
            'enable_terms_renewal': is_terms_renewal_enabled,
            'terms_renewal': terms_renewal,
            'enable_terms_cancellation': is_terms_cancellation_enabled,
            'terms_cancellation': terms_cancellation,
            'enable_portal_allocation': enable_portal_allocation,
            'enable_portal_renewal': enable_portal_renewal,
            'enable_portal_cancellation': enable_portal_cancellation,
            'can_allocate': can_allocate,
            'alloc_block_msg': alloc_block_msg,
            'alloc_defaults': alloc_defaults,
            'can_renew': can_renew,
            'renew_block_msg': renew_block_msg,
            'renew_defaults': renew_defaults,
            'can_cancel': can_cancel,
            'cancel_block_msg': cancel_block_msg,
            'cancel_defaults': cancel_defaults,
        }

    # ─────────────────────────────────────────────────────
    # AJAX helpers
    # ─────────────────────────────────────────────────────

    @http.route('/my/hall/get_levels', type='json', auth='user', website=True)
    def hall_get_levels(self, hall_id=None):
        if not hall_id:
            return []
        student = self._get_student()
        stu_gender = self._resolve_student_gender(student) if student else False
        hall = request.env['dsl.sl'].sudo().browse(int(hall_id)).exists()
        if not hall:
            return []
        if stu_gender in ('male', 'female') and hall.sl_type not in (stu_gender, 'combine'):
            return []
        levels = request.env['dsl.level'].sudo().search([('sl_id', '=', hall.id)])
        return [{'id': l.id, 'name': l.name} for l in levels]

    @http.route('/my/hall/get_rooms', type='json', auth='user', website=True)
    def hall_get_rooms(self, level_id=None):
        if not level_id:
            return []
        rooms = request.env['dsl.room'].sudo().search([
            ('level_id', '=', int(level_id)),
            ('available_count', '>', 0),
        ])
        return [{'id': r.id, 'name': r.name} for r in rooms]

    @http.route('/my/hall/get_semesters', type='json', auth='user', website=True)
    def hall_get_semesters(self, semester_type_id=None):
        if not semester_type_id:
            return []
        semesters = request.env['dsl.semester'].sudo().search([
            ('semester_type_id', '=', int(semester_type_id)),
        ])
        return [{
            'id': s.id,
            'name': s.name,
            'start_month': s.start_month or '',
            'end_month': s.end_month or '',
        } for s in semesters]

    @http.route('/my/hall/get_student_allocations', type='json', auth='user', website=True)
    def hall_get_student_allocations(self):
        student = self._get_student()
        if not student:
            return []
        allocs = self._get_approved_allocations(student)
        return [{'id': a.id, 'name': a.name, 'room': a.room_id.name or ''} for a in allocs]

    # ═════════════════════════════════════════════════════
    # ALLOCATION
    # ═════════════════════════════════════════════════════

    @http.route(f'{_BASE}/allocations', type='http', auth='user', website=True)
    def hall_allocations(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        allocations = request.env['dsl.sl.allocation.request'].sudo().search(
            [('student_id', '=', student.id)], order='id desc'
        )
        active_alloc = allocations.filtered(
            lambda a: a.state in ('requested', 'submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved')
        )[:1]
        terms_vals = self._get_terms_values(student)
        auto_open_apply = str(kwargs.get('apply', '')).strip().lower() in ('1', 'true', 'yes')
        if (
            auto_open_apply
            and terms_vals.get('can_allocate')
            and not active_alloc
            and not (terms_vals.get('enable_terms_allocation') and terms_vals.get('terms_allocation'))
        ):
            return request.redirect(f'{self._BASE}/allocation/new')

        values = {
            'student':         student,
            'allocations':     allocations,
            'active_alloc':    active_alloc,
            'auto_open_terms': bool(auto_open_apply and terms_vals.get('can_allocate') and not active_alloc),
            'page_name':       'hall_allocations',
            'partner':         request.env.user.partner_id,
            'error':           kwargs.get('error', ''),
        }
        values.update(terms_vals)
        return request.render('dsl_sl_core_portal_hall.portal_hall_allocations', values)

    @http.route(f'{_BASE}/allocation/new', type='http', auth='user', website=True, methods=['GET'])
    def hall_allocation_new(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_allocate'):
            return request.redirect(f"{self._BASE}/allocations?error={terms_vals.get('alloc_block_msg')}")

        # Block if already has an active allocation
        active = request.env['dsl.sl.allocation.request'].sudo().search([
            ('student_id', '=', student.id),
            ('state', 'in', ['requested', 'submitted', 'sl_recommended',
                              'accounts_recommended', 'provost_approved']),
        ], limit=1)

        terms_accepted = str(kwargs.get('terms_accepted', '')).strip().lower() in ('1', 'true', 'yes')
        if (
            not active
            and not kwargs.get('error')
            and terms_vals.get('enable_terms_allocation')
            and terms_vals.get('terms_allocation')
            and not terms_accepted
        ):
            return request.redirect(f'{self._BASE}/allocations?apply=1')

        halls, stu_gender = self._get_gender_filtered_halls(student)
        missing_gender = not bool(stu_gender)
        semester_types = request.env['dsl.semester.type'].sudo().search([])
        today_date = fields.Date.context_today(request.env.user)

        target_sem_type, target_sem, target_year = self._get_target_alloc_semester_info(student)
        sem_domain = [('semester_type_id', '=', target_sem_type.id)] if target_sem_type else []
        alloc_semesters = request.env['dsl.semester'].sudo().search(sem_domain)
        alloc_years = [str(y) for y in range(today_date.year - 1, today_date.year + 6)]
        effective_year = target_year or str(today_date.year)
        calc_start, calc_end = self._compute_alloc_semester_dates(target_sem, effective_year)

        values = {
            'student':               student,
            'student_gender':        stu_gender,
            'missing_gender':        missing_gender,
            'halls':                 halls,
            'semester_types':        semester_types,
            'alloc_semesters':       alloc_semesters,
            'alloc_years':           alloc_years,
            'target_alloc_sem_type': target_sem_type,
            'target_alloc_sem':      target_sem,
            'target_alloc_year':     target_year,
            'default_alloc_year':    effective_year,
            'default_start_date':    str(calc_start) if calc_start else '',
            'default_end_date':      str(calc_end) if calc_end else '',
            'active_alloc':          active,
            'page_name':             'hall_allocations',
            'partner':               request.env.user.partner_id,
            'error':                 kwargs.get('error', ''),
        }
        values.update(terms_vals)
        return request.render('dsl_sl_core_portal_hall.portal_hall_allocation_new', values)

    @http.route(f'{_BASE}/allocation/new/submit', type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def hall_allocation_new_submit(self, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_allocate'):
            return request.redirect(f"{self._BASE}/allocations?error={terms_vals.get('alloc_block_msg')}")

        if terms_vals.get('enable_terms_allocation') and terms_vals.get('terms_allocation'):
            if not post.get('agree_terms'):
                return request.redirect(f'{self._BASE}/allocation/new?error=You must agree to the Terms and Conditions before submitting.')

        try:
            stu_gender = self._resolve_student_gender(student)
            if stu_gender not in ('male', 'female'):
                raise ValueError('Please update your Gender in My Profile before applying for hall allocation.')

            hall_id = int(post['hall_id']) if post.get('hall_id') else False
            level_id = int(post['level_id']) if post.get('level_id') else False
            room_id = int(post['room_id']) if post.get('room_id') else False
            # if not hall_id or not level_id or not room_id:
            #     raise ValueError('Please select a Hall, Level, and Room.')
            if not hall_id:
                raise ValueError('Please select a Hall.')

            hall_rec = request.env['dsl.sl'].sudo().browse(hall_id).exists()
            if not hall_rec:
                raise ValueError('Selected Hall is not valid.')
            if hall_rec.sl_type not in (stu_gender, 'combine'):
                gender_lbl = 'Male' if stu_gender == 'male' else 'Female'
                raise ValueError(f'As a {gender_lbl} student, you can only apply for {gender_lbl} Halls.')

            # room_rec = request.env['dsl.room'].sudo().browse(room_id).exists()
            room_rec = request.env['dsl.room'].sudo().browse(room_id).exists() if room_id else request.env['dsl.room']

            # Resolve target Semester Type, Semester, and Year (Portal Settings takes priority, fallback to form submission)
            target_sem_type, target_sem, target_year = self._get_target_alloc_semester_info(student)
            posted_sem_type_id = int(post['semester_type_id']) if post.get('semester_type_id') else False
            posted_sem_id = int(post['semester_id']) if post.get('semester_id') else False
            posted_sem = request.env['dsl.semester'].sudo().browse(posted_sem_id).exists() if posted_sem_id else request.env['dsl.semester']
            posted_sem_type = request.env['dsl.semester.type'].sudo().browse(posted_sem_type_id).exists() if posted_sem_type_id else request.env['dsl.semester.type']
            posted_year = (post.get('semester_year') or '').strip()

            final_sem = target_sem or posted_sem
            final_sem_type = (final_sem and final_sem.semester_type_id) or target_sem_type or posted_sem_type or student.semester_type_id
            final_year = target_year or posted_year or str(fields.Date.context_today(request.env.user).year)

            calc_start, calc_end = self._compute_alloc_semester_dates(final_sem, final_year)
            start_date_val = calc_start or (post.get('start_date') or False)
            end_date_val = calc_end or (post.get('end_date') or False)

            booking_type = self._resolve_portal_booking_type(final_year, room=room_rec, sem_type=final_sem_type)
            if not booking_type:
                raise ValueError('Booking Type configuration not found. Please contact the Hall Office.')

            vals = {
                'student_id':       student.id,
                'request_type':     'online',
                'booking_type_id':  booking_type.id,
                'sl_id':            hall_id,
                'level_id':         level_id,
                'room_id':          room_id,
                'semester_type_id': final_sem_type.id if final_sem_type else False,
                'semester_id':      final_sem.id if final_sem else False,
                'semester_year':    str(final_year) if final_year else False,
                'start_date':       start_date_val,
                'end_date':         end_date_val,
                'note':             post.get('note') or False,
            }
            alloc = request.env['dsl.sl.allocation.request'].sudo().create(vals)
        except Exception as e:
            return request.redirect(f'{self._BASE}/allocation/new?error={e}')

        return request.redirect(f'{self._BASE}/allocation/{alloc.id}?submitted=1')

    @http.route([
        f'{_BASE}/allocation/<int:alloc_id>',
        f'{_BASE}/allocations/<int:alloc_id>',
    ], type='http', auth='user', website=True)
    def hall_allocation_detail(self, alloc_id, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        alloc = request.env['dsl.sl.allocation.request'].sudo().search([
            ('id', '=', alloc_id),
            ('student_id', '=', student.id),
        ], limit=1)
        if not alloc:
            return request.redirect(f'{self._BASE}/allocations')
        return request.render('dsl_sl_core_portal_hall.portal_hall_allocation_detail', {
            'student':   student,
            'alloc':     alloc,
            'page_name': 'hall_allocations',
            'partner':   request.env.user.partner_id,
            'submitted': bool(kwargs.get('submitted')),
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        })

    @http.route([
        f'{_BASE}/allocation/<int:alloc_id>/submit',
        f'{_BASE}/allocations/<int:alloc_id>/submit',
    ], type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def hall_allocation_submit(self, alloc_id, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        alloc = request.env['dsl.sl.allocation.request'].sudo().search([
            ('id', '=', alloc_id),
            ('student_id', '=', student.id),
            ('state', '=', 'requested'),
        ], limit=1)
        if alloc:
            alloc.action_submit()
        return request.redirect(f'{self._BASE}/allocation/{alloc_id}?success=Application submitted successfully.')

    # ═════════════════════════════════════════════════════
    # RENEWAL
    # ═════════════════════════════════════════════════════

    @http.route(f'{_BASE}/renewals', type='http', auth='user', website=True)
    def hall_renewals(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        renewals = request.env['dsl.sl.allocation.renew'].sudo().search(
            [('student_id', '=', student.id)], order='id desc'
        )
        values = {
            'student':   student,
            'renewals':  renewals,
            'page_name': 'hall_renewals',
            'partner':   request.env.user.partner_id,
            'error':     kwargs.get('error', ''),
        }
        values.update(self._get_terms_values(student))
        return request.render('dsl_sl_core_portal_hall.portal_hall_renewals', values)

    @http.route(f'{_BASE}/renewal/new', type='http', auth='user', website=True, methods=['GET'])
    def hall_renewal_new(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_renew'):
            return request.redirect(f"{self._BASE}/renewals?error={terms_vals.get('renew_block_msg')}")

        approved_allocs = self._get_approved_allocations(student)
        semester_types = request.env['dsl.semester.type'].sudo().search([])
        values = {
            'student':        student,
            'approved_allocs': approved_allocs,
            'semester_types': semester_types,
            'page_name':      'hall_renewals',
            'partner':        request.env.user.partner_id,
            'error':          kwargs.get('error', ''),
        }
        values.update(terms_vals)
        return request.render('dsl_sl_core_portal_hall.portal_hall_renewal_new', values)

    @http.route(f'{_BASE}/renewal/new/submit', type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def hall_renewal_new_submit(self, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_renew'):
            return request.redirect(f"{self._BASE}/renewals?error={terms_vals.get('renew_block_msg')}")

        if terms_vals.get('enable_terms_renewal') and terms_vals.get('terms_renewal'):
            if not post.get('agree_terms'):
                return request.redirect(f'{self._BASE}/renewal/new?error=You must agree to the Terms and Conditions before submitting.')

        try:
            alloc_id = int(post['allocation_id']) if post.get('allocation_id') else False
            if not alloc_id:
                raise ValueError('Please select an allocation.')
            alloc_rec = request.env['dsl.sl.allocation.request'].sudo().browse(alloc_id).exists()
            renew_year = (post.get('semester_year') or '').strip() or str(fields.Date.context_today(request.env.user).year)
            renew_room = alloc_rec.room_id if alloc_rec else None
            renew_sem_type_id = int(post['semester_type_id']) if post.get('semester_type_id') else False
            renew_sem_type = (
                request.env['dsl.semester.type'].sudo().browse(renew_sem_type_id).exists()
                if renew_sem_type_id
                else (alloc_rec.semester_type_id if alloc_rec else student.semester_type_id)
            )
            booking_type = (
                (alloc_rec and alloc_rec.booking_type_id)
                or self._resolve_portal_booking_type(renew_year, room=renew_room, sem_type=renew_sem_type)
            )
            vals = {
                'student_id':       student.id,
                'allocation_id':    alloc_id,
                'request_type':     'online',
                'booking_type_id':  booking_type.id if booking_type else False,
                'semester_type_id': renew_sem_type_id,
                'semester_id':      int(post['semester_id']) if post.get('semester_id') else False,
                'semester_year':    post.get('semester_year') or False,
                'start_date':       post.get('start_date') or False,
                'end_date':         post.get('end_date') or False,
                'note':             post.get('note') or False,
            }
            renew = request.env['dsl.sl.allocation.renew'].sudo().create(vals)
        except Exception as e:
            return request.redirect(f'{self._BASE}/renewal/new?error={e}')
        return request.redirect(f'{self._BASE}/renewal/{renew.id}?submitted=1')

    @http.route([
        f'{_BASE}/renewal/<int:renew_id>',
        f'{_BASE}/renewals/<int:renew_id>',
    ], type='http', auth='user', website=True)
    def hall_renewal_detail(self, renew_id, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        renew = request.env['dsl.sl.allocation.renew'].sudo().search([
            ('id', '=', renew_id),
            ('student_id', '=', student.id),
        ], limit=1)
        if not renew:
            return request.redirect(f'{self._BASE}/renewals')
        return request.render('dsl_sl_core_portal_hall.portal_hall_renewal_detail', {
            'student':   student,
            'renew':     renew,
            'page_name': 'hall_renewals',
            'partner':   request.env.user.partner_id,
            'submitted': bool(kwargs.get('submitted')),
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        })

    @http.route(f'{_BASE}/renewal/<int:renew_id>/submit', type='http',
                auth='user', website=True, methods=['POST'], csrf=True)
    def hall_renewal_submit(self, renew_id, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        renew = request.env['dsl.sl.allocation.renew'].sudo().search([
            ('id', '=', renew_id),
            ('student_id', '=', student.id),
            ('state', '=', 'requested'),
        ], limit=1)
        if renew:
            renew.action_submit()
        return request.redirect(f'{self._BASE}/renewal/{renew_id}?success=Renewal submitted successfully.')

    # ═════════════════════════════════════════════════════
    # CANCELLATION
    # ═════════════════════════════════════════════════════

    def _get_active_cancellation(self, student, allocation_id=None):
        """
        Return any active/non-cancelled cancellation request for the given allocation
        or any in-progress cancellation request for the student.
        """
        if not student:
            return request.env['dsl.sl.allocation.cancel']
        Cancel = request.env['dsl.sl.allocation.cancel'].sudo()
        if allocation_id:
            existing = Cancel.search([
                ('student_id', '=', student.id),
                ('allocation_id', '=', int(allocation_id)),
                ('state', '!=', 'cancelled'),
            ], order='id desc', limit=1)
            if existing:
                return existing
        return Cancel.search([
            ('student_id', '=', student.id),
            ('state', 'in', ['requested', 'submitted', 'sl_recommended', 'accounts_recommended']),
        ], order='id desc', limit=1)

    @http.route(f'{_BASE}/cancellations', type='http', auth='user', website=True)
    def hall_cancellations(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        cancellations = request.env['dsl.sl.allocation.cancel'].sudo().search(
            [('student_id', '=', student.id)], order='id desc'
        )
        active_cancel = self._get_active_cancellation(student)
        values = {
            'student':       student,
            'cancellations': cancellations,
            'active_cancel': active_cancel,
            'page_name':     'hall_cancellations',
            'partner':       request.env.user.partner_id,
            'error':         kwargs.get('error', ''),
        }
        values.update(self._get_terms_values(student))
        return request.render('dsl_sl_core_portal_hall.portal_hall_cancellations', values)

    @http.route(f'{_BASE}/cancellation/new', type='http', auth='user', website=True, methods=['GET'])
    def hall_cancellation_new(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_cancel'):
            return request.redirect(f"{self._BASE}/cancellations?error={terms_vals.get('cancel_block_msg')}")

        active_cancel = self._get_active_cancellation(student)
        if active_cancel:
            return request.redirect(
                f"{self._BASE}/cancellations?error=You already have an active cancellation request ({active_cancel.name})."
            )

        approved_allocs = self._get_approved_allocations(student)
        cancel_reasons = request.env['dsl.cancel.reason'].sudo().search([])
        today_date = fields.Date.context_today(request.env.user)
        today = str(today_date)
        primary_alloc = approved_allocs[:1]
        max_date_obj, max_sem_label = self._get_cancellation_max_date(student, primary_alloc)
        max_cancel_date = str(max_date_obj) if max_date_obj else False
        max_cancel_date_display = max_date_obj.strftime('%d %b %Y') if max_date_obj else False

        target_sem_type, target_sem, target_year = self._get_target_cancel_semester_info(student, primary_alloc)
        sem_domain = [('semester_type_id', '=', target_sem_type.id)] if target_sem_type else []
        cancel_semesters = request.env['dsl.semester'].sudo().search(sem_domain)
        cancel_years = [str(y) for y in range(today_date.year - 1, today_date.year + 6)]

        values = {
            'student':                 student,
            'approved_allocs':         approved_allocs,
            'active_cancel':           active_cancel,
            'cancel_reasons':          cancel_reasons,
            'today':                   today,
            'max_cancel_date':         max_cancel_date,
            'max_cancel_date_display': max_cancel_date_display,
            'max_cancel_sem_label':    max_sem_label,
            'target_cancel_sem_type':  target_sem_type,
            'target_cancel_sem':       target_sem,
            'target_cancel_year':      target_year,
            'cancel_semesters':        cancel_semesters,
            'cancel_years':            cancel_years,
            'default_cancel_year':     target_year or str(today_date.year),
            'page_name':               'hall_cancellations',
            'partner':                 request.env.user.partner_id,
            'error':                   kwargs.get('error', ''),
        }
        values.update(terms_vals)
        return request.render('dsl_sl_core_portal_hall.portal_hall_cancellation_new', values)

    @http.route(f'{_BASE}/cancellation/new/submit', type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def hall_cancellation_new_submit(self, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        terms_vals = self._get_terms_values(student)
        if not terms_vals.get('can_cancel'):
            return request.redirect(f"{self._BASE}/cancellations?error={terms_vals.get('cancel_block_msg')}")

        if terms_vals.get('enable_terms_cancellation') and terms_vals.get('terms_cancellation'):
            if not post.get('agree_terms'):
                return request.redirect(f'{self._BASE}/cancellation/new?error=You must agree to the Terms and Conditions before submitting.')

        try:
            # Serialize concurrent submissions from the same student (double-click protection)
            request.env.cr.execute("SELECT id FROM dsl_student WHERE id = %s FOR UPDATE", [student.id])

            alloc_id = int(post['allocation_id']) if post.get('allocation_id') else False
            if not alloc_id:
                raise ValueError('Please select an allocation to cancel.')

            existing_cancel = self._get_active_cancellation(student, alloc_id)
            if existing_cancel:
                return request.redirect(f'{self._BASE}/cancellation/{existing_cancel.id}')

            cancel_date_str = (post.get('cancel_date') or '').strip()
            if not cancel_date_str:
                raise ValueError('Please select the expected vacating date.')
            cancel_date_obj = fields.Date.to_date(cancel_date_str)
            today_date = fields.Date.context_today(request.env.user)
            if cancel_date_obj < today_date:
                raise ValueError('Expected vacating date cannot be earlier than today.')
            alloc_rec = request.env['dsl.sl.allocation.request'].sudo().browse(alloc_id).exists()
            if not alloc_rec or alloc_rec.student_id.id != student.id or alloc_rec.state != 'provost_approved':
                raise ValueError('Selected allocation is not valid or no longer active for cancellation.')
            max_date_obj, max_sem_label = self._get_cancellation_max_date(student, alloc_rec)
            if max_date_obj and cancel_date_obj > max_date_obj:
                sem_info = f" ({max_sem_label})" if max_sem_label else ""
                raise ValueError(
                    f"Expected vacating date cannot exceed the last date of the semester{sem_info}: "
                    f"{max_date_obj.strftime('%d %b %Y')}."
                )
            vals = {
                'student_id':             student.id,
                'allocation_id':          alloc_id,
                'request_type':           'online',
                'cancel_date':            fields.Datetime.now(),
                'expected_vacating_date': cancel_date_str,
                'cancel_reason_id':       int(post['cancel_reason_id']) if post.get('cancel_reason_id') else False,
                'note':                   post.get('note') or False,
            }
            cancel = request.env['dsl.sl.allocation.cancel'].sudo().create(vals)

            # Apply target Cancellation Semester & Year (Portal Settings takes priority, fallback to form submission)
            target_sem_type, target_sem, target_year = self._get_target_cancel_semester_info(student, alloc_rec)
            posted_sem_id = int(post['cancel_semester_id']) if post.get('cancel_semester_id') else False
            posted_sem = request.env['dsl.semester'].sudo().browse(posted_sem_id).exists() if posted_sem_id else request.env['dsl.semester']
            posted_year = (post.get('cancel_semester_year') or '').strip()

            final_sem = target_sem or posted_sem
            final_sem_type = (final_sem and final_sem.semester_type_id) or target_sem_type
            final_year = target_year or posted_year

            cancel_sem_updates = {}
            if final_sem_type:
                cancel_sem_updates['cancel_semester_type_id'] = final_sem_type.id
            if final_sem:
                cancel_sem_updates['cancel_semester_id'] = final_sem.id
            if final_year:
                cancel_sem_updates['cancel_semester_year'] = str(final_year)
            if cancel_sem_updates:
                cancel.sudo().write(cancel_sem_updates)
        except Exception as e:
            return request.redirect(f'{self._BASE}/cancellation/new?error={e}')
        return request.redirect(f'{self._BASE}/cancellation/{cancel.id}?submitted=1')

    @http.route([
        f'{_BASE}/cancellation/<int:cancel_id>',
        f'{_BASE}/cancellations/<int:cancel_id>',
    ], type='http', auth='user', website=True)
    def hall_cancellation_detail(self, cancel_id, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        cancel = request.env['dsl.sl.allocation.cancel'].sudo().search([
            ('id', '=', cancel_id),
            ('student_id', '=', student.id),
        ], limit=1)
        if not cancel:
            return request.redirect(f'{self._BASE}/cancellations')
        return request.render('dsl_sl_core_portal_hall.portal_hall_cancellation_detail', {
            'student':   student,
            'cancel':    cancel,
            'page_name': 'hall_cancellations',
            'partner':   request.env.user.partner_id,
            'submitted': bool(kwargs.get('submitted')),
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        })

    @http.route(f'{_BASE}/cancellation/<int:cancel_id>/submit', type='http',
                auth='user', website=True, methods=['POST'], csrf=True)
    def hall_cancellation_submit(self, cancel_id, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        cancel = request.env['dsl.sl.allocation.cancel'].sudo().search([
            ('id', '=', cancel_id),
            ('student_id', '=', student.id),
            ('state', '=', 'requested'),
        ], limit=1)
        if cancel:
            cancel.action_submit()
        return request.redirect(f'{self._BASE}/cancellation/{cancel_id}?success=Cancellation submitted successfully.')

    # ═════════════════════════════════════════════════════
    # ROOM TRANSFER
    # ═════════════════════════════════════════════════════

    @http.route(f'{_BASE}/transfers', type='http', auth='user', website=True)
    def hall_transfers(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        transfers = request.env['dsl.sl.room.transfer'].sudo().search(
            [('student_id', '=', student.id)], order='id desc'
        )
        values = {
            'student':   student,
            'transfers': transfers,
            'page_name': 'hall_transfers',
            'partner':   request.env.user.partner_id,
        }
        values.update(self._get_terms_values(student))
        return request.render('dsl_sl_core_portal_hall.portal_hall_transfers', values)

    @http.route(f'{_BASE}/transfer/new', type='http', auth='user', website=True, methods=['GET'])
    def hall_transfer_new(self, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        approved_allocs = self._get_approved_allocations(student)
        if not approved_allocs:
            return request.redirect('/my?error=No active room allocation found to request a transfer.')

        halls, _stu_gender = self._get_gender_filtered_halls(student)
        if not halls and approved_allocs[:1].sl_id:
            halls = request.env['dsl.sl'].sudo().search([
                ('sl_type', 'in', [approved_allocs[:1].sl_id.sl_type, 'combine']),
            ])

        values = {
            'student':        student,
            'approved_allocs': approved_allocs,
            'halls':          halls,
            'transfer_types': request.env['dsl.room.transfer.type'].sudo().search([]),
            'page_name':      'hall_transfers',
            'partner':        request.env.user.partner_id,
            'error':          kwargs.get('error', ''),
        }
        values.update(self._get_terms_values(student))
        return request.render('dsl_sl_core_portal_hall.portal_hall_transfer_new', values)

    @http.route(f'{_BASE}/transfer/new/submit', type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def hall_transfer_new_submit(self, **post):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')

        redirect_target = post.get('redirect_to') or ''

        try:
            alloc_id = int(post['allocation_id']) if post.get('allocation_id') else False
            if not alloc_id:
                raise ValueError('Please select an active allocation.')

            alloc = request.env['dsl.sl.allocation.request'].sudo().search([
                ('id', '=', alloc_id),
                ('student_id', '=', student.id),
                ('state', '=', 'provost_approved'),
            ], limit=1)
            if not alloc:
                raise ValueError('Selected allocation is not valid or not approved.')

            transfer_type_id = int(post['transfer_type_id']) if post.get('transfer_type_id') else False
            if not transfer_type_id:
                raise ValueError('Please select a transfer type.')
            transfer_type = request.env['dsl.room.transfer.type'].sudo().browse(transfer_type_id).exists()
            if not transfer_type:
                raise ValueError('Selected transfer type is not valid.')
            reason = (post.get('reason') or '').strip()
            if not reason:
                raise ValueError('Please provide a reason for the transfer.')

            # Students only choose type + reason; the request stays in draft and
            # the hall officer fills target hall/level/room and submits it.
            vals = {
                'allocation_id':    alloc.id,
                'student_id':       student.id,
                'transfer_type_id': transfer_type.id,
                'reason':           reason,
                'old_sl_id':        alloc.sl_id.id,
                'old_level_id':     alloc.level_id.id,
                'old_room_id':      alloc.room_id.id,
                'new_sl_id':        alloc.sl_id.id,
            }
            transfer = request.env['dsl.sl.room.transfer'].sudo().create(vals)

        except Exception as e:
            if redirect_target:
                return request.redirect(f"{redirect_target}?transfer_error={e}")
            return request.redirect(f"{self._BASE}/transfer/new?error={e}")

        if redirect_target:
            return request.redirect(f"{redirect_target}?transfer_success=1&transfer_ref={transfer.name}")
        return request.redirect(f"{self._BASE}/transfer/{transfer.id}")

    @http.route([
        f'{_BASE}/transfer/<int:transfer_id>',
        f'{_BASE}/transfers/<int:transfer_id>',
    ], type='http', auth='user', website=True)
    def hall_transfer_detail(self, transfer_id, **kwargs):
        if not self._is_student():
            return request.redirect('/my')
        student = self._get_student()
        if not student:
            return request.redirect('/my')
        transfer = request.env['dsl.sl.room.transfer'].sudo().search([
            ('id', '=', transfer_id),
            ('student_id', '=', student.id),
        ], limit=1)
        if not transfer:
            return request.redirect(f'{self._BASE}/transfers')
        return request.render('dsl_sl_core_portal_hall.portal_hall_transfer_detail', {
            'student':   student,
            'transfer':  transfer,
            'page_name': 'hall_transfers',
            'partner':   request.env.user.partner_id,
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        })
