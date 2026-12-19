# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class EmployeeLocationConfig(models.Model):
    _name = "dsl.employee.location"
    _description = "Hall / Location Configuration"
    _rec_name = "name"

    name = fields.Char(string='Location Name', required=True, help="e.g. Hall 1, Hall 2, Admin Block")
    employee_ids = fields.Many2many('hr.employee', string='Related Employees')
