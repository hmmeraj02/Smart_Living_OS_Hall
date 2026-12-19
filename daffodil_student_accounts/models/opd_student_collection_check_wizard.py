# -*- coding: utf-8 -*-
from datetime import datetime

import pytz
from dateutil import parser
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re
import requests
import json
from odoo.http import request
from odoo import http
from datetime import datetime, timezone


class OpdStudentCollectionCheckWizard(models.TransientModel):
    _name = "opd.student.collection.check.wizard"
    _description = "DIU Student Collection Check Wizard"

    student = fields.Char(string="Student ID")
    student_id = fields.Many2one(comodel_name="dsl.student", string="Student Name")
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

    student_education_shift = fields.Char(string="Shift")
    program_name = fields.Char(string="Program")
    batch_no = fields.Char(string="Batch")
    department_name = fields.Char(string="Department")
    faculty_name = fields.Char(string="Faculty")

    semester_id = fields.Many2one(comodel_name='dsl.semester', string="Semester", store=True, domain=[('is_active', '=', True)])
    semester_type_id = fields.Many2one(comodel_name='dsl.semester.type', string='Semester Type', related="semester_id.semester_type_id", store=True, domain=[('is_active', '=', True)])
    semester_year = fields.Date(string='Year', store=True)
    semester_year_string = fields.Char(string='Year', store=True)
    semester_code = fields.Char(string="Semester Code", tracking=True)

    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user, readonly=True)

    student_collection_line_ids = fields.One2many("opd.student.collection.check.wizard.line", "student_collection_check_id", string="Student Collection Check", tracking=True)
    student_collection_details_line_ids = fields.One2many("opd.student.collection.check.details.wizard.line", "student_collection_check_id", string="Student Collection Check Details", tracking=True)

    result = fields.Text(string='Result')


    @api.onchange("semester_year")
    def onchange_semester_year(self):
        for line in self:
            if line.semester_year:
                line.semester_year_string = str(line.semester_year.strftime("%Y"))


    def search_student_by_id(self):
        for line_item in self.student_collection_line_ids:
            line_item.unlink()

        for line_item in self.student_collection_details_line_ids:
            line_item.unlink()

        # self.is_student_ledger_result = False
        self.student_id = False
        self.student_photo = False
        self.student_gender = False
        self.student_blood_group = False
        self.student_email = False
        self.student_mobile = False
        self.student_emergency_contact_info = False
        self.student_user_id = False
        self.student_partner_id = False
        self.student_course_id = False
        self.student_batch_id = False
        self.student_semester_type = False
        self.student_student_type_id = False
        self.student_education_shift_id = False

        user = self.env.user
        responsible = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)

        data = self.get_student_account(self.student)
        if data:
            student = self.env['dsl.student'].sudo().search([('student_id', '=', self.student)], order="id desc", limit=1)
            if student:
                for line in student:
                    self.student_id = line.id
                studentPhoto = False
                if data['studentPhoto'] != "ZmlsZSBub3QgZm91bmQ=":
                    studentPhoto = data['studentPhoto']
                student.image_1920 = studentPhoto
            else:
                studentPhoto = False
                if data['studentPhoto'] != "ZmlsZSBub3QgZm91bmQ=":
                    studentPhoto = data['studentPhoto']

                student = self.env['dsl.student'].sudo().create({
                    'first_name': data['firstName'],
                    'last_name': " ",
                    'gender': "m",
                    'name': data['firstName'],
                    'birth_date': datetime.strptime("2021-10-31", '%Y-%m-%d').date(),
                    'mobile': data['mobile'],
                    'email': data['email'],
                    'image_1920': studentPhoto,
                    'student_id': self.student,
                })
                self.student_id = student.id
            self.student_education_shift = data['shift']
            self.program_name = data['programName']
            self.batch_no = data['batchNo']
            self.department_name = str(data['departmentName']) + "(" + str(data['deptShortName']) + ")"
            self.faculty_name = str(data['facultyName']) + "(" + str(data['facShortName']) + ")"

            if self.semester_id:
                self.semester_code = str(self.semester_year.strftime("%Y"))[-2:] + str(self.semester_id.number)
                student_payment_collection_list = self.get_student_payment_collection_list_semester_wise(self.semester_code, student.student_id)

            else:
                student_payment_collection_list = self.get_student_payment_collection_list(student.student_id)

            if student_payment_collection_list:
                for collection in student_payment_collection_list:
                    collection_details = []
                    print(collection)
                    if collection['rece_pay'] == "PAYMENT" and collection['received_by'] == responsible.employee_id:
                        for detail in collection['child']:
                            collection_details.append([0, 0, {
                                'puspose': detail['puspose'],
                                'amount_payable': detail['amount_payable'],
                                'amount_paid': detail['amount_paid'],
                                'description': detail['description'],
                            }])

                        payment_date = str(collection['payment_date']).split('.')
                        self.student_collection_line_ids = [
                            (0, 0, {
                                'payment_id': collection['payment_id'],
                                'payment_date': datetime.strptime(payment_date[0], '%Y-%m-%d %H:%M:%S'),
                                'student_id': collection['student_id'],
                                'received_by': collection['received_by'],
                                'payment_mode': collection['payment_mode'],
                                'bank': collection['bank'],
                                'check_no': collection['check_no'],
                                'semester_id': collection['semester_id'],
                                'tracer_no': collection['tracer_no'],
                                'collected_by': collection['collected_by'],
                                'client_ip': collection['client_ip'],
                                'rece_pay': collection['rece_pay'],
                                'total_payable': collection['total_payable'],
                                'total_paid': collection['total_paid'],
                                'notes': "" if collection['notes'] == 'False' else collection['notes'],
                                'student_collection_details_line_ids': collection_details,
                            })
                        ]


    def get_student_account(self, student_id):
        try:
            url = "http://api.diu.edu.bd/api/v1/studentDetails?clientId=kpiApp&clientSecret=r5ty45ehg56fger45tg4o&studentId=" + str(
                student_id)
            headers = {
                "Content-Type": "application/json",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.json()
                return data
        except:
            pass

    def get_student_payment_collection_list(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/parent/student/" + str(student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.json()
                return data
        except:
            pass

    def get_student_payment_collection_list_semester_wise(self, semester_id, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/parent/semester/" + str(semester_id) + "/student/" + str(student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.text
                return json.loads(data)
        except:
            pass


    def clear_all_info(self):
        self.clear_fields()
        for line_item in self.student_collection_line_ids:
            line_item.unlink()
        for line_item in self.student_collection_details_line_ids:
            line_item.unlink()

    def clear_all_semesters(self):
        for line in self:
            line.semester_id = False
            line.semester_type_id = False
            line.semester_year = False
            line.semester_year_string = False
            line.semester_code = False

    def clear_fields(self):
        self.student = False
        self.student_id = False
        self.student_photo = False
        self.student_gender = False
        self.student_blood_group = False
        self.student_email = False
        self.student_mobile = False
        self.student_emergency_contact_info = False
        self.student_user_id = False
        self.student_partner_id = False
        self.student_course_id = False
        self.student_batch_id = False
        self.student_semester_type = False
        self.student_student_type_id = False
        self.student_education_shift_id = False
        self.semester_id = False
        self.semester_type_id = False
        self.semester_year = False
        self.semester_year_string = False
        self.semester_code = False

        self.result = False
        self.env['ir.rule'].clear_caches()


class OpdStudentCollectionCheckWizardLine(models.TransientModel):
    _name = "opd.student.collection.check.wizard.line"
    _description = "DIU Student Collection Check Wizard Line"
    _order = "semester_id asc"

    student_collection_check_id = fields.Many2one(comodel_name='opd.student.collection.check.wizard', string="Student Collection Check")
    student_collection_details_line_ids = fields.One2many("opd.student.collection.check.details.wizard.line", "student_collection_check_wizard_id", string="Student Collection Check Details", tracking=True)
    payment_id = fields.Char(string='Payment ID')
    payment_date = fields.Datetime(string='Payment Date')
    student_id = fields.Char(string='Student ID')
    received_by = fields.Char(string='Received By')
    payment_mode = fields.Char(string='Payment Mode')
    bank = fields.Char(string='Bank')
    check_no = fields.Char(string='Check no.')
    semester_id = fields.Char(string='Semester Code')
    tracer_no = fields.Char(string='Tracer No.')
    collected_by = fields.Char(string='Collected By')
    client_ip = fields.Char(string='Client IP')
    rece_pay = fields.Char(string='Payment Type')
    total_payable = fields.Float(string='Total Payable')
    total_paid = fields.Float(string='Total Paid')
    notes = fields.Char(string='Notes')


class OpdStudentCollectionCheckWizardDetailsLine(models.TransientModel):
    _name = "opd.student.collection.check.details.wizard.line"
    _description = "DIU Student Collection Check Wizard Details Line"

    student_collection_check_id = fields.Many2one(comodel_name='opd.student.collection.list.wizard', string="Student Collection Check")
    student_collection_check_wizard_id = fields.Many2one(comodel_name='opd.student.collection.check.wizard.line', string="Student Collection Check Details")
    puspose = fields.Char(string='Purpose')
    amount_payable = fields.Float(string='Payable')
    amount_paid = fields.Float(string='Paid')
    description = fields.Char(string='Description')


