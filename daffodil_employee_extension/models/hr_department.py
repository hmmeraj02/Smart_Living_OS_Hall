# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HrDepartment(models.Model):
    _inherit = "hr.department"
    _description = 'Department'

    total_employees = fields.Integer(
        string='Total Employees',
        compute="_compute_total_employees",
    )

    @api.depends()
    def _compute_total_employees(self):
        for line in self:
            line.total_employees = self.env['hr.employee'].sudo().search_count([('department_id', '=', line.id)])
