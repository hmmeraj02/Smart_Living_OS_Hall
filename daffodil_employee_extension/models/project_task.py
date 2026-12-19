# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProjectTask(models.Model):
    _inherit = "project.task"
    _description = 'Task'

    office_employee_id = fields.Char(
        string='Employee ID',
        compute='_compute_office_employee_id',
        search='_search_office_employee_id',
        store=True,
    )

    @api.depends('user_ids.employee_id.employee_id')
    def _compute_office_employee_id(self):
        for task in self:
            emp_ids = task.user_ids.mapped('employee_id.employee_id')
            task.office_employee_id = ', '.join([eid for eid in emp_ids if eid])

    def _search_office_employee_id(self, operator, value):
        return [('user_ids.employee_id.employee_id', operator, value)]
