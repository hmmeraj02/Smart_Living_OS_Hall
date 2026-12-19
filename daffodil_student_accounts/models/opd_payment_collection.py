# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class OpdPaymentCollection(models.Model):
    _name = "opd.payment.collection"
    _description = 'Payment Collection'

    name = fields.Char(string="Code", readonly=True)
    # payment_head_id = fields.Many2one(comodel_name='op.academic.payment.head', string="Payment Head", tracking=True)
    # payment_head_string = fields.Char(string="Payment Head Name", compute="onchange_payment_head_name")
    # amount_payable = fields.Float(string="Payable Amount")
    # amount_paid = fields.Float(string="Payable Paid")
    payment_date = fields.Datetime(string='Payment Date')
    student_id = fields.Many2one(comodel_name='dsl.student', string='Student', tracking=True)
    student_id_string = fields.Char(string='Student ID', related="student_id.student_id", store="True")
    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user.id, readonly=True)
    employee_id = fields.Many2one(comodel_name='hr.employee', string="Employee", readonly=True)
    employee_id_id = fields.Char(related="employee_id.employee_id")
    partner_id = fields.Many2one(comodel_name="res.partner", string="Partner", store="True")
    journal_id = fields.Many2one('account.journal', string='Journal', readonly=True)
    journal_concern_id = fields.Many2one('opd.payment.journal.concern', string='Journal Concern')
    payment_collection_detail_ids = fields.One2many(comodel_name='opd.payment.collection.detail', inverse_name="other_head_receivable_id", string='Payment Details')
    bank_id = fields.Many2one('res.bank', string="Bank")
    check_no = fields.Char(string="Check No.")
    bank_name = fields.Char(string="Bank Name")

    semester_id = fields.Many2one(comodel_name="dsl.semester", string="Semester", tracking=True)
    semester_year = fields.Date(string="Year", tracking=True)
    semester_year_string = fields.Char(string="Year", tracking=True)
    semester_type_id = fields.Many2one(comodel_name="dsl.semester.type", string="Semester Type", related="semester_id.semester_type_id", store="True")
    semester_code = fields.Char(string="Semester Code", tracking=True)

    issue_date = fields.Datetime(string='Issue Date')
    tracer_no = fields.Char(string='Tracer No.')
    payment_gateway_id = fields.Many2one(comodel_name='opd.payment.gateway', string='Payment Gateway')
    received_pay = fields.Char(string="Received-Pay")
    total_payable = fields.Float(string="Total Amount")

    total_paid_amount = fields.Monetary(string="Total Amount",readonly=True)
    total_paid = fields.Monetary(string="Amount", tracking=True,readonly=True)
    late_fee_amount = fields.Monetary(string="Late Fee", tracking=True,readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', required=True, readonly=True, default=lambda self: self.env.company.currency_id)

    student_collection_account_move_id = fields.Many2one(comodel_name="account.move", string="Invoice",tracking=True)

    company_id = fields.Many2one(comodel_name="res.company", string="Company",default=lambda self: self.env.user.company_id.id)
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

    _sql_constraints = [
        ('code_unique', 'unique(name)', 'Name already exists!')
    ]

    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('opd.payment.collection')
        res = super(OpdPaymentCollection, self).create(vals)

        return res


    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'
