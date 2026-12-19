# -*- coding: utf-8 -*-
from odoo import fields, models


class ResourceCalendarAttendance(models.Model):
    _inherit = 'resource.calendar.attendance'

    day_period = fields.Selection([
        ('morning', '1st Half'),
        ('lunch', 'Break'),
        ('afternoon', '2nd Half'),
    ], string='Day Period', required=True, default='morning')


class ResourceCalendar(models.Model):
    _inherit = 'resource.calendar'

    late_check_in_buffer = fields.Integer(
        string='Late Check-in Buffer (Minutes)',
        default=0,
        help="Buffer time in minutes allowed after shift start time before considering as late."
    )
