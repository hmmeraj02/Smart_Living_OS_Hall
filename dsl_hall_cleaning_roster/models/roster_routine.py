# -*- coding: utf-8 -*-
from odoo import fields, models
from .roster_constants import WEEKDAYS


class DslHallCleaningRoutine(models.Model):
    _name = 'dsl.hall.cleaning.routine'
    _description = 'Hall Daily Cleaning Routine Slot'
    _order = 'hall_id, sequence asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    time_range = fields.Char(string='Time Slot (EN)')
    time_slot_bn = fields.Char(string='সময়সূচি (Time Slot)', required=True)
    duration = fields.Char(string='Duration (EN)')
    duration_bn = fields.Char(string='সময়কাল (Duration)')
    title = fields.Char(string='Task Title (EN)')
    task_title_bn = fields.Char(string='কাজের শিরোনাম (Task Title)', required=True)
    details = fields.Text(string='Details (EN)')
    task_detail_bn = fields.Text(string='বিস্তারিত বিবরণ (Task Detail)')
    category = fields.Char(string='Category', default='daily')


class DslHallCleaningRoleRoutine(models.Model):
    _name = 'dsl.hall.cleaning.role.routine'
    _description = 'Role & Weekday Routine Overrides'
    _order = 'hall_id, role_key, sequence asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    role_key = fields.Char(
        string='Role Key',
        required=True,
        index=True,
        help="e.g. G, 1, EXT_FRONT, EXT_BACK, SQUAD_1, SQUAD_2, SQUAD_3, REL, SUPERVISOR",
    )
    day_en = fields.Selection(
        [('All', 'All Working Days')] + WEEKDAYS,
        string='Weekday',
        required=True,
        default='All',
    )
    time_bn = fields.Char(string='Time (BN)', required=True)
    time_en = fields.Char(string='Time (EN)')
    work_bn = fields.Text(string='Work Description (BN)', required=True)
    work_en = fields.Text(string='Work Description (EN)')


class DslHallCleaningAuxiliary(models.Model):
    _name = 'dsl.hall.cleaning.auxiliary'
    _description = 'Hall Auxiliary & Special Duties'
    _order = 'hall_id, sequence asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    code = fields.Char(string='Code')
    task_title = fields.Char(string='Task Title (EN)')
    task_title_bn = fields.Char(string='সহায়ক কাজের নাম', required=True)
    frequency = fields.Char(string='Frequency (EN)')
    frequency_bn = fields.Char(string='কতবার (Frequency)')
    duration = fields.Char(string='Duration (EN)')
    duration_bn = fields.Char(string='সময়কাল (Duration)')
    time_slot = fields.Char(string='Time Slot (EN)')
    time_slot_bn = fields.Char(string='নির্ধারিত সময়')
    assigned_staff = fields.Char(string='Assigned Staff (EN)')
    assigned_staff_bn = fields.Char(string='দায়িত্বপ্রাপ্ত কর্মী')
    floors_or_zones = fields.Char(string='Zones (EN)')
    floors_or_zones_bn = fields.Char(string='তলা / এলাকা')
    verification_method = fields.Char(string='Verification (EN)')
    verification_method_bn = fields.Char(string='যাচাই পদ্ধতি')


class DslHallCleaningRotationHistory(models.Model):
    _name = 'dsl.hall.cleaning.rotation.history'
    _description = 'Hall Cleaner Post Assignment History'
    _order = 'period_start desc, sl asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall', required=True, ondelete='cascade', index=True)
    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster Period', ondelete='set null')
    period_start = fields.Date(string='Period Start', required=True, index=True)
    period_end = fields.Date(string='Period End', required=True)
    sl = fields.Integer(string='SL')
    staff_id = fields.Many2one('dsl.hall.cleaning.staff', string='Staff Record', ondelete='set null')
    staff_name = fields.Char(string='Staff Name (EN)')
    staff_name_bn = fields.Char(string='Staff Name (BN)')
    employee_id_code = fields.Char(string='Employee ID', index=True)
    post_id = fields.Many2one('dsl.hall.cleaning.post', string='Post', ondelete='set null')
    floor_key = fields.Char(string='Post Key', required=True)
    role_bn = fields.Char(string='Assigned Role')


class DslHallCleaningRotationLog(models.Model):
    _name = 'dsl.hall.cleaning.rotation.log'
    _description = 'Hall Floor Rotation Audit Log'
    _order = 'rotation_date desc, id desc'

    hall_id = fields.Many2one('dsl.sl', string='Hall', required=True, ondelete='cascade', index=True)
    config_id = fields.Many2one('dsl.hall.cleaning.config', string='Roster', ondelete='set null')
    rotation_date = fields.Datetime(string='Rotation Date', default=fields.Datetime.now, required=True)
    period_bn = fields.Char(string='Roster Period')
    user_id = fields.Many2one('res.users', string='Applied By', default=lambda self: self.env.user)
    note = fields.Char(string='Summary / Note')
    changes_detail = fields.Text(string='Post Changes Detail')
