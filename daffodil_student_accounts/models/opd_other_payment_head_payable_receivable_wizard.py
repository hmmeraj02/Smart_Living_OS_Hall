# -*- coding: utf-8 -*-

from datetime import datetime
from dateutil import parser
from odoo import api, fields, models, tools, _
import requests
import json


class OpdOtherPaymentHeadWizard(models.TransientModel):
    _name = "opd.other.payment.head.payable.receivable.wizard"
    _description = 'Payment Head Payable Receivable Wizard'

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

    semester_id = fields.Many2one(comodel_name='dsl.semester', string="Semester", store=True,
                                  domain=[('is_active', '=', True)])
    semester_type_id = fields.Many2one(comodel_name='dsl.semester.type', string='Semester Type',
                                       related="semester_id.semester_type_id", store=True,
                                       domain=[('is_active', '=', True)])
    semester_year = fields.Date(string='Year', store=True)
    semester_year_string = fields.Char(string='Year', store=True)
    semester_code = fields.Char(string="Semester Code", tracking=True)
    currency_id = fields.Many2one('res.currency', string='Currency', required=True, readonly=True,
                                  default=lambda self: self.env.company.currency_id)

    received_pay = fields.Char(string="Received Amount")
    total_payable = fields.Float(string="Total Amount")
    total_due = fields.Float(string="Total Due")
    total_paid = fields.Monetary(string="Amount", tracking=True)

    tracer_no = fields.Char(string='Tracer No.')
    journal_id = fields.Many2one('account.journal', string='Journal', domain=lambda self: self._domain_journal_id(), default=lambda self: self._default_journal_id())
    journal_concern_id = fields.Many2one('opd.payment.journal.concern', string='Journal Concern', domain=lambda self: self._domain_concern_journal_id(), default=lambda self: self._default_concern_journal_id())
    journal_name = fields.Char(related="journal_id.name")
    payment_date = fields.Datetime(string='Payment Date', default=lambda self: datetime.today())
    bank_id = fields.Many2one('res.bank', string="Bank")
    bank_name = fields.Char(string="Bank Name")
    check_no = fields.Char(string="Check No/DD/PO.")
    issue_date = fields.Datetime(string='Issue Date')
    payment_gateway_id = fields.Many2one(comodel_name='opd.payment.gateway', string='Payment Gateway')

    payment_head_line_ids = fields.One2many("opd.other.payment.head.payable.receivable.wizard.line",
                                            "other_head_assign_id", string="Other Payment Heads",
                                            tracking=True)

    company_id = fields.Many2one(comodel_name="res.company", string="Company",
                                 default=lambda self: self.env.user.company_id.id)
    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user,
                              readonly=True)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Char(string='Notes')

    type = fields.Selection(
        [
            ('', ''),
            ('payable', 'Payable'),
            ('receivable', 'Receivable'),
        ],
        string="Type",
        default=''
    )

    @api.onchange('bank_id')
    def onchange_bank_id(self):
        for line in self:
            line.bank_name = line.bank_id.name

    @api.onchange("semester_id")
    def onchange_semester_id(self):
        for line in self:
            if line.semester_code:
                line.semester_code = line.semester_code[:2] + str(self.semester_id.number)

    @api.onchange("semester_year")
    def onchange_semester_year(self):
        for line in self:
            if line.semester_code:
                year = line.semester_year.strftime("%Y")
                line.semester_year_string = str(year)
                line.semester_code = str(year[-2:]) + line.semester_code[-1:]

    @api.onchange("journal_id")
    def onchange_journal_id(self):
        journal_concern_ids = []
        user = self.env['opd.payment.collection.access'].sudo().search([('user_id', '=', self.env.user.id)], order="id desc", limit=1)
        if user:
            for lines in user.payment_collection_access_line_ids:
                if lines.journal_id.id == self.journal_id.id:
                    for line in lines.journal_concern_ids:
                        journal_concern_ids.append(line.id)
            sorted_journal_concern_ids = sorted(journal_concern_ids)
            self.journal_concern_id = sorted_journal_concern_ids[0]
            return {'domain': {'journal_concern_id': [('id', 'in', sorted_journal_concern_ids)]}}

    @api.model
    def _domain_journal_id(self):
        journal_ids = []
        user = self.env['opd.payment.collection.access'].sudo().search([('user_id', '=', self.env.user.id)], order="id desc", limit=1)
        if user:
            for line_id in user.payment_collection_access_line_ids:
                journal_ids.append(line_id.journal_id.id)
            sorted_journal_ids = sorted(journal_ids)
            return [('id', 'in', sorted_journal_ids)]
        return journal_ids

    @api.model
    def _default_journal_id(self):
        journal_ids = []
        user = self.env['opd.payment.collection.access'].sudo().search([('user_id', '=', self.env.user.id)], order="id desc", limit=1)
        if user:
            for line_id in user.payment_collection_access_line_ids:
                if line_id.default_active:
                    journal_ids.append(line_id.journal_id.id)
            sorted_journal_ids = sorted(journal_ids)
            return sorted_journal_ids[0]
        return journal_ids

    @api.model
    def _domain_concern_journal_id(self):
        journal_concern_ids = []
        user = self.env['opd.payment.collection.access'].sudo().search([('user_id', '=', self.env.user.id)], order="id desc", limit=1)
        if user:
            for lines in user.payment_collection_access_line_ids:
                if lines.default_active:
                    for line in lines.journal_concern_ids:
                        journal_concern_ids.append(line.id)
            sorted_journal_concern_ids = sorted(journal_concern_ids)
            return [('id', 'in', sorted_journal_concern_ids)]
        return journal_concern_ids

    @api.model
    def _default_concern_journal_id(self):
        journal_concern_ids = []
        user = self.env['opd.payment.collection.access'].sudo().search([('user_id', '=', self.env.user.id)], order="id desc", limit=1)
        if user:
            for lines in user.payment_collection_access_line_ids:
                if lines.default_active:
                    for line in lines.journal_concern_ids:
                        journal_concern_ids.append(line.id)
            sorted_journal_concern_ids = sorted(journal_concern_ids)
            return sorted_journal_concern_ids[0]
        return journal_concern_ids

    def search_student_by_id(self):
        self.total_paid = False
        self.check_no = False

        for line_item in self.payment_head_line_ids:
            line_item.unlink()

        student = self.env['dsl.student'].sudo().search([('student_id', '=', self.student)], order="id desc", limit=1)
        if student:
            for line in student:
                self.student_id = line.id

                semester_id = 0
                semester_code = ""
                today = datetime.today()

                if line.student_type_id.id:
                    semesters = self.env['dsl.semester'].search([('semester_type_id', '=', line.student_type_id.id)])
                else:
                    semesters = self.env['dsl.semester'].search([('semester_type_id', '=', 2)])

                if semesters:
                    for semester in semesters:
                        if int(semester.start_month) <= today.month and int(semester.end_month) >= today.month:
                            semester_id = semester.id
                            semester_code = semester.number

                    ## Semester
                    self.semester_id = semester_id
                    self.semester_year = datetime.strptime(str(today.year) + "-01-01", '%Y-%m-%d').date()
                    self.semester_year_string = str(today.year)
                    self.semester_code = (str(today.year))[-2:] + str(semester_code)


        else:
            data = self.get_student_account(self.student)
            if data:
                studentPhoto = False
                if data['studentPhoto'] != "ZmlsZSBub3QgZm91bmQ=":
                    studentPhoto = data['studentPhoto']
                new_student = self.env['dsl.student'].sudo().create({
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
                self.student_id = new_student.id

    def submit_accounts_payment(self):
        notification = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Failed',
                'message': 'Payment Failed.',
                'type': 'danger',  # types: success,warning,danger,info
                'sticky': False,  # True/False will display for few seconds if false
            },
        }
        user = self.env.user
        responsible = self.env['hr.employee'].search([('user_id', '=', user.id)], limit=1)

        for line in self:
            tracer_no = self.generate_tracer_no(line.user_id)
            head_line = []
            if line.type == 'payable':
                for line_id in line.payment_head_line_ids:
                    head_line.append({
                        "puspose": str(line_id.other_head_id.erp_code),
                        "amount_payable": float(line_id.total_payable_amount) if line_id.total_payable_amount else 0.0,
                        "amount_paid": 0.0,
                        "description": line_id.description if line_id.description else ""
                    })
                data = {
                    "student_id": str(line.student),
                    "received_by": responsible.employee_id,
                    "semester_id": str(line.semester_code),
                    "tracer_no": str(tracer_no),
                    "rece_pay": "RECEIVABLE",
                    "total_payable": 0.0,
                    "total_paid": 0.0,
                    "locked": "N",
                    "child": head_line
                }
                response = self.save_head_wise_amount(data)
                if response:
                    if response['payment_id'] is not None:
                        payment_all = self.env['opd.other.payment.head.payable.receivable'].create({
                            'employee_id': responsible.id if responsible.id else False,
                            'student_id': line.student_id.id if line.student_id else False,
                            'student': line.student if line.student else False,
                            'user_id': line.user_id.id if line.user_id else False,
                            'semester_id': line.semester_id.id if line.semester_id else False,
                            'semester_year': line.semester_year if line.semester_year else False,
                            'semester_year_string': line.semester_year_string if line.semester_year_string else False,
                            'semester_type_id': line.semester_type_id.id if line.semester_type_id else False,
                            'semester_code': str(line.semester_code) if line.semester_code else False,
                            'tracer_no': line.tracer_no if line else False,
                            'journal_id': line.journal_id.id if line else False,
                            'payment_date': line.payment_date if line else False,
                            'bank_id': line.bank_id if line else False,
                            'bank_name': line.bank_name if line.bank_id else "",
                            'check_no': line.check_no if line.check_no else "",
                            'issue_date': line.issue_date if line else False,
                            'payment_gateway_id': line.payment_gateway_id.id if line else False,
                            'note': str(line.note) if line.note else "",
                        })
                        if payment_all:
                            for payment_head_line in line.payment_head_line_ids:
                                self.env['opd.other.payment.head.payable.receivable.line'].create({
                                    'other_head_payable_receivable_id': payment_all.id,
                                    'other_head_id': int(payment_head_line.other_head_id.id) if payment_head_line else False,
                                    'total_payable_amount': float(payment_head_line.total_payable_amount) if payment_head_line else 0.0,
                                    'description': str(payment_head_line.description) if payment_head_line.description else "",
                                })
                        notification_params = {
                            'title': 'Success',
                            'message': 'Payment Success.',
                            'type': 'success',  # types: success,warning,danger,info
                            'sticky': False,  # True/False will display for few seconds if false
                        }
                        notification['params'] = notification_params
                        return notification
                    else:
                        return notification

            if line.type == 'receivable':
                for line_id in line.payment_head_line_ids:
                    head_line.append({
                        "puspose": str(line_id.head_id.erp_code),
                        "amount_payable": 0.0,
                        "amount_paid": float(line_id.total_payable_amount) if line_id.total_payable_amount else 0.0,
                        "description": line_id.description if line_id.description else ""
                    })
                bank = ""
                if line.journal_id.erp_code == 'BANK':
                    bank = 1
                data = {
                    "student_id": str(line.student),
                    "received_by": responsible.employee_id,
                    "payment_mode": line.journal_id.erp_code,
                    "bank": bank,
                    "check_no": line.check_no if line.check_no else "",
                    "semester_id": str(line.semester_code),
                    "tracer_no": str(tracer_no),
                    "collected_by": str(line.journal_concern_id.name),
                    "rece_pay": "PAYMENT",
                    "total_payable": 0.0,
                    "total_paid": 0.0,
                    "locked": "N",
                    "notes": "",
                    "child": head_line
                }
                response = self.save_head_wise_amount(data)
                if response:
                    if response['payment_id'] is not None:
                        payment_all = self.env['opd.payment.collection'].create({
                            'employee_id': responsible.id if responsible.id else False,
                            'student_id': line.student_id.id if line.student_id else False,
                            'student_id_string': line.student if line.student else False,
                            'user_id': line.user_id.id if line.user_id else False,
                            'semester_id': line.semester_id.id if line.semester_id else False,
                            'semester_year': line.semester_year if line.semester_year else False,
                            'semester_year_string': line.semester_year_string if line.semester_year_string else False,
                            'semester_type_id': line.semester_type_id.id if line.semester_type_id else False,
                            'semester_code': str(line.semester_code) if line.semester_code else False,
                            'payment_date': line.payment_date if line.payment_date else False,
                            'journal_id': line.journal_id.id if line.journal_id else False,
                            'journal_concern_id': line.journal_concern_id.id if line.journal_concern_id else False,
                            'bank_id': line.bank_id.id if line.bank_id else False,
                            'bank_name': line.bank_name if line.bank_id else "",
                            'check_no': line.check_no if line.check_no else "",
                            'issue_date': line.issue_date if line.issue_date else False,
                            'tracer_no': tracer_no if tracer_no else False,
                            'note': line.note if line.note else False,
                            'payment_gateway_id': line.payment_gateway_id.id if line.payment_gateway_id else False,
                        })

                        if payment_all:
                            total_amount = 0.00
                            for payment_head_line in line.payment_head_line_ids:
                                self.env['opd.payment.collection.detail'].create({
                                    'other_head_receivable_id': payment_all.id,
                                    'other_head_id': int(payment_head_line.head_id.id) if payment_head_line.head_id.id else False,
                                    'total_payable_amount': float(payment_head_line.total_payable_amount) if payment_head_line else 0.0,
                                    'description': str(payment_head_line.description) if payment_head_line else "",
                                })
                                total_amount = float(payment_head_line.total_payable_amount) + total_amount
                                payment_head_line.unlink()
                            payment_all.write({
                                "total_paid": float(total_amount)
                            })
                            self.create_invoice_student_payment(line)
                        notification_params = {
                            'title': 'Success',
                            'message': 'Payment Success.',
                            'type': 'success',  # types: success,warning,danger,info
                            'sticky': False,  # True/False will display for few seconds if false
                        }
                        notification['params'] = notification_params
                        return notification
                    else:
                        return notification

    ## Create Invoice of student payment
    def create_invoice_student_payment(self, record):
        if record:
            invoice_line_ids = []
            invoice_line_ids.append([0, 0, {
                'name': "Student Accounts",
                'account_id': False,
                'price_unit': record.total_paid,
                'quantity': 1.0,
                'discount': 0.0,
            }])

            invoice = self.env['account.move'].sudo().create({
                'name': "INV/Accounts/" + str(record.id) + "/" + str(
                    datetime.now().strftime("%Y-%m-%d/%H%M")) + "/STU" + str(record.student),
                'partner_id': record.student_id.partner_id.id,
                'ref': str(record.id),
                'student_id': record.student_id.id,
                'move_type': 'out_invoice',
                'invoice_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'invoice_line_ids': invoice_line_ids,
            })
            if invoice:
                invoice.sudo().action_post()
                new_payment = self.env['account.payment'].with_context(active_ids=invoice.ids,
                                                                       active_model='account.move',
                                                                       active_id=invoice.id)
                account_payment = new_payment.create({
                    'payment_type': 'inbound',
                    'has_invoices': True,
                    'payment_method_id': 1,
                    'partner_type': 'customer',
                    'partner_id': record.student_id.partner_id.id,
                    'amount': float(record.total_paid),
                    'payment_date': record.payment_date,
                    'journal_id': record.journal_id.id,
                    'communication': invoice.name,
                })

                account_payment.action_post()

                if account_payment:
                    self.student_invoices = [
                        (0, 0, {
                            'account_move_id': invoice.id,
                            'invoice_amount_total_string': invoice.amount_total,
                            'invoice_amount_residual_string': invoice.amount_residual,
                            'invoice_amount_paid_string': invoice.amount_total - invoice.amount_residual,
                            'payment_state': invoice.state,
                        })
                    ]

    def generate_tracer_no(self, user):
        name = ""
        tracer_no = ""

        split_name = user.name.split(" ")
        for x in range(len(split_name)):
            name = name + split_name[x][0]

        present_date = datetime.now().strftime("%Y-%m-%d")
        previous_day_payment = self.env['opd.payment.collection'].search([('payment_date', '=like', present_date + "%")], order="id desc", limit=1)

        if not previous_day_payment.tracer_no or not previous_day_payment:
            # tracer_no = str(name) + "-" + str(1).zfill(4)
            tracer_no = 1

        if previous_day_payment:
            # split_tracer_no = int(previous_day_payment.tracer_no.split("-")[1])
            # tracer_no = str(name) + "-" + str(split_tracer_no + 1).zfill(4)
            tracer_no = str(int(previous_day_payment.tracer_no) + 1)

        return tracer_no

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

    def save_head_wise_amount(self, data):
        try:
            url = "http://apps.diu.edu.bd:8043/rest/smis/v2/student-payment-ledger/parent"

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

    def clear_all_info(self):
        self.clear_fields()
        for line_item in self.payment_head_line_ids:
            line_item.unlink()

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

        self.env['ir.rule'].clear_caches()

    class OpdOtherPaymentHeadWizardLine(models.TransientModel):
        _name = "opd.other.payment.head.payable.receivable.wizard.line"
        _description = "Payment Head Payable Receivable Wizard"

        other_head_assign_id = fields.Many2one(comodel_name='opd.other.payment.head.payable.receivable.wizard',string="Payment Head")

        total_payable_amount = fields.Monetary(string="Amount")
        other_head_id = fields.Many2one(comodel_name="op.academic.payment.head", string="Payment Head", domain="[('is_other', '=', True),('erp_code','!=','')]")
        head_id = fields.Many2one(comodel_name="op.academic.payment.head", string="Payment Head", domain="[('erp_code','!=','')]")
        description = fields.Text(string="Description")
        currency_id = fields.Many2one('res.currency', string='Currency', required=True, readonly=True,
                                      default=lambda self: self.env.company.currency_id)

        @api.onchange('bank_id')
        def onchange_bank_id(self):
            for line in self:
                line.bank_name = line.bank_id.name

        @api.onchange("semester_id")
        def onchange_semester_id(self):
            for line in self:
                if line.semester_code:
                    line.semester_code = line.semester_code[:2] + str(self.semester_id.number)

        @api.onchange("semester_year")
        def onchange_semester_year(self):
            for line in self:
                if line.semester_code:
                    year = line.semester_year.strftime("%Y")
                    line.semester_year_string = str(year)
                    line.semester_code = str(year[-2:]) + line.semester_code[-1:]
