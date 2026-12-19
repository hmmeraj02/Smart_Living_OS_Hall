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


class OpdStudentLedgerWizard(models.TransientModel):
    _name = "opd.student.ledger.wizard"
    _description = "DIU Student Ledger Wizard"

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

    semester_id = fields.Many2one(comodel_name='dsl.semester', string="Semester", store=True,
                                  domain=[('is_active', '=', True)])
    semester_type_id = fields.Many2one(comodel_name='dsl.semester.type', string='Semester Type',
                                       related="semester_id.semester_type_id", store=True,
                                       domain=[('is_active', '=', True)])
    semester_year = fields.Date(string='Year', store=True)
    semester_year_string = fields.Char(string='Year', store=True)
    semester_code = fields.Char(string="Semester Code", tracking=True)

    total_payable_amount = fields.Float(string="Total Payable Amount", readonly=True)
    total_paid_amount = fields.Float(string="Total Paid Amount", readonly=True)
    total_due_balance = fields.Float(string="Balance/Total Due Amount", readonly=True)
    total_other_balance = fields.Float(string="Total Other Amount", readonly=True)

    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user,
                              readonly=True)

    student_ledger_details = fields.One2many("opd.student.ledger.wizard.line", "student_ledger_wizard_id",
                                             string="Student Ledger Details")
    student_ledger_result_details = fields.One2many("opd.student.ledger.result.line", "student_ledger_wizard_id",
                                                    string="Student Ledger Result Details")
    student_clearance_details = fields.One2many("opd.student.clearance.line", "student_ledger_wizard_id",
                                                string="Student Clearance Details")
    student_course_credit_details = fields.One2many("opd.student.ledger.course.credit", "student_ledger_wizard_id",
                                                    string="Student Course Credit")

    result = fields.Text(string='Result')
    is_student_ledger_details = fields.Boolean(string='Is Student Ledger Details', default=False, readonly=True)

    is_clearance_button = fields.Boolean(string='Clearance Button', default=True, readonly=True)

    # is_student_ledger_result = fields.Boolean(string='Is Student Ledger Result', default=False, readonly=True)

    @api.onchange("semester_year")
    def onchange_semester_year(self):
        for line in self:
            if line.semester_year:
                line.semester_year_string = str(line.semester_year.strftime("%Y"))

    def action_student_clearance(self):
        self.write({'is_clearance_button': False})
        for line_item in self.student_clearance_details:
            line_item.unlink()

        student_clearance = self.get_student_clearance(self.student)
        if self.semester_id:
            self.semester_code = str(self.semester_year.strftime("%Y"))[-2:] + str(self.semester_id.number)

        if student_clearance:
            for clearance in student_clearance:
                if clearance['semesterId'] == self.semester_code or self.semester_code == False:
                    self.student_clearance_details = [
                        (0, 0, {
                            'studentId': clearance['studentId'],
                            'semesterId': clearance['semesterId'],
                            'semesterName': clearance['semesterName'],
                            'regClearance': bool(clearance['regClearance']),
                            'midClearance': bool(clearance['midClearance']),
                            'finalClearance': bool(clearance['finalClearance']),
                            'regClearanceIcon': '<i class="fa fa-check text-success"/>' if bool(
                                clearance['regClearance']) == True else '<i class="fa fa-times text-danger"/>',
                            'midClearanceIcon': '<i class="fa fa-check text-success"/>' if bool(
                                clearance['midClearance']) == True else '<i class="fa fa-times text-danger"/>',
                            'finalClearanceIcon': '<i class="fa fa-check text-success"/>' if bool(
                                clearance['finalClearance']) == True else '<i class="fa fa-times text-danger"/>',
                            'regClearanceNote': 'Already Taken' if bool(
                                clearance['regClearance']) == True else 'Not Taken',
                            'midClearanceNote': 'Already Taken' if bool(
                                clearance['midClearance']) == True else 'Not Taken',
                            'finalClearanceNote': 'Already Taken' if bool(
                                clearance['finalClearance']) == True else 'Not Taken',
                            'student_education_shift': self.student_education_shift,
                            'program_name': self.program_name,
                            'batch_no': self.batch_no,
                            'department_name': self.department_name,
                            'faculty_name': self.faculty_name,
                            'student_id': self.student_id.id,
                            'semester': self.semester_id.id,
                            'semester_type_id': self.semester_type_id.id,
                            'semester_year': self.semester_year,
                        })
                    ]
        self.write({'is_clearance_button': True})

    def action_student_course_credit(self):
        for line_item in self.student_course_credit_details:
            line_item.unlink()

        if self.semester_id:
            self.semester_code = str(self.semester_year.strftime("%Y"))[-2:] + str(self.semester_id.number)
            student_clearance = self.get_student_semester_course_credit(self.semester_code, self.student)
        else:
            student_clearance = self.get_student_course_credit(self.student)

        if student_clearance:
            for clearance in student_clearance:
                self.student_course_credit_details = [
                    (0, 0, {
                        'studentId': clearance['student_id'],
                        'semesterId': clearance['semester_id'],
                        'courseId': clearance['course_id'],
                        'courseTitle': clearance['course_title'],
                        'courseType': clearance['course_type'],
                        'courseRegType': clearance['reg_type'],
                        'credit': clearance['credit'],
                        'amount': clearance['amount'],
                        'totalAmount': clearance['total_amount']
                    })
                ]

    def search_student_by_id(self):
        for line_item in self.student_ledger_details:
            line_item.unlink()

        for line_item in self.student_ledger_result_details:
            line_item.unlink()

        for line_item in self.student_clearance_details:
            line_item.unlink()

        for line_item in self.student_course_credit_details:
            line_item.unlink()

        self.is_student_ledger_details = False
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

        data = self.get_student_account(self.student)

        if data:
            student = self.env['dsl.student'].sudo().search([('student_id_string', '=', self.student)], order="id desc",
                                                           limit=1)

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
            self.env['opd.payment.ledger.history'].sudo().create({
                'student_id': student.id
            })
            self.student_education_shift = data['shift']
            self.program_name = data['programName']
            self.batch_no = data['batchNo']
            self.department_name = str(data['departmentName']) + "(" + str(data['deptShortName']) + ")"
            self.faculty_name = str(data['facultyName']) + "(" + str(data['facShortName']) + ")"

        # student_payment_info = self.get_student_payment_ledger(self.student)

        # if student_payment_info:
        #     self.total_payable_amount = float(student_payment_info['totalPayable'])
        #     self.total_paid_amount = float(student_payment_info['totalPaid'])
        #     self.total_due_balance = float(student_payment_info['balance'])

        student_result = self.get_student_ledger_result(student.student_id)
        # student_clearance = self.get_student_clearance(student.student_id)
        if self.semester_id:
            self.semester_code = str(self.semester_year.strftime("%Y"))[-2:] + str(self.semester_id.number)
            student_ledger = self.get_student_payment_ledger_semester_wise(self.semester_code, student.student_id)

            if student_result:
                for result in student_result:
                    if result['semesterId'] == self.semester_code:
                        self.student_ledger_result_details = [
                            (0, 0, {
                                'studentId': result['studentId'],
                                'semesterId': result['semesterId'],
                                'semesterCreditTaken': float(result['semesterCreditTaken']),
                                'semesterCreditEarned': float(result['semesterCreditEarned']),
                                'sGPA': float(result['sGPA']),
                                'cumCreditTaken': float(result['cumCreditTaken']),
                                'sigCreditTaken': float(result['sigCreditTaken']),
                                'creditCompleted': float(result['creditCompleted']),
                                'cGPA': float(result['cGPA']),
                                'semesterRetakeCredit': float(result['semesterRetakeCredit']),
                                'semesterImproveCredit': float(result['semesterImproveCredit']),
                                'cumRetakeCredit': float(result['cumRetakeCredit']),
                                'cumImproveCredit': float(result['cumImproveCredit']),
                                'cumDropSemester': int(result['cumDropSemester']),
                            })
                        ]

        else:
            student_ledger = self.get_student_payment_ledger_all(student.student_id)

            if student_result:
                for result in student_result:
                    self.student_ledger_result_details = [
                        (0, 0, {
                            'studentId': result['studentId'],
                            'semesterId': result['semesterId'],
                            'semesterCreditTaken': float(result['semesterCreditTaken']),
                            'semesterCreditEarned': float(result['semesterCreditEarned']),
                            'sGPA': float(result['sGPA']),
                            'cumCreditTaken': float(result['cumCreditTaken']),
                            'sigCreditTaken': float(result['sigCreditTaken']),
                            'creditCompleted': float(result['creditCompleted']),
                            'cGPA': float(result['cGPA']),
                            'semesterRetakeCredit': float(result['semesterRetakeCredit']),
                            'semesterImproveCredit': float(result['semesterImproveCredit']),
                            'cumRetakeCredit': float(result['cumRetakeCredit']),
                            'cumImproveCredit': float(result['cumImproveCredit']),
                            'cumDropSemester': int(result['cumDropSemester']),
                        })
                    ]

        if student_ledger:
            self.is_student_ledger_details = True
            student_total_payable = 0.00
            student_total_paid = 0.00
            student_other_balance = 0.00
            for ledger in student_ledger:
                self.student_ledger_details = [
                    (0, 0, {
                        'transactionDate': datetime.strptime(ledger['transactionDate'], "%Y-%m-%d").strftime(
                            "%Y-%m-%d"),
                        'semesterId': ledger['semesterId'],
                        'collectedBy': ledger['collectedBy'],
                        'headDescription': ledger['headDescription'],
                        'debit': float(ledger['debit']),
                        'credit': float(ledger['credit']),
                        'others': float(ledger['others']),
                    })
                ]
                student_total_payable = student_total_payable + float(ledger['debit'])
                student_total_paid = student_total_paid + float(ledger['credit'])
                student_other_balance = student_other_balance + float(ledger['others'])

            self.total_payable_amount = float(student_total_payable)
            self.total_paid_amount = float(student_total_paid)
            self.total_other_balance = float(student_other_balance)
            self.total_due_balance = float(student_total_paid) - float(student_total_payable)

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

    def get_student_payment_ledger(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/student/" + str(student_id)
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

    def get_student_payment_ledger_semester_wise(self, semester_id, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/semester/" + str(
                semester_id) + "/student/" + str(student_id)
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

    def get_student_payment_ledger_all(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/all/student/" + str(student_id)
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

    def get_student_ledger_result(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-result-sgpa/student/" + str(student_id)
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

    def get_student_clearance(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-clearance/student/" + str(student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.text
                print(data)
                return json.loads(data)
        except:
            pass

    def get_student_course_credit(self, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-course-credit-payment/student/" + str(student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.text
                print(data)
                return json.loads(data)
        except:
            pass

    def get_student_semester_course_credit(self, semester_id, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-course-credit-payment/semester/" + semester_id + "/student/" + str(
                student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.text
                print(data)
                return json.loads(data)
        except:
            pass

    def print_student_ledger(self):
        notification = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': ('Failed'),
                'message': 'Failed to Show.',
                'type': 'danger',  # types: success,warning,danger,info
                'sticky': False,  # True/False will display for few seconds if false
            },
        }

        dt = datetime.now()
        tz_name = self._context.get('tz') or self.env.user.tz
        utc_timestamp = pytz.utc.localize(dt, is_dst=False)  # UTC = no DST
        if tz_name:
            try:
                context_tz = pytz.timezone(tz_name)
                present_date = utc_timestamp.astimezone(context_tz).strftime('%A %d %B %Y %I.%M %p')
            except Exception:
                print("Failed to compute context/client-specific timestamp")

        all_reports = []

        for line in self.student_ledger_details:
            report = {
                'transactionDate': line.transactionDate.strftime('%b %d, %Y'),
                'semesterId': line.semesterId,
                'collectedBy': line.collectedBy,
                'headDescription': line.headDescription,
                'debit': line.debit,
                'credit': line.credit,
                'others': line.others,
            }
            all_reports.append(report)

        return self.env.ref('daffodil_student_accounts.report_opd_student_ledger') \
            .report_action(self, {'student_id': self.student,
                                  'student_name': self.student_id.name,
                                  'student_mobile': self.student_mobile,
                                  'student_email': self.student_email,
                                  'total_payable_amount': self.total_payable_amount,
                                  'total_paid_amount': self.total_paid_amount,
                                  'total_due_balance': self.total_due_balance,
                                  'total_other_balance': self.total_other_balance,
                                  'present_date': present_date,
                                  'student_ledger': all_reports}, config=False)

    def clear_all_info(self):
        self.clear_fields()
        for line_item in self.student_ledger_details:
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

        self.is_student_ledger_details = False

        self.semester_id = False
        self.semester_type_id = False
        self.semester_year = False
        self.semester_year_string = False
        self.semester_code = False

        self.total_payable_amount = False
        self.total_paid_amount = False
        self.total_due_balance = False
        self.total_other_balance = False

        self.result = False
        self.env['ir.rule'].clear_caches()

    def action_opd_student_give_clearance_wizard(self):
        if self.semester_id:
            self.semester_code = str(self.semester_year.strftime("%Y"))[-2:] + str(self.semester_id.number)
            return {
                'name': _('Clearance Give'),
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'view_id': self.env.ref('daffodil_student_accounts.opd_student_give_clearance_new_wizard_form_view').id,
                # 'res_model': 'object',
                'res_model': 'opd.student.clearance.line',
                'target': 'new',
                'context': {
                    'default_student_id': self.student_id.id,
                    'default_semester': self.semester_id.id,
                    'default_semester_type_id': self.semester_type_id.id,
                    'default_semester_year': self.semester_year,

                    'default_studentId': str(self.student),
                    'default_semesterId': str(self.semester_code),
                    'default_semesterName': self.semester_id.name,
                    'default_regClearance': False,
                    'default_midClearance': False,
                    'default_finalClearance': False,
                    'default_regClearanceNote': "",
                    'default_midClearanceNote': "",
                    'default_finalClearanceNote': "",

                    'default_student_education_shift': "",
                    'default_program_name': "",
                    'default_batch_no': "",
                    'default_department_name': "",
                    'default_faculty_name': "",
                },
            }
        else:
            raise ValidationError("Select Semester")


class OpdStudentLedgerWizardLine(models.TransientModel):
    _name = "opd.student.ledger.wizard.line"
    _description = "Student Ledger Details"
    _order = "transactionDate,headDescription asc"

    student_ledger_wizard_id = fields.Many2one(comodel_name='opd.student.ledger.wizard',
                                               string="Student Ledger Details")
    semesterId = fields.Char(string='Semester ID')
    transactionDate = fields.Date(string='Transaction Date')
    collectedBy = fields.Char(string='Collected By')
    headDescription = fields.Char(string='Particulars')
    debit = fields.Float(string='Debit')
    credit = fields.Float(string='Credit')
    others = fields.Float(string='Others')


class OpdStudentLedgerResultWizardLine(models.TransientModel):
    _name = "opd.student.ledger.result.line"
    _description = "Student Ledger Result Details"
    _order = "semesterId asc"

    student_ledger_wizard_id = fields.Many2one(comodel_name='opd.student.ledger.wizard',
                                               string="Student Ledger Details")
    studentId = fields.Char(string='Student ID')
    semesterId = fields.Char(string='SEM', digits=(12, 1))
    semesterCreditTaken = fields.Float(string='SCT', digits=(12, 1))
    semesterCreditEarned = fields.Float(string='SCE', digits=(12, 1))
    sGPA = fields.Float(string='SGPA', digits=(12, 1))
    cumCreditTaken = fields.Float(string='CumCr', digits=(12, 1))
    sigCreditTaken = fields.Float(string='SigCr', digits=(12, 1))
    creditCompleted = fields.Float(string='CrComp', digits=(12, 1))
    cGPA = fields.Float(string='CGPA', digits=(12, 1))
    semesterRetakeCredit = fields.Float(string='S.Ret', digits=(12, 1))
    semesterImproveCredit = fields.Float(string='S.Imp', digits=(12, 1))
    cumRetakeCredit = fields.Float(string='C.Ret', digits=(12, 1))
    cumImproveCredit = fields.Float(string='C.Imp', digits=(12, 1))
    cumDropSemester = fields.Integer(string='C.Dr')


class StudentCourseCreditAmount(models.TransientModel):
    _name = "opd.student.ledger.course.credit"
    _description = "Student Course Credit Details"
    _order = "semesterId asc"

    student_ledger_wizard_id = fields.Many2one(comodel_name='opd.student.ledger.wizard',
                                               string="Student Course Credit Details")
    studentId = fields.Char(string='Student ID')
    semesterId = fields.Char(string='Semester ID')
    courseRegType = fields.Char(string='Course Registration Type')
    courseId = fields.Char(string='Course Id')
    courseTitle = fields.Char(string='Course Title')
    courseType = fields.Char(string='Course Type')
    credit = fields.Float(string='Credit')
    amount = fields.Float(string='Amount')
    totalAmount = fields.Float(string='Total Amount')


class OpdStudentClearanceWizardLine(models.TransientModel):
    _name = "opd.student.clearance.line"
    _description = "Student Clearance Details"
    _order = "semesterId asc"

    student_ledger_wizard_id = fields.Many2one(comodel_name='opd.student.ledger.wizard',
                                               string="Student Ledger Details")
    studentId = fields.Char(string='Student ID')
    semesterId = fields.Char(string='Semester ID')
    semesterName = fields.Char(string='Semester Name')
    regClearance = fields.Boolean(string='Reg. Clearance', default=False, readonly=True)
    midClearance = fields.Boolean(string='Mid Clearance', default=False, readonly=True)
    finalClearance = fields.Boolean(string='Final Clearance', default=False, readonly=True)
    regClearanceIcon = fields.Html(string="Reg. Clearance")
    midClearanceIcon = fields.Html(string="Mid Clearance")
    finalClearanceIcon = fields.Html(string="Final Clearance")
    regClearanceNote = fields.Html(string="Reg. Clearance")
    midClearanceNote = fields.Html(string="Mid Clearance")
    finalClearanceNote = fields.Html(string="Final Clearance")

    student_education_shift = fields.Char(string="Shift")
    program_name = fields.Char(string="Program")
    batch_no = fields.Char(string="Batch")
    department_name = fields.Char(string="Department")
    faculty_name = fields.Char(string="Faculty")

    student_id = fields.Many2one(comodel_name='dsl.student', string='Student', tracking=True)
    semester = fields.Many2one(comodel_name='dsl.semester', string="Semester", store=True,
                               domain=[('is_active', '=', True)])
    semester_type_id = fields.Many2one(comodel_name='dsl.semester.type', string='Semester Type',
                                       related="semester.semester_type_id", store=True,
                                       domain=[('is_active', '=', True)])
    semester_year = fields.Date(string='Year', store=True)

    def action_opd_student_give_clearance_wizard(self):
        return {
            'name': _('Clearance Give'),
            'type': 'ir.actions.act_window',
            'view_type': 'form',
            'view_mode': 'form',
            'view_id': self.env.ref('daffodil_student_accounts.opd_student_give_clearance_wizard_form_view').id,
            # 'res_model': 'object',
            'res_model': 'opd.student.clearance.line',
            'target': 'new',
            'context': {
                'default_student_id': self.student_id,
                'default_semester': self.semester,
                'default_semester_type_id': self.semester_type_id,
                'default_semester_year': self.semester_year,

                'default_studentId': str(self.studentId),
                'default_semesterId': str(self.semesterId),
                'default_semesterName': str(self.semesterName),
                'default_regClearance': bool(self.regClearance),
                'default_midClearance': bool(self.midClearance),
                'default_finalClearance': bool(self.finalClearance),
                'default_regClearanceNote': str(self.regClearanceNote),
                'default_midClearanceNote': str(self.midClearanceNote),
                'default_finalClearanceNote': str(self.finalClearanceNote),

                'default_student_education_shift': str(self.student_education_shift),
                'default_program_name': str(self.program_name),
                'default_batch_no': str(self.batch_no),
                'default_department_name': str(self.department_name),
                'default_faculty_name': str(self.faculty_name),
            },
        }

    def give_registration_clearance(self):
        notification = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': ('Failed'),
                'message': 'Failed to Show.',
                'type': 'danger',  # types: success,warning,danger,info
                'sticky': False,  # True/False will display for few seconds if false
            },
        }

        user = http.request.env.user
        responsible = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)

        print(self.studentId)
        print(self.semesterId)
        print("clearance: 'R'")
        self.regClearance = True
        self.regClearanceIcon = '<i class="fa fa-check text-success"/>'
        registration_clearance = self.save_registration_clearance(self.studentId, self.semesterId, 'R', responsible.employee_id)
        if registration_clearance:
            clearance = self.env['opd.student.clearance'].sudo().create({
                'student_id': self.student_id.id,
                'user_id': user.id,
                'employee_id': responsible.id,
                'partner_id': user.partner_id.id,
                'semester_id': self.semester.id,
                'semester_year': self.semester_year,
                'semester_year_string': "2" + str(self.semesterId)[:2].zfill(3),
                'semester_type_id': self.semester_type_id.id,
                'semester_code': str(self.semesterId),
                'clearance_type': 'R',
            })
            notification_params = {
                            'title': 'Success',
                            'message': 'Payment Success.',
                            'type': 'success',  # types: success,warning,danger,info
                            'sticky': False,  # True/False will display for few seconds if false
                        }
            notification['params'] = notification_params


        return notification

    def give_mid_clearance(self):
        notification = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': ('Failed'),
                'message': 'Failed to Show.',
                'type': 'danger',  # types: success,warning,danger,info
                'sticky': False,  # True/False will display for few seconds if false
            },
        }
        user = http.request.env.user
        responsible = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)
        print(self.studentId)
        print(self.semesterId)
        print("clearance: 'M'")
        self.midClearance = True
        self.midClearanceIcon = '<i class="fa fa-check text-success"/>'
        # print(responsible.employee_id)
        registration_clearance = self.save_registration_clearance(self.studentId, self.semesterId, 'M', responsible.employee_id)
        if registration_clearance:
            clearance = self.env['opd.student.clearance'].sudo().create({
                'student_id': self.student_id.id,
                'user_id': user.id,
                'employee_id': responsible.id,
                'partner_id': user.partner_id.id,
                'semester_id': self.semester.id,
                'semester_year': self.semester_year,
                'semester_year_string': "2" + str(self.semesterId)[:2].zfill(3),
                'semester_type_id': self.semester_type_id.id,
                'semester_code': str(self.semesterId),
                'clearance_type': 'M',
            })
            notification_params = {
                            'title': 'Success',
                            'message': 'Payment Success.',
                            'type': 'success',  # types: success,warning,danger,info
                            'sticky': False,  # True/False will display for few seconds if false
                        }
            notification['params'] = notification_params
        return notification


    def give_final_clearance(self):
        notification = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': ('Failed'),
                'message': 'Failed to Show.',
                'type': 'danger',  # types: success,warning,danger,info
                'sticky': False,  # True/False will display for few seconds if false
            },
        }

        user = http.request.env.user
        responsible = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)
        print(self.studentId)
        print(self.semesterId)
        print("clearance: 'F'")
        self.finalClearance = True
        self.finalClearanceIcon = '<i class="fa fa-check text-success"/>'
        # print(responsible.employee_id)
        registration_clearance = self.save_registration_clearance(self.studentId, self.semesterId, 'F', responsible.employee_id)
        if registration_clearance:
            clearance = self.env['opd.student.clearance'].sudo().create({
                'student_id': self.student_id.id,
                'user_id': user.id,
                'employee_id': responsible.id,
                'partner_id': user.partner_id.id,
                'semester_id': self.semester.id,
                'semester_year': self.semester_year,
                'semester_year_string': "2" + str(self.semesterId)[:2].zfill(3),
                'semester_type_id': self.semester_type_id.id,
                'semester_code': str(self.semesterId),
                'clearance_type': 'F',
            })
            notification_params = {
                            'title': 'Success',
                            'message': 'Payment Success.',
                            'type': 'success',  # types: success,warning,danger,info
                            'sticky': False,  # True/False will display for few seconds if false
                        }
            notification['params'] = notification_params
        return notification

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

    def get_student_semester_course(self, semester_id, student_id):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-course-credit/semester/" + semester_id + "/student/" + str(
                student_id)
            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }
            response = requests.get(url=url, headers=headers)
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.text
                print(data)
                return json.loads(data)
        except:
            pass

    def save_registration_clearance(self, studentId, semesterId, clearance, responsible):
        data = {
            "studentId": str(studentId),
            "semesterId": str(semesterId),
            "clearance": str(clearance),
            "responsible": str(responsible)
        }

        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-clearance"

            headers = {
                "Content-Type": "application/json",
                "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
            }

            response = requests.post(url=url, headers=headers, data=json.dumps(data))
            if response.status_code == 200 or response.status_code == 201 or response.status_code == 302:
                data = response.json()
                return data
        except:
            pass

    def print_registration_clearance(self):
        dt = datetime.now()
        tz_name = self._context.get('tz') or self.env.user.tz
        utc_timestamp = pytz.utc.localize(dt, is_dst=False)  # UTC = no DST
        if tz_name:
            try:
                context_tz = pytz.timezone(tz_name)
                present_date = utc_timestamp.astimezone(context_tz).strftime('%A %d %B %Y %I.%M %p')
            except Exception:
                print("Failed to compute context/client-specific timestamp")

        semester_code = str(self.semesterId)[-1:]
        if semester_code == '1':
            semester_name = 'Spring'
        elif semester_code == '2':
            semester_name = 'Summer'
        else:
            semester_name = 'Fall'

        semester_year = "2" + str(self.semesterId)[:2].zfill(3)

        student = self.env['dsl.student'].sudo().search([('student_id_string', '=', self.studentId)], order="id desc", limit=1)
        student_detalil = self.get_student_account(student.student_id)
        return self.env.ref('daffodil_student_accounts.report_opd_student_registration_clearance') \
            .report_action(self, {'semesterId': self.semesterId,
                                  'semester_name': semester_name,
                                  'semester_year': semester_year,
                                  'student_id': student.student_id,
                                  'student_name': student.name,
                                  'student_mobile': student.mobile,
                                  'student_gender': student.gender,
                                  'student_batch_id': student_detalil['batchNo'],
                                  'student_course_id': student_detalil['programName'],
                                  'student_department_id': student_detalil['departmentName'],
                                  'student_academic_faculty_id': student_detalil['facultyName'],
                                  'present_date': present_date}, config=False)

    def print_mid_clearance(self):
        dt = datetime.now()
        tz_name = self._context.get('tz') or self.env.user.tz
        utc_timestamp = pytz.utc.localize(dt, is_dst=False)  # UTC = no DST
        if tz_name:
            try:
                context_tz = pytz.timezone(tz_name)
                present_date = utc_timestamp.astimezone(context_tz).strftime('%A %d %B %Y %I.%M %p')
            except Exception:
                print("Failed to compute context/client-specific timestamp")

        semester_code = str(self.semesterId)[-1:]
        if semester_code == '1':
            semester_name = 'Spring'
        elif semester_code == '2':
            semester_name = 'Summer'
        else:
            semester_name = 'Fall'

        semester_year = "2" + str(self.semesterId)[:2].zfill(3)

        student = self.env['dsl.student'].sudo().search([('student_id_string', '=', self.studentId)], order="id desc", limit=1)
        student_detail = self.get_student_account(student.student_id)
        course_detail = self.get_student_semester_course(self.semesterId, student.student_id)
        return self.env.ref('daffodil_student_accounts.report_opd_student_mid_clearance') \
            .report_action(self, {'semesterId': self.semesterId,
                                  'semester_name': semester_name,
                                  'semester_year': semester_year,
                                  'student_id': student.student_id,
                                  'student_name': student.name,
                                  'student_mobile': student.mobile,
                                  'student_gender': student.gender,
                                  'student_batch_id': student_detail['batchNo'],
                                  'student_course_id': student_detail['programName'],
                                  'student_department_id': student_detail['departmentName'],
                                  'student_academic_faculty_id': student_detail['facultyName'],
                                  'course_detail': course_detail,
                                  'present_date': present_date}, config=False)

    def print_final_clearance(self):
        dt = datetime.now()
        tz_name = self._context.get('tz') or self.env.user.tz
        utc_timestamp = pytz.utc.localize(dt, is_dst=False)  # UTC = no DST
        if tz_name:
            try:
                context_tz = pytz.timezone(tz_name)
                present_date = utc_timestamp.astimezone(context_tz).strftime('%A %d %B %Y %I.%M %p')
            except Exception:
                print("Failed to compute context/client-specific timestamp")

        semester_code = str(self.semesterId)[-1:]
        if semester_code == '1':
            semester_name = 'Spring'
        elif semester_code == '2':
            semester_name = 'Summer'
        else:
            semester_name = 'Fall'

        semester_year = "2" + str(self.semesterId)[:2].zfill(3)

        student = self.env['dsl.student'].sudo().search([('student_id_string', '=', self.studentId)], order="id desc", limit=1)
        student_detalil = self.get_student_account(student.student_id)
        course_detail = self.get_student_semester_course(self.semesterId, student.student_id)
        return self.env.ref('daffodil_student_accounts.report_opd_student_final_clearance') \
            .report_action(self, {'semesterId': self.semesterId,
                                  'semester_name': semester_name,
                                  'semester_year': semester_year,
                                  'student_id': student.student_id,
                                  'student_name': student.name,
                                  'student_mobile': student.mobile,
                                  'student_gender': student.gender,
                                  'student_batch_id': student_detalil['batchNo'],
                                  'student_course_id': student_detalil['programName'],
                                  'student_department_id': student_detalil['departmentName'],
                                  'student_academic_faculty_id': student_detalil['facultyName'],
                                  'course_detail': course_detail,
                                  'present_date': present_date}, config=False)
