# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class OpdStudentLedger(models.Model):
    _name = "opd.student.ledger"
    _description = 'Student Ledger'

    student_id = fields.Many2one(comodel_name="dsl.student", string="Student Name")
    student = fields.Char(related="student_id.student_id")
    student_photo = fields.Binary(related="student_id.image_1920")
    student_gender = fields.Selection(related="student_id.gender")
    student_blood_group = fields.Selection(string="Blood Group", related="student_id.blood_group")
    student_email = fields.Char(related="student_id.email")
    student_mobile = fields.Char(related="student_id.mobile")
    student_emergency_contact_info = fields.Char(related="student_id.emergency_contact_info")
    student_user_id = fields.Many2one(related="student_id.user_id")
    student_partner_id = fields.Many2one(related="student_id.partner_id")
    student_course_id = fields.Many2one(related="student_id.course_id", store=True)
    student_batch_id = fields.Many2one(related="student_id.batch_id")
    student_semester_type = fields.Many2one(related="student_id.semester_type")
    student_student_type_id = fields.Many2one(related="student_id.student_type_id")
    student_education_shift_id = fields.Many2one(related="student_id.education_shift_id")
    student_department_id = fields.Many2one(related="student_id.course_id.department_id")
    student_academic_faculty_id = fields.Many2one(related="student_id.course_id.department_id.academic_faculty_id")

    semester_code = fields.Char(string='Semester ID')
    transaction_date = fields.Date(string='Transaction Date')
    collected_by = fields.Char(string='Collected By')
    head_description = fields.Char(string='Particulars')
    debit = fields.Float(string='Debit')
    credit = fields.Float(string='Credit')
    others = fields.Float(string='Others')

    _sql_constraints = [
        ('sequence_unique', 'unique(sequence)', 'Sequence already exists!'),
    ]
