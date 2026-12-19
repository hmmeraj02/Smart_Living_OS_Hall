# -*- coding: utf-8 -*-
from odoo import fields, models


class HrContract(models.Model):
    _inherit = "hr.contract"
    _description = 'Contract'

    office_employee_id = fields.Char(
        string='Employee ID',
        related="employee_id.employee_id",
        store=True,
    )