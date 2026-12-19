# -*- coding: utf-8 -*-
# © 2018-Today Aktiv Software (http://aktivsoftware.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    apply_sandwich_on_global_leave = fields.Boolean(
        string="Apply Sandwich on Global Leaves",
        default=False,
        help="If checked, Global Time Off (Public Holidays) will be counted as sandwich days (leaves) if they fall within a leave period."
    )
