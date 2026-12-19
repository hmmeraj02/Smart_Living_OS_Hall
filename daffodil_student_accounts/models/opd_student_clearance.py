# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
from odoo import http
from odoo.http import request
from datetime import datetime
import calendar, math, re, io, base64, os, json, werkzeug

import logging
_logger = logging.getLogger(__name__)


class StudentClearance(models.Model):
    _name = "opd.student.clearance"
    _description = "Student Clearance"

    name = fields.Char(string="Code", readonly=True)
    student_id = fields.Many2one(comodel_name='dsl.student', string='Student', tracking=True)
    student_id_string = fields.Char(string='Student ID', related="student_id.student_id", store="True")
    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user.id, readonly=True)
    employee_id = fields.Many2one(comodel_name='hr.employee', string="Employee", readonly=True)
    employee_id_id = fields.Char(related="employee_id.employee_id")
    partner_id = fields.Many2one(comodel_name="res.partner", string="Partner", store="True")

    semester_id = fields.Many2one(comodel_name="dsl.semester", string="Semester", tracking=True)
    semester_year = fields.Date(string="Year", tracking=True)
    semester_year_string = fields.Char(string="Year", tracking=True)
    semester_type_id = fields.Many2one(comodel_name="dsl.semester.type", string="Semester Type", related="semester_id.semester_type_id", store="True")
    semester_code = fields.Char(string="Semester Code", tracking=True)

    clearance_type = fields.Selection(
        [
            ('R', 'Registration Clearance'),
            ('M', 'Mid-Term Clearance'),
            ('F', 'Final Clearance'),
        ],
        string="Clearance Type",
        default="R"
    )

    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Text(string="Note")
    state = fields.Selection(
        [
            ('submit', 'Draft'),
            ('validate', 'Validated'),
        ],
        string="State",
        default="submit"
    )

    _sql_constraints = [
        ('code_unique', 'unique(name)', 'Name already exists!')
    ]


    @api.onchange("semester_year")
    def onchange_semester_year(self):
        for line in self:
            if line.semester_year:
                line.semester_year_string = str(line.semester_year.strftime("%Y"))

    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('opd.student.clearance')
        res = super(StudentClearance, self).create(vals)
        return res


    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'

