# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from .roster_constants import (
    DAY_BN,
    DAY_ORDER,
    DAY_SHORT_BN,
    format_date_bn,
    format_period_bn,
    hungarian_assign,
    to_bn_num,
)
from .roster_post import REGULAR_POST_TYPES

EPOCH_BASE_ISO = '2026-11-14'


class DslHallCleaningConfig(models.Model):
    _name = 'dsl.hall.cleaning.config'
    _description = 'Hall Cleaning Roster Period & Configuration'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Roster Name', required=True, default='Monthly Hall Cleaning Roster', tracking=True)
    hall_id = fields.Many2one('dsl.sl', string='Hall / Building', required=True, ondelete='cascade', index=True, tracking=True)
    company_id = fields.Many2one('res.company', related='hall_id.company_id', store=True, readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('closed', 'Closed'),
    ], string='Status', default='active', tracking=True)

    institution_name_bn = fields.Char(string='Institution Name', default='ড্যাফোডিল ইন্টারন্যাশনাল ইউনিভার্সিটি')
    hall_name_bn = fields.Char(string='Hall Name')
    roster_title_bn = fields.Char(string='Roster Title', default='পরিচ্ছন্নতা কার্যক্রম ও মাসিক দায়িত্ব বণ্টন সূচি')
    roster_period_bn = fields.Char(string='Roster Period (Label)', compute='_compute_roster_period_bn', store=True, readonly=False)
    office_hours_bn = fields.Char(string='Duty Hours', default='সকাল ৭:৩০ মি. হতে বিকাল ৪:৩০ মি. পর্যন্ত')
    roster_start_date = fields.Date(string='Start Date', required=True, default='2026-12-14', tracking=True)
    roster_end_date = fields.Date(string='End Date', required=True, default='2027-01-12', tracking=True)
    enable_weekly_swap = fields.Boolean(string='Weekly Coordination Swap', default=False, tracking=True)

    door_card_instruction_bn = fields.Text(string='Door Card Instruction')
    worker_monthly_header_bn = fields.Text(string='Worker Monthly Summary Note')
    maintenance_rule_bn = fields.Text(string='Maintenance Supervision Rule')
    emergency_backup_rule_bn = fields.Text(string='Emergency Backup Rule')
    active = fields.Boolean(default=True)

    schedule_ids = fields.One2many('dsl.hall.cleaning.schedule', 'config_id', string='Floor Schedules')
    supervisor_line_ids = fields.One2many('dsl.hall.cleaning.supervisor.line', 'config_id', string='Supervisor Plan')
    attendance_ids = fields.One2many('dsl.hall.cleaning.daily.attendance', 'config_id', string='Daily Attendance')
    room_log_ids = fields.One2many('dsl.hall.cleaning.room.log', 'config_id', string='Room Logs')

    @api.depends('roster_start_date', 'roster_end_date')
    def _compute_roster_period_bn(self):
        for rec in self:
            if rec.roster_start_date and rec.roster_end_date:
                rec.roster_period_bn = format_period_bn(rec.roster_start_date, rec.roster_end_date)

    @api.constrains('roster_start_date', 'roster_end_date')
    def _check_dates(self):
        for rec in self:
            if rec.roster_start_date and rec.roster_end_date:
                if rec.roster_end_date < rec.roster_start_date:
                    raise ValidationError(_('End Date must be on or after Start Date.'))
                if (rec.roster_end_date - rec.roster_start_date).days > 61:
                    raise ValidationError(_('Roster period cannot exceed 62 days.'))

    def _check_supervisor_access(self):
        if not (
            self.env.user.has_group('dsl_hall_cleaning_roster.group_hall_cleaning_supervisor')
            or self.env.user.has_group('dsl_hall_core.group_hall_officer')
            or self.env.user.has_group('dsl_hall_core.group_hall_admin')
        ):
            raise AccessError(_('You do not have permission to perform supervisor roster operations.'))

    def _check_officer_access(self):
        if not (
            self.env.user.has_group('dsl_hall_core.group_hall_officer')
            or self.env.user.has_group('dsl_hall_core.group_hall_admin')
        ):
            raise AccessError(_('Only Hall Officers or Hall Admins can modify roster configurations or rotations.'))

    def _check_admin_access(self):
        if not self.env.user.has_group('dsl_hall_core.group_hall_admin'):
            raise AccessError(_('Only Hall Admins can reset roster data.'))

    def action_regenerate_schedules(self):
        self._check_officer_access()
        Staff = self.env['dsl.hall.cleaning.staff']
        Schedule = self.env['dsl.hall.cleaning.schedule']
        SupLine = self.env['dsl.hall.cleaning.supervisor.line']
        for rec in self:
            Staff.recompute_all_substitutes(hall=rec.hall_id)
            Schedule.generate_all_floor_schedules(rec)
            SupLine.generate_supervisor_schedule(rec)
        return True

    def action_print_master_pdf(self):
        self.ensure_one()
        return self.env.ref('dsl_hall_cleaning_roster.action_report_master_roster').report_action(self)

    def action_print_supervisor_pdf(self):
        self.ensure_one()
        return self.env.ref('dsl_hall_cleaning_roster.action_report_supervisor_plan').report_action(self)

    def action_print_all_workers_pdf(self):
        self.ensure_one()
        return self.env.ref('dsl_hall_cleaning_roster.action_report_worker_schedules').report_action(self)

    def action_print_all_doors_pdf(self):
        self.ensure_one()
        return self.env.ref('dsl_hall_cleaning_roster.action_report_door_cards').report_action(self)

    @api.model
    def _get_active_config(self, hall_id=None):
        domain = [('active', '=', True)]
        if hall_id:
            domain.append(('hall_id', '=', int(hall_id)))
        cfg = self.search(domain, order='state asc, id desc', limit=1)
        if not cfg and not hall_id:
            from .seed_data import seed_default_hall_cleaning_records
            seed_default_hall_cleaning_records(self.env)
            cfg = self.search([('active', '=', True)], order='id desc', limit=1)
        return cfg

    @api.model
    def get_roster_bundle(self, hall_id=None):
        """Return complete multi-hall dataset for OWL app and QWeb reports."""
        cfg = self._get_active_config(hall_id=hall_id)
        if not cfg:
            all_halls = self.env['dsl.sl'].search([('active', '=', True)], order='name asc')
            return {
                'halls': [{'id': h.id, 'name': h.name, 'hasConfig': bool(self.search_count([('hall_id', '=', h.id), ('active', '=', True)]))} for h in all_halls],
                'needsOnboard': True,
                'selectedHallId': int(hall_id) if hall_id else (all_halls[:1].id or False),
                'config': {},
                'posts': [],
                'floors': [],
                'floorRoomsMap': {},
                'staffList': [],
                'floorSchedules': {},
                'dailyRoutine': [],
                'roleRoutines': [],
                'auxiliaryTasks': [],
                'supervisorRows': [],
                'assignmentHistory': [],
                'rotationLogs': [],
                'permissions': self._get_user_permissions(),
            }

        hall = cfg.hall_id
        Post = self.env['dsl.hall.cleaning.post']
        Staff = self.env['dsl.hall.cleaning.staff']
        Schedule = self.env['dsl.hall.cleaning.schedule']
        Routine = self.env['dsl.hall.cleaning.routine']
        RoleRoutine = self.env['dsl.hall.cleaning.role.routine']
        Aux = self.env['dsl.hall.cleaning.auxiliary']
        SupLine = self.env['dsl.hall.cleaning.supervisor.line']
        History = self.env['dsl.hall.cleaning.rotation.history']
        RotLog = self.env['dsl.hall.cleaning.rotation.log']

        posts = Post.search([('hall_id', '=', hall.id), ('active', '=', True)], order='sequence asc, id asc')
        staff_recs = Staff.search([('hall_id', '=', hall.id), ('active', '=', True)], order='sl asc, id asc')

        if not Schedule.search_count([('config_id', '=', cfg.id)]):
            Staff.recompute_all_substitutes(hall=hall)
            Schedule.generate_all_floor_schedules(cfg)
        if not SupLine.search_count([('config_id', '=', cfg.id)]):
            SupLine.generate_supervisor_schedule(cfg)

        all_halls = self.env['dsl.sl'].search([('active', '=', True)], order='name asc')
        halls_list = [{
            'id': h.id,
            'name': h.name,
            'hasConfig': bool(self.search_count([('hall_id', '=', h.id), ('active', '=', True)])),
        } for h in all_halls]

        posts_data = [{
            'id': p.id,
            'code': p.code,
            'shortCode': p.short_code,
            'name': p.name,
            'nameBn': p.name_bn or p.name,
            'postType': p.post_type,
            'inspectionGroup': p.inspection_group,
            'isRegular': p.is_regular,
            'isFloor': p.is_floor,
        } for p in posts]

        floor_posts = [p for p in posts if p.is_floor]
        floors_data = [{
            'id': p.id,
            'key': p.code,
            'label': p.name,
            'labelBn': p.name_bn or p.name,
            'postType': p.post_type,
            'inspectionGroup': p.inspection_group,
        } for p in floor_posts]

        floor_rooms_map = {p.code: p.get_rooms_list('bn') for p in floor_posts}
        floor_rooms_map_en = {p.code: p.get_rooms_list('en') for p in floor_posts}

        staff_list = [{
            'id': s.id,
            'sl': s.sl,
            'employeeRecordId': s.employee_id.id if s.employee_id else False,
            'name': s.name,
            'nameBn': s.name_bn,
            'employeeId': s.employee_id_code,
            'postId': s.post_id.id if s.post_id else False,
            'floorKey': s.floor_key,
            'shortCode': s.post_id.short_code if s.post_id else s.floor_key,
            'floorLabel': s.post_id.name if s.post_id else s.floor_key,
            'floorLabelBn': s.post_id.name_bn if s.post_id else s.floor_key,
            'isRegular': Staff._is_regular_staff(s),
            'isFloor': bool(s.post_id and s.post_id.is_floor),
            'assignedRole': s.assigned_role or '',
            'assignedRoleBn': s.assigned_role_bn or '',
            'weeklyOff': s.weekly_off,
            'weeklyOffBn': s.weekly_off_bn or DAY_BN.get(s.weekly_off, ''),
            'designatedSubstitute': s.designated_substitute or '',
            'designatedSubstituteBn': s.designated_substitute_bn or '',
            'substituteId': s.substitute_id_code or '',
            'dutyCategory': s.duty_category or '',
            'dutyCategoryBn': s.duty_category_bn or '',
            'auxiliaryResponsibility': s.auxiliary_responsibility or '',
            'auxiliaryResponsibilityBn': s.auxiliary_responsibility_bn or '',
        } for s in staff_recs]

        floor_schedules = {p.code: [] for p in floor_posts}
        for line in Schedule.search([('config_id', '=', cfg.id)], order='date asc, id asc'):
            if line.floor_key in floor_schedules:
                rooms = [r.strip() for r in (line.morning_rooms or '').split(',') if r.strip()]
                floor_schedules[line.floor_key].append({
                    'id': line.id,
                    'postId': line.post_id.id if line.post_id else False,
                    'floorKey': line.floor_key,
                    'dateIso': line.date.isoformat() if line.date else '',
                    'dayIndex': line.day_index,
                    'dateDisplayBn': line.date_display_bn or '',
                    'dateShortBn': line.date_short_bn or '',
                    'dayNameEn': line.day_name_en or '',
                    'dayNameBn': line.day_name_bn or '',
                    'weekNumber': line.week_number,
                    'morningRooms': rooms,
                    'morningRoomsStr': line.morning_rooms or '',
                    'starRoom': line.star_room or '',
                    'isWeeklyOff': line.is_weekly_off,
                    'activeWorkerName': line.active_worker_name or '',
                    'activeWorkerNameBn': line.active_worker_name_bn or '',
                    'activeWorkerId': line.active_worker_id_code or '',
                    'substituteNote': line.substitute_note or '',
                    'substituteNoteBn': line.substitute_note_bn or '',
                    'specialTask': line.special_task or '',
                    'specialTaskBn': line.special_task_bn or '',
                })

        daily_routine = [{
            'id': r.id,
            'sequence': r.sequence,
            'timeRange': r.time_range or r.time_slot_bn or '',
            'timeSlotBn': r.time_slot_bn or '',
            'duration': r.duration or r.duration_bn or '',
            'durationBn': r.duration_bn or '',
            'title': r.title or r.task_title_bn or '',
            'taskTitleBn': r.task_title_bn or '',
            'details': r.details or r.task_detail_bn or '',
            'taskDetailBn': r.task_detail_bn or '',
            'category': r.category or 'daily',
        } for r in Routine.search([('hall_id', '=', hall.id)], order='sequence asc, id asc')]

        role_routines = [{
            'id': rr.id,
            'roleKey': rr.role_key,
            'dayEn': rr.day_en,
            'timeBn': rr.time_bn,
            'timeEn': rr.time_en or rr.time_bn,
            'workBn': rr.work_bn,
            'workEn': rr.work_en or rr.work_bn,
        } for rr in RoleRoutine.search([('hall_id', '=', hall.id)], order='role_key, sequence asc, id asc')]

        auxiliary_tasks = [{
            'id': a.id,
            'sequence': a.sequence,
            'code': a.code or '',
            'taskTitle': a.task_title or a.task_title_bn or '',
            'taskTitleBn': a.task_title_bn or '',
            'frequency': a.frequency or a.frequency_bn or '',
            'frequencyBn': a.frequency_bn or '',
            'duration': a.duration or a.duration_bn or '',
            'durationBn': a.duration_bn or '',
            'timeSlot': a.time_slot or a.time_slot_bn or '',
            'timeSlotBn': a.time_slot_bn or '',
            'assignedStaff': a.assigned_staff or a.assigned_staff_bn or '',
            'assignedStaffBn': a.assigned_staff_bn or '',
            'floorsOrZones': a.floors_or_zones or a.floors_or_zones_bn or '',
            'floorsOrZonesBn': a.floors_or_zones_bn or '',
            'verificationMethod': a.verification_method or a.verification_method_bn or '',
            'verificationMethodBn': a.verification_method_bn or '',
        } for a in Aux.search([('hall_id', '=', hall.id)], order='sequence asc, id asc')]

        supervisor_rows = [{
            'id': sl.id,
            'dateIso': sl.date.isoformat() if sl.date else '',
            'dayIndex': sl.day_index,
            'dateDisplayBn': sl.date_display_bn or '',
            'dateShortBn': sl.date_short_bn or '',
            'dayNameEn': sl.day_name_en or '',
            'dayNameBn': sl.day_name_bn or '',
            'isOff': sl.is_off,
            'groupKey': sl.group_key or '',
            'inspectionOrder': sl.inspection_order or '',
            'inspectionOrderBn': sl.inspection_order_bn or '',
            'surpriseCheck': sl.surprise_check or '',
            'surpriseCheckBn': sl.surprise_check_bn or '',
        } for sl in SupLine.search([('config_id', '=', cfg.id)], order='date asc, id asc')]

        assignment_history = [{
            'id': h.id,
            'periodStart': h.period_start.isoformat() if h.period_start else '',
            'periodEnd': h.period_end.isoformat() if h.period_end else '',
            'sl': h.sl,
            'name': h.staff_name or '',
            'nameBn': h.staff_name_bn or h.staff_name or '',
            'employeeId': h.employee_id_code or '',
            'floorKey': h.floor_key,
            'roleBn': h.role_bn or '',
        } for h in History.search([('hall_id', '=', hall.id)], order='period_start desc, sl asc')]

        rotation_logs = [{
            'id': l.id,
            'date': fields.Datetime.to_string(l.rotation_date),
            'periodBn': l.period_bn or '',
            'user': l.user_id.name or '',
            'note': l.note or '',
            'changesDetail': l.changes_detail or '',
        } for l in RotLog.search([('hall_id', '=', hall.id)], limit=20)]

        # Build Master Matrix rows + Supervisor/Special bottom rows for UI & PDF
        dates_ref = floor_schedules.get(floor_posts[0].code) if floor_posts else []
        matrix_data = self._build_master_matrix(cfg, staff_recs, floor_schedules, supervisor_rows, dates_ref)

        return {
            'needsOnboard': False,
            'selectedHallId': hall.id,
            'halls': halls_list,
            'permissions': self._get_user_permissions(),
            'config': {
                'id': cfg.id,
                'hallId': hall.id,
                'hallName': hall.name,
                'name': cfg.name,
                'state': cfg.state,
                'institutionNameBn': cfg.institution_name_bn or '',
                'hallNameBn': cfg.hall_name_bn or '',
                'rosterTitleBn': cfg.roster_title_bn or '',
                'rosterPeriodBn': cfg.roster_period_bn or '',
                'officeHoursBn': cfg.office_hours_bn or '',
                'rosterStartDate': cfg.roster_start_date.isoformat() if cfg.roster_start_date else '',
                'rosterEndDate': cfg.roster_end_date.isoformat() if cfg.roster_end_date else '',
                'enableWeeklySwap': cfg.enable_weekly_swap,
                'doorCardInstructionBn': cfg.door_card_instruction_bn or '',
                'workerMonthlyHeaderBn': cfg.worker_monthly_header_bn or '',
                'maintenanceRuleBn': cfg.maintenance_rule_bn or '',
                'emergencyBackupRuleBn': cfg.emergency_backup_rule_bn or '',
            },
            'posts': posts_data,
            'floors': floors_data,
            'floorRoomsMap': floor_rooms_map,
            'floorRoomsMapEn': floor_rooms_map_en,
            'staffList': staff_list,
            'floorSchedules': floor_schedules,
            'dailyRoutine': daily_routine,
            'roleRoutines': role_routines,
            'auxiliaryTasks': auxiliary_tasks,
            'supervisorRows': supervisor_rows,
            'masterMatrix': matrix_data,
            'assignmentHistory': assignment_history,
            'rotationLogs': rotation_logs,
        }

    def _get_user_permissions(self):
        u = self.env.user
        return {
            'isSupervisor': u.has_group('dsl_hall_cleaning_roster.group_hall_cleaning_supervisor') or u.has_group('dsl_hall_core.group_hall_officer'),
            'isOfficer': u.has_group('dsl_hall_core.group_hall_officer') or u.has_group('dsl_hall_core.group_hall_admin'),
            'isAdmin': u.has_group('dsl_hall_core.group_hall_admin'),
        }

    def _build_master_matrix(self, cfg, staff_recs, floor_schedules, supervisor_rows, dates_ref):
        """Precompute the N-day Staff x Date code matrix + Special Duty + Supervisor Group rows."""
        if not dates_ref:
            return {'dates': [], 'rows': [], 'specialRow': [], 'supervisorRow': []}

        # First Sunday in period (Canteen day)
        first_sun_iso = next((d['dateIso'] for d in dates_ref if d['dayNameEn'] == 'Sunday'), dates_ref[0]['dateIso'])
        sup_by_iso = {r['dateIso']: r for r in supervisor_rows}
        Staff = self.env['dsl.hall.cleaning.staff']

        # Build weekday relief map: (staff_id, weekday) -> (code, is_cover)
        rows = []
        for s in staff_recs:
            cells = []
            for d in dates_ref:
                wd = d['dayNameEn']
                if s.weekly_off == wd:
                    cells.append({'code': 'ছু', 'codeEn': 'OFF', 'isOff': True, 'isCover': False, 'isFri': wd == 'Friday'})
                    continue
                if Staff._is_regular_staff(s):
                    code_bn = s.post_id.short_code if s.post_id else s.floor_key
                    code_en = s.floor_key if s.floor_key not in ('EXT_FRONT', 'EXT_BACK') else ('EF' if s.floor_key == 'EXT_FRONT' else 'EB')
                    cells.append({'code': code_bn, 'codeEn': code_en, 'isOff': False, 'isCover': False, 'isFri': wd == 'Friday'})
                else:
                    covered = next((
                        other for other in staff_recs
                        if other.id != s.id and Staff._is_regular_staff(other)
                        and other.weekly_off == wd and other.substitute_id_code == s.employee_id_code
                    ), False)
                    if covered:
                        code_bn = covered.post_id.short_code if covered.post_id else covered.floor_key
                        code_en = covered.floor_key if covered.floor_key not in ('EXT_FRONT', 'EXT_BACK') else ('EF' if covered.floor_key == 'EXT_FRONT' else 'EB')
                        cells.append({'code': code_bn, 'codeEn': code_en, 'isOff': False, 'isCover': True, 'isFri': wd == 'Friday'})
                    else:
                        code_bn = s.post_id.short_code if s.post_id else s.floor_key
                        code_en = 'REL' if s.floor_key.startswith('REL_') else ('S' + s.floor_key[6:] if s.floor_key.startswith('SQUAD_') else s.floor_key)
                        cells.append({'code': code_bn, 'codeEn': code_en, 'isOff': False, 'isCover': False, 'isFri': wd == 'Friday'})
            rows.append({
                'staffId': s.id,
                'sl': s.sl,
                'name': s.name,
                'nameBn': s.name_bn,
                'employeeId': s.employee_id_code,
                'weeklyOffShort': DAY_SHORT_BN.get(s.weekly_off, s.weekly_off[:3]),
                'weeklyOffShortEn': s.weekly_off[:3],
                'cells': cells,
            })

        special_row = []
        sup_row = []
        for d in dates_ref:
            tags_bn, tags_en = [], []
            if d['dateIso'] == first_sun_iso:
                tags_bn.append('ক্যা')
                tags_en.append('CN')
            if d['dayNameEn'] in ('Sunday', 'Wednesday'):
                tags_bn.append('ডা')
                tags_en.append('DB')
            if d['dayNameEn'] == 'Thursday':
                tags_bn.append('ছা')
                tags_en.append('RF')
            special_row.append({'bn': ' '.join(tags_bn), 'en': ' '.join(tags_en)})
            sr = sup_by_iso.get(d['dateIso'])
            gkey = sr['groupKey'] if sr and sr['groupKey'] else '—'
            g_bn = {'A': 'ক', 'B': 'খ', 'C': 'গ'}.get(gkey, '—')
            sup_row.append({'bn': g_bn, 'en': gkey})

        return {
            'dates': [{
                'dateIso': d['dateIso'],
                'dayNum': d['dateIso'][8:],
                'dayNumBn': to_bn_num(int(d['dateIso'][8:])),
                'dayShortEn': d['dayNameEn'][:2],
                'dayShortBn': DAY_SHORT_BN.get(d['dayNameEn'], '')[:1],
                'isFri': d['dayNameEn'] == 'Friday',
            } for d in dates_ref],
            'rows': rows,
            'specialRow': special_row,
            'supervisorRow': sup_row,
        }

    # ==================== HUNGARIAN ROTATION OPTIMIZER ====================

    @api.model
    def suggest_hungarian_rotation(self, hall_id=None):
        """Run Hungarian algorithm over Assignment History for a specific hall."""
        cfg = self._get_active_config(hall_id=hall_id)
        if not cfg:
            return []
        Staff = self.env['dsl.hall.cleaning.staff']
        History = self.env['dsl.hall.cleaning.rotation.history']
        staff_list = Staff.search([('hall_id', '=', cfg.hall_id.id), ('active', '=', True)], order='sl asc')
        if not staff_list:
            return []

        posts = sorted({s.floor_key for s in staff_list}, key=lambda fk: (
            0 if fk.isdigit() and int(fk) >= 2 else (1 if fk == '1' else (2 if fk == 'G' else (3 if fk.startswith('EXT') else (4 if fk.startswith('REL') else 5)))),
            int(fk) if fk.isdigit() else 0,
            fk,
        ))
        all_hist = History.search([('hall_id', '=', cfg.hall_id.id)], order='period_start desc')
        hist_by_emp = {}
        for h in all_hist:
            if h.period_start != cfg.roster_start_date:
                hist_by_emp.setdefault(h.employee_id_code, []).append(h.floor_key)

        def ptype(fk):
            if fk.startswith('REL_'):
                return 'REL'
            if fk.startswith('SQUAD_'):
                return 'SQUAD'
            if fk.startswith('EXT_'):
                return 'EXT'
            return 'FLOOR'

        m = len(posts)
        cost_matrix = []
        rel_counts = {}
        for s in staff_list:
            past = [s.floor_key] + hist_by_emp.get(s.employee_id_code, [])
            rc = sum(1 for fk in past if fk.startswith('REL_'))
            rel_counts[s.id] = rc
            cur_idx = posts.index(s.floor_key) if s.floor_key in posts else 0
            row_costs = []
            for pi, p in enumerate(posts):
                c = 0.0
                if p == s.floor_key:
                    c += 100000.0
                for hi, hfk in enumerate(past):
                    if hi > 0 and hfk == p:
                        c += 2000.0 / hi
                pt = ptype(p)
                if pt in ('REL', 'SQUAD') and ptype(s.floor_key) == pt:
                    c += 5000.0
                if pt in ('REL', 'SQUAD'):
                    c += rc * 300.0
                c += ((pi - cur_idx - 3 + m * 2) % m) * 0.5
                row_costs.append(c)
            cost_matrix.append(row_costs)

        assign = hungarian_assign(cost_matrix)
        suggestions = []
        for idx, s in enumerate(staff_list):
            sug_fk = posts[assign[idx]] if idx < len(assign) and assign[idx] >= 0 else s.floor_key
            times_held = hist_by_emp.get(s.employee_id_code, []).count(sug_fk)
            if sug_fk == s.floor_key:
                reason_en = 'Unchanged (no better alternative)'
                reason_bn = 'অপরিবর্তিত (বিকল্প পাওয়া যায়নি)'
            elif times_held:
                reason_en = f'Held {times_held}x previously'
                reason_bn = f'এই দায়িত্বে আগে {to_bn_num(times_held)} বার ছিলেন'
            else:
                reason_en = 'New post — never held before'
                reason_bn = 'নতুন কর্মস্থল — এই দায়িত্বে আগে ছিলেন না'
            suggestions.append({
                'staffId': s.id,
                'sl': s.sl,
                'currentPost': s.floor_key,
                'suggestedPost': sug_fk,
                'relieverCount': rel_counts[s.id],
                'reasonEn': reason_en,
                'reasonBn': reason_bn,
            })
        return suggestions

    @api.model
    def toggle_weekly_swap(self, enabled, hall_id=None):
        self._check_officer_access()
        cfg = self._get_active_config(hall_id=hall_id)
        cfg.enable_weekly_swap = bool(enabled)
        cfg.action_regenerate_schedules()
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def update_config_notices(self, vals, hall_id=None):
        self._check_officer_access()
        cfg = self._get_active_config(hall_id=hall_id)
        allowed = {
            'institutionNameBn': 'institution_name_bn',
            'hallNameBn': 'hall_name_bn',
            'rosterTitleBn': 'roster_title_bn',
            'rosterPeriodBn': 'roster_period_bn',
            'officeHoursBn': 'office_hours_bn',
            'rosterStartDate': 'roster_start_date',
            'rosterEndDate': 'roster_end_date',
            'doorCardInstructionBn': 'door_card_instruction_bn',
            'workerMonthlyHeaderBn': 'worker_monthly_header_bn',
            'maintenanceRuleBn': 'maintenance_rule_bn',
            'emergencyBackupRuleBn': 'emergency_backup_rule_bn',
        }
        write_vals = {field: vals[key] for key, field in allowed.items() if key in vals}
        dates_changed = (
            ('roster_start_date' in write_vals and str(cfg.roster_start_date) != str(write_vals['roster_start_date']))
            or ('roster_end_date' in write_vals and str(cfg.roster_end_date) != str(write_vals['roster_end_date']))
        )
        if write_vals:
            cfg.write(write_vals)
        if dates_changed:
            cfg.action_regenerate_schedules()
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def apply_floor_rotation(self, mapping, new_start_date=False, new_end_date=False, new_period_bn=False, note='', hall_id=None):
        """Validate, archive current history, apply post rotation (updating post metadata), and regenerate."""
        self._check_officer_access()
        cfg = self._get_active_config(hall_id=hall_id)
        hall = cfg.hall_id
        Staff = self.env['dsl.hall.cleaning.staff']
        Post = self.env['dsl.hall.cleaning.post']
        History = self.env['dsl.hall.cleaning.rotation.history']

        staff_recs = Staff.search([('hall_id', '=', hall.id), ('active', '=', True)], order='sl asc')
        posts_by_code = {p.code: p for p in Post.search([('hall_id', '=', hall.id), ('active', '=', True)])}

        # Validate 1:1 post assignment (no duplicates, no unassigned posts)
        new_fks = []
        for s in staff_recs:
            nfk = (mapping or {}).get(str(s.id), s.floor_key)
            if nfk not in posts_by_code:
                raise ValidationError(_('Invalid post key "%s" for hall %s.') % (nfk, hall.name))
            new_fks.append((s, nfk))

        assigned_codes = [nfk for _, nfk in new_fks]
        if len(assigned_codes) != len(set(assigned_codes)):
            raise ValidationError(_('Duplicate post assignment detected! Every cleaner must have a unique post.'))

        # Validate off-day coverage before writing
        for day in DAY_ORDER:
            off_count = sum(1 for s, nfk in new_fks if posts_by_code[nfk].is_regular and s.weekly_off == day)
            avail_subs = sum(1 for s, nfk in new_fks if not posts_by_code[nfk].is_regular and s.weekly_off != day)
            if off_count > avail_subs:
                raise ValidationError(_(
                    'Off-day coverage gap on %s: %d regular cleaners are off, but only %d Relievers/Squads are working.'
                ) % (day, off_count, avail_subs))

        # Archive outgoing period into Assignment History
        History.search([('hall_id', '=', hall.id), ('period_start', '=', cfg.roster_start_date)]).unlink()
        hist_vals = []
        for s in staff_recs:
            hist_vals.append({
                'hall_id': hall.id,
                'config_id': cfg.id,
                'period_start': cfg.roster_start_date,
                'period_end': cfg.roster_end_date,
                'sl': s.sl,
                'staff_id': s.id,
                'staff_name': s.name,
                'staff_name_bn': s.name_bn,
                'employee_id_code': s.employee_id_code,
                'post_id': s.post_id.id if s.post_id else False,
                'floor_key': s.floor_key,
                'role_bn': s.assigned_role_bn,
            })
        if hist_vals:
            History.create(hist_vals)

        # Snapshot post metadata (so duty_category & auxiliary_responsibility transfer cleanly to new holder!)
        meta_by_fk = {}
        for s in staff_recs:
            meta_by_fk[s.floor_key] = {
                'assigned_role': s.assigned_role,
                'assigned_role_bn': s.assigned_role_bn,
                'duty_category': s.duty_category,
                'duty_category_bn': s.duty_category_bn,
                'auxiliary_responsibility': s.auxiliary_responsibility,
                'auxiliary_responsibility_bn': s.auxiliary_responsibility_bn,
            }

        changes = []
        for s, new_fk in new_fks:
            if s.floor_key != new_fk:
                old_p = posts_by_code.get(s.floor_key)
                new_p = posts_by_code[new_fk]
                changes.append(f"{s.name_bn}: {(old_p.name_bn if old_p else s.floor_key)} → {new_p.name_bn or new_fk}")
                meta = meta_by_fk.get(new_fk, {})
                s.write({
                    'post_id': new_p.id,
                    'floor_key': new_fk,
                    'assigned_role': meta.get('assigned_role') or new_p.name,
                    'assigned_role_bn': meta.get('assigned_role_bn') or new_p.name_bn or new_p.name,
                    'duty_category': meta.get('duty_category') or s.duty_category,
                    'duty_category_bn': meta.get('duty_category_bn') or s.duty_category_bn,
                    'auxiliary_responsibility': meta.get('auxiliary_responsibility') or '',
                    'auxiliary_responsibility_bn': meta.get('auxiliary_responsibility_bn') or '',
                })

        # Re-number SL in post sequence order
        for idx, s in enumerate(Staff.search([('hall_id', '=', hall.id), ('active', '=', True)], order='post_id, id'), start=1):
            if s.sl != idx:
                s.sl = idx

        cfg_vals = {}
        if new_start_date:
            cfg_vals['roster_start_date'] = new_start_date
        if new_end_date:
            cfg_vals['roster_end_date'] = new_end_date
        if new_period_bn:
            cfg_vals['roster_period_bn'] = new_period_bn
        if cfg_vals:
            cfg.write(cfg_vals)

        cfg.action_regenerate_schedules()

        if changes or cfg_vals:
            self.env['dsl.hall.cleaning.rotation.log'].create({
                'hall_id': hall.id,
                'config_id': cfg.id,
                'period_bn': cfg.roster_period_bn,
                'note': note or f"ফ্লোর পালাবদল সম্পন্ন ({len(changes)} জন কর্মীর এলাকা পরিবর্তিত)",
                'changes_detail': '\n'.join(changes) if changes else 'মেয়াদ হালনাগাদ করা হয়েছে',
            })
        return self.get_roster_bundle(hall_id=hall.id)

    # ==================== INLINE CRUD & MULTI-HALL ONBOARDING ====================

    @api.model
    def onboard_hall(self, hall_id, start_date=False, end_date=False, include_exterior=True, reliever_count=2, squad_count=1):
        """Initialize cleaning roster posts, routines, notices & schedule for ANY hall (dsl.sl)."""
        self._check_officer_access()
        hall = self.env['dsl.sl'].browse(int(hall_id))
        if not hall.exists():
            raise UserError(_('Selected Hall does not exist.'))

        from .seed_data import seed_generic_hall_defaults
        cfg = seed_generic_hall_defaults(
            self.env,
            hall,
            start_date=start_date or '2026-12-14',
            end_date=end_date or '2027-01-12',
            include_exterior=bool(include_exterior),
            reliever_count=int(reliever_count or 2),
            squad_count=int(squad_count or 1),
        )
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def save_staff_row(self, staff_id, vals, hall_id=None):
        self._check_officer_access()
        Staff = self.env['dsl.hall.cleaning.staff']
        Post = self.env['dsl.hall.cleaning.post']
        cfg = self._get_active_config(hall_id=hall_id)
        allowed = {
            'name': 'name',
            'nameBn': 'name_bn',
            'employeeId': 'employee_id_code',
            'weeklyOff': 'weekly_off',
            'assignedRoleBn': 'assigned_role_bn',
            'auxiliaryResponsibilityBn': 'auxiliary_responsibility_bn',
            'floorKey': 'floor_key',
        }
        wvals = {f: vals[k] for k, f in allowed.items() if k in vals}
        if staff_id:
            staff = Staff.browse(int(staff_id))
            if staff.exists() and wvals:
                if 'floor_key' in wvals:
                    post = Post.search([('hall_id', '=', staff.hall_id.id), ('code', '=', wvals['floor_key'])], limit=1)
                    if post:
                        wvals['post_id'] = post.id
                staff.write(wvals)
        else:
            wvals['hall_id'] = cfg.hall_id.id
            wvals['sl'] = Staff.search_count([('hall_id', '=', cfg.hall_id.id)]) + 1
            if 'floor_key' in wvals:
                post = Post.search([('hall_id', '=', cfg.hall_id.id), ('code', '=', wvals['floor_key'])], limit=1)
                if post:
                    wvals['post_id'] = post.id
            Staff.create(wvals)
        cfg.action_regenerate_schedules()
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def delete_staff_row(self, staff_id, hall_id=None):
        self._check_officer_access()
        staff = self.env['dsl.hall.cleaning.staff'].browse(int(staff_id))
        hid = staff.hall_id.id if staff.exists() else hall_id
        if staff.exists():
            staff.unlink()
            for idx, rec in enumerate(self.env['dsl.hall.cleaning.staff'].search([('hall_id', '=', hid)], order='sl asc, id asc'), start=1):
                rec.sl = idx
            cfg = self._get_active_config(hall_id=hid)
            if cfg:
                cfg.action_regenerate_schedules()
        return self.get_roster_bundle(hall_id=hid)

    @api.model
    def save_routine_row(self, routine_id, vals, hall_id=None):
        self._check_officer_access()
        cfg = self._get_active_config(hall_id=hall_id)
        Routine = self.env['dsl.hall.cleaning.routine']
        wvals = {
            'time_slot_bn': vals.get('timeSlotBn', ''),
            'time_range': vals.get('timeRange', vals.get('timeSlotBn', '')),
            'duration_bn': vals.get('durationBn', ''),
            'duration': vals.get('duration', vals.get('durationBn', '')),
            'task_title_bn': vals.get('taskTitleBn', ''),
            'title': vals.get('title', vals.get('taskTitleBn', '')),
            'task_detail_bn': vals.get('taskDetailBn', ''),
            'details': vals.get('details', vals.get('taskDetailBn', '')),
        }
        if routine_id:
            rec = Routine.browse(int(routine_id))
            if rec.exists():
                rec.write(wvals)
        else:
            wvals['hall_id'] = cfg.hall_id.id
            wvals['sequence'] = (Routine.search_count([('hall_id', '=', cfg.hall_id.id)]) + 1) * 10
            Routine.create(wvals)
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def delete_routine_row(self, routine_id, hall_id=None):
        self._check_officer_access()
        rec = self.env['dsl.hall.cleaning.routine'].browse(int(routine_id))
        hid = rec.hall_id.id if rec.exists() else hall_id
        if rec.exists():
            rec.unlink()
        return self.get_roster_bundle(hall_id=hid)

    @api.model
    def save_auxiliary_row(self, aux_id, vals, hall_id=None):
        self._check_officer_access()
        cfg = self._get_active_config(hall_id=hall_id)
        Aux = self.env['dsl.hall.cleaning.auxiliary']
        wvals = {
            'task_title_bn': vals.get('taskTitleBn', ''),
            'task_title': vals.get('taskTitle', vals.get('taskTitleBn', '')),
            'frequency_bn': vals.get('frequencyBn', ''),
            'frequency': vals.get('frequency', vals.get('frequencyBn', '')),
            'duration_bn': vals.get('durationBn', ''),
            'time_slot_bn': vals.get('timeSlotBn', ''),
            'time_slot': vals.get('timeSlot', vals.get('timeSlotBn', '')),
            'assigned_staff_bn': vals.get('assignedStaffBn', ''),
            'assigned_staff': vals.get('assignedStaff', vals.get('assignedStaffBn', '')),
            'floors_or_zones_bn': vals.get('floorsOrZonesBn', ''),
            'verification_method_bn': vals.get('verificationMethodBn', ''),
        }
        if aux_id:
            rec = Aux.browse(int(aux_id))
            if rec.exists():
                rec.write(wvals)
        else:
            wvals['hall_id'] = cfg.hall_id.id
            wvals['sequence'] = (Aux.search_count([('hall_id', '=', cfg.hall_id.id)]) + 1) * 10
            Aux.create(wvals)
        return self.get_roster_bundle(hall_id=cfg.hall_id.id)

    @api.model
    def delete_auxiliary_row(self, aux_id, hall_id=None):
        self._check_officer_access()
        rec = self.env['dsl.hall.cleaning.auxiliary'].browse(int(aux_id))
        hid = rec.hall_id.id if rec.exists() else hall_id
        if rec.exists():
            rec.unlink()
        return self.get_roster_bundle(hall_id=hid)

    @api.model
    def save_schedule_line(self, line_id, vals, hall_id=None):
        self._check_officer_access()
        line = self.env['dsl.hall.cleaning.schedule'].browse(int(line_id))
        hid = line.hall_id.id if line.exists() else hall_id
        if line.exists():
            allowed = {
                'morningRoomsStr': 'morning_rooms',
                'starRoom': 'star_room',
                'activeWorkerNameBn': 'active_worker_name_bn',
                'substituteNoteBn': 'substitute_note_bn',
                'specialTaskBn': 'special_task_bn',
            }
            wvals = {f: vals[k] for k, f in allowed.items() if k in vals}
            if wvals:
                line.write(wvals)
        return self.get_roster_bundle(hall_id=hid)

    @api.model
    def reset_default_roster(self):
        self._check_admin_access()
        from .seed_data import seed_default_hall_cleaning_records
        seed_default_hall_cleaning_records(self.env, force_reset=True)
        return self.get_roster_bundle()

    # ==================== SUPERVISOR DAILY OPERATIONS BOARD RPCs ====================

    @api.model
    def get_daily_board(self, hall_id=None, date_iso=False):
        """Return roll call, backup dispatch, supervisor inspection checklist & room exceptions for one day."""
        self._check_supervisor_access()
        cfg = self._get_active_config(hall_id=hall_id)
        if not cfg:
            return {}
        target_date = fields.Date.from_string(date_iso) if date_iso else cfg.roster_start_date
        if target_date < cfg.roster_start_date or target_date > cfg.roster_end_date:
            target_date = cfg.roster_start_date

        day_en = target_date.strftime('%A')
        Staff = self.env['dsl.hall.cleaning.staff']
        Att = self.env['dsl.hall.cleaning.daily.attendance']
        SupLine = self.env['dsl.hall.cleaning.supervisor.line']
        Sched = self.env['dsl.hall.cleaning.schedule']
        RoomLog = self.env['dsl.hall.cleaning.room.log']

        staff_list = Staff.search([('hall_id', '=', cfg.hall_id.id), ('active', '=', True)], order='sl asc')
        att_by_staff = {
            a.staff_id.id: a
            for a in Att.search([('config_id', '=', cfg.id), ('date', '=', target_date)])
        }

        squad_backups = [s for s in staff_list if not Staff._is_regular_staff(s) and s.weekly_off != day_en]
        attendance_rows = []
        for s in staff_list:
            if not Staff._is_regular_staff(s):
                continue
            rec = att_by_staff.get(s.id)
            is_off = s.weekly_off == day_en
            status = rec.status if rec else ('weekly_off' if is_off else 'present')
            backup = rec.backup_staff_id if rec else False
            on_duty = s.name_bn
            on_duty_en = s.name
            if status == 'weekly_off':
                on_duty = s.designated_substitute_bn
                on_duty_en = s.designated_substitute
            elif status == 'absent_covered' and backup:
                on_duty = f"{backup.name_bn} ({backup.post_id.name_bn if backup.post_id else backup.floor_key})"
                on_duty_en = f"{backup.name} ({backup.floor_key} Backup)"
            elif status == 'absent_uncovered':
                on_duty = 'বদলি অপেক্ষমাণ'
                on_duty_en = 'Uncovered'

            attendance_rows.append({
                'staffId': s.id,
                'name': s.name,
                'nameBn': s.name_bn,
                'postName': s.post_id.name if s.post_id else s.floor_key,
                'postNameBn': s.post_id.name_bn if s.post_id else s.floor_key,
                'status': status,
                'backupStaffId': backup.id if backup else False,
                'onDutyName': on_duty_en,
                'onDutyNameBn': on_duty,
                'note': rec.note if rec else '',
            })

        sup_line = SupLine.search([('config_id', '=', cfg.id), ('date', '=', target_date)], limit=1)
        sup_data = {
            'id': sup_line.id if sup_line else False,
            'isOff': sup_line.is_off if sup_line else False,
            'groupKey': sup_line.group_key if sup_line else '',
            'order': sup_line.inspection_order if sup_line else '',
            'orderBn': sup_line.inspection_order_bn if sup_line else '',
            'surprise': sup_line.surprise_check if sup_line else '',
            'surpriseBn': sup_line.surprise_check_bn if sup_line else '',
            'corridorOk': sup_line.corridor_ok if sup_line else False,
            'washroomOk': sup_line.washroom_ok if sup_line else False,
            'roomCardSigned': sup_line.room_card_signed if sup_line else False,
            'stairsOk': sup_line.stairs_ok if sup_line else False,
            'notes': sup_line.notes if sup_line else '',
        }

        # Room logs for target_date
        existing_logs = {
            (rl.room_code, rl.is_star_clean): rl
            for rl in RoomLog.search([('config_id', '=', cfg.id), ('date', '=', target_date)])
        }
        day_scheds = Sched.search([('config_id', '=', cfg.id), ('date', '=', target_date)], order='id asc')
        room_rows = []
        for sc in day_scheds:
            m_rooms = [r.strip() for r in (sc.morning_rooms or '').split(',') if r.strip()]
            slots = ['11:30–11:50', '12:00–12:20', '12:30–12:50']
            for idx, rm in enumerate(m_rooms):
                if rm in ('সাপ্তাহিক ছুটি', 'Weekly Off'):
                    continue
                slot = slots[idx] if idx < len(slots) else '11:30–01:00'
                rl = existing_logs.get((rm, False))
                room_rows.append({
                    'scheduleId': sc.id,
                    'postId': sc.post_id.id if sc.post_id else False,
                    'floorKey': sc.floor_key,
                    'roomCode': rm,
                    'timeSlot': slot,
                    'isStarClean': False,
                    'workerName': sc.active_worker_name,
                    'workerNameBn': sc.active_worker_name_bn,
                    'state': rl.state if rl else 'pending',
                    'rescheduledDate': rl.rescheduled_date.isoformat() if (rl and rl.rescheduled_date) else '',
                    'note': rl.note if rl else '',
                })
            if sc.star_room and sc.star_room not in ('ছুটি', 'OFF', '-'):
                rl = existing_logs.get((sc.star_room, True))
                room_rows.append({
                    'scheduleId': sc.id,
                    'postId': sc.post_id.id if sc.post_id else False,
                    'floorKey': sc.floor_key,
                    'roomCode': sc.star_room,
                    'timeSlot': '03:10–04:00',
                    'isStarClean': True,
                    'workerName': sc.active_worker_name,
                    'workerNameBn': sc.active_worker_name_bn,
                    'state': rl.state if rl else 'pending',
                    'rescheduledDate': rl.rescheduled_date.isoformat() if (rl and rl.rescheduled_date) else '',
                    'note': rl.note if rl else '',
                })

        return {
            'dateIso': target_date.isoformat(),
            'dayNameEn': day_en,
            'dayNameBn': DAY_BN.get(day_en, day_en),
            'backupCandidates': [{'id': b.id, 'name': b.name, 'nameBn': b.name_bn, 'floorKey': b.floor_key} for b in squad_backups],
            'attendance': attendance_rows,
            'supervisor': sup_data,
            'roomLogs': room_rows,
        }

    @api.model
    def set_daily_attendance(self, hall_id, date_iso, staff_id, status, backup_staff_id=False, note=''):
        self._check_supervisor_access()
        cfg = self._get_active_config(hall_id=hall_id)
        dt = fields.Date.from_string(date_iso)
        Att = self.env['dsl.hall.cleaning.daily.attendance']
        staff = self.env['dsl.hall.cleaning.staff'].browse(int(staff_id))
        rec = Att.search([('config_id', '=', cfg.id), ('date', '=', dt), ('staff_id', '=', staff.id)], limit=1)
        vals = {
            'config_id': cfg.id,
            'date': dt,
            'staff_id': staff.id,
            'post_id': staff.post_id.id if staff.post_id else False,
            'status': status,
            'backup_staff_id': int(backup_staff_id) if backup_staff_id else False,
            'note': note or '',
        }
        if rec:
            rec.write(vals)
        else:
            Att.create(vals)
        return self.get_daily_board(hall_id=cfg.hall_id.id, date_iso=date_iso)

    @api.model
    def update_supervisor_checklist(self, line_id, vals):
        self._check_supervisor_access()
        line = self.env['dsl.hall.cleaning.supervisor.line'].browse(int(line_id))
        if line.exists():
            allowed = {'corridor_ok', 'washroom_ok', 'room_card_signed', 'stairs_ok', 'notes'}
            wvals = {k: vals[k] for k in allowed if k in vals}
            if wvals:
                line.write(wvals)
        return True

    @api.model
    def save_room_log_status(self, hall_id, date_iso, floor_key, room_code, is_star_clean, state, rescheduled_date=False, note=''):
        self._check_supervisor_access()
        cfg = self._get_active_config(hall_id=hall_id)
        dt = fields.Date.from_string(date_iso)
        RoomLog = self.env['dsl.hall.cleaning.room.log']
        sched = self.env['dsl.hall.cleaning.schedule'].search([
            ('config_id', '=', cfg.id), ('date', '=', dt), ('floor_key', '=', floor_key)
        ], limit=1)
        rec = RoomLog.search([
            ('config_id', '=', cfg.id), ('date', '=', dt),
            ('room_code', '=', room_code), ('is_star_clean', '=', bool(is_star_clean)),
        ], limit=1)
        vals = {
            'config_id': cfg.id,
            'schedule_id': sched.id if sched else False,
            'post_id': sched.post_id.id if (sched and sched.post_id) else False,
            'room_code': room_code,
            'date': dt,
            'is_star_clean': bool(is_star_clean),
            'state': state,
            'rescheduled_date': fields.Date.from_string(rescheduled_date) if (state == 'staff_busy' and rescheduled_date) else False,
            'note': note or '',
        }
        if rec:
            rec.write(vals)
        else:
            RoomLog.create(vals)
        return self.get_daily_board(hall_id=cfg.hall_id.id, date_iso=date_iso)

    @api.model
    def mark_remaining_rooms_cleaned(self, hall_id, date_iso, floor_key=False):
        self._check_supervisor_access()
        cfg = self._get_active_config(hall_id=hall_id)
        dt = fields.Date.from_string(date_iso)
        Sched = self.env['dsl.hall.cleaning.schedule']
        RoomLog = self.env['dsl.hall.cleaning.room.log']
        dom = [('config_id', '=', cfg.id), ('date', '=', dt)]
        if floor_key:
            dom.append(('floor_key', '=', floor_key))
        existing = {
            (rl.room_code, rl.is_star_clean): rl
            for rl in RoomLog.search([('config_id', '=', cfg.id), ('date', '=', dt)])
        }
        create_vals = []
        for sc in Sched.search(dom):
            m_rooms = [r.strip() for r in (sc.morning_rooms or '').split(',') if r.strip()]
            for rm in m_rooms:
                if rm in ('সাপ্তাহিক ছুটি', 'Weekly Off'):
                    continue
                rl = existing.get((rm, False))
                if rl and rl.state == 'pending':
                    rl.state = 'cleaned'
                elif not rl:
                    create_vals.append({
                        'config_id': cfg.id, 'schedule_id': sc.id,
                        'post_id': sc.post_id.id if sc.post_id else False,
                        'room_code': rm, 'date': dt, 'is_star_clean': False, 'state': 'cleaned',
                    })
            if sc.star_room and sc.star_room not in ('ছুটি', 'OFF', '-'):
                rl = existing.get((sc.star_room, True))
                if rl and rl.state == 'pending':
                    rl.state = 'cleaned'
                elif not rl:
                    create_vals.append({
                        'config_id': cfg.id, 'schedule_id': sc.id,
                        'post_id': sc.post_id.id if sc.post_id else False,
                        'room_code': sc.star_room, 'date': dt, 'is_star_clean': True, 'state': 'cleaned',
                    })
        if create_vals:
            RoomLog.create(create_vals)
        return self.get_daily_board(hall_id=cfg.hall_id.id, date_iso=date_iso)
