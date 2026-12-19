# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class OpdOtherPaymentHeadAssign(models.Model):
    _name = "opd.other.payment.head.payable.receivable"
    _description = 'Other Payment Head Payable Receivable'

    name = fields.Char(string="Code", readonly=True)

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

    semester_id = fields.Many2one(comodel_name='dsl.semester', string="Semester", store=True, domain=[('is_active','=',True)])
    semester_type_id = fields.Many2one(comodel_name='dsl.semester.type', string='Semester Type', related="semester_id.semester_type_id", store=True, domain=[('is_active','=',True)])
    semester_year = fields.Date(string='Year', store=True)
    semester_year_string = fields.Char(string='Year', store=True)
    semester_code = fields.Char(string="Semester Code", tracking=True)

    currency_id = fields.Many2one('res.currency', string='Currency', required=True, readonly=True, default=lambda self: self.env.company.currency_id)
    tracer_no = fields.Char(string='Tracer No.')
    journal_id = fields.Many2one('account.journal', string='Journal')
    journal_name = fields.Char(related="journal_id.name")
    payment_date = fields.Datetime(string='Payment Date', default=lambda self: datetime.today())
    bank_id = fields.Many2one('res.bank', string="Bank")
    bank_name = fields.Char(string="Bank Name")
    check_no = fields.Char(string="Check No/DD/PO.")
    issue_date = fields.Datetime(string='Issue Date')
    payment_gateway_id = fields.Many2one(comodel_name='opd.payment.gateway', string='Payment Gateway')

    company_id = fields.Many2one(comodel_name="res.company", string="Company",default=lambda self: self.env.user.company_id.id)
    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user, readonly=True)
    employee_id = fields.Many2one(comodel_name='hr.employee', string="Responsible Employee", readonly=True)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Text(string="Description")
    state = fields.Selection(
        [
            ('submit', 'Draft'),
            ('validate', 'Validated'),
        ],
        string="State",
        default="submit"
    )

    type = fields.Selection(
        [
            ('', ''),
            ('payable', 'Payable'),
            ('receivable', 'Receivable'),
        ],
        string="Type",
        default=''
    )

    other_head_payable_receivable_line_ids = fields.One2many('opd.other.payment.head.payable.receivable.line', 'other_head_payable_receivable_id', string='Payment Details')

    _sql_constraints = [
        ('code_unique', 'unique(name)', 'Name already exists!')
    ]

    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('opd.other.payment.head.payable.receivable')
        res = super(OpdOtherPaymentHeadAssign, self).create(vals)

        return res


    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'



class OpdOtherPaymentHeadAssignLine(models.Model):
    _name = "opd.other.payment.head.payable.receivable.line"
    _description = 'Other Payment Head Payable Receivable Line'

    name = fields.Char(string='code')
    other_head = fields.Boolean(related="other_head_id.is_other", string="Other Fee", readonly=True)
    other_head_payable_receivable_id = fields.Many2one(comodel_name='opd.other.payment.head.payable.receivable', string='Payable Head')
    other_head_id = fields.Many2one(comodel_name="op.academic.payment.head", string="Other Fee")
    total_payable_amount = fields.Float(string="Amount")
    late_fee_amount = fields.Float(string="Late Fee Amount")
    description = fields.Text(string="Description")

    _sql_constraints = [
        ('code_unique', 'unique(name)', 'Name already exists!')
    ]

    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('opd.other.payment.head.payable.receivable.line')
        res = super(OpdOtherPaymentHeadAssignLine, self).create(vals)
        return res
