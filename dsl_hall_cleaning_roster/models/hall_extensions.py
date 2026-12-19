# -*- coding: utf-8 -*-
from odoo import api, fields, models
from .roster_constants import WEEKDAYS


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    is_hall_cleaner = fields.Boolean(string='Is Hall Cleaner', default=False, tracking=True)
    name_bn = fields.Char(string='Name (Bangla)')
    cleaner_id_code = fields.Char(string='Cleaner / Badge ID', copy=False, index=True)
    cleaner_weekly_off = fields.Selection(
        WEEKDAYS,
        string='Permanent Weekly Off',
        default='Friday',
        tracking=True,
        help="Cleaner's permanent weekly off-day. Preserved across monthly post rotations.",
    )
    hall_sl_id = fields.Many2one('dsl.sl', string='Assigned Hall', tracking=True)


class DslLevel(models.Model):
    _inherit = 'dsl.level'

    floor_code = fields.Char(
        string='Cleaning Floor Code',
        help="Short code used in cleaning roster (e.g. G, 1, 2..15).",
    )
    floor_category = fields.Selection([
        ('ground', 'Ground Floor (Common Halls)'),
        ('floor_1', 'Floor 1 (Mixed Residential & Offices)'),
        ('residential', 'Residential Floor'),
    ], string='Cleaning Floor Category', default='residential')
    washroom_zone_count = fields.Integer(string='Washroom Zones', default=2)
    inspection_group = fields.Selection([
        ('A', 'Group A'),
        ('B', 'Group B'),
        ('C', 'Group C'),
    ], string='Inspection Group', default='A')


class DslRoom(models.Model):
    _inherit = 'dsl.room'

    room_category = fields.Selection([
        ('residential', 'Residential Room'),
        ('common_hall', 'Common Hall / Prayer / Study / TV'),
        ('office', 'Administrative Office'),
    ], string='Cleaning Category', default='residential')
