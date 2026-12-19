# -*- coding: utf-8 -*-

from odoo import api, fields, models, tools, _
from datetime import date, datetime


class HrEmployeeExtend(models.Model):
    _inherit = 'hr.employee'
    _description = 'Employee'

    contract_running = fields.Boolean(string='Contract Running', store=True, compute='_compute_contract_running')
    etin = fields.Char(string='e-TIN', tracking=True)

    @api.depends('contract_id', 'contract_id.state')
    def _compute_contract_running(self):
        for employee in self:
            employee.contract_running = bool(employee.contract_id and employee.contract_id.state == 'open')


class DiuEmployeeContract(models.Model):
    _inherit = 'hr.contract'

    salary_increment1 = fields.Integer(string="Salary Increment 1", help="Salary Increment 1", tracking=True)
    salary_increment2 = fields.Integer(string="Salary Increment 2", help="Salary Increment 2", tracking=True)
    pf = fields.Boolean(string="Provident Fund", help="Provident Fund", tracking=True)
    cpl = fields.Monetary(string="Loan CPL", help="Loan CPL", tracking=True)
    sd = fields.Integer(string="Salary Deduction %", help="Salary Deduction", tracking=True)
    adv = fields.Monetary(string="Salary Advance", help="Salary Advance", tracking=True)
    tax = fields.Monetary(string="Tax", help="Tax", tracking=True)
    gl = fields.Monetary(string="Group Insurance", help="Group Insurance", tracking=True)
    clpb = fields.Monetary(string="C.L.P.B", help="C.L.P.B", tracking=True)
    tranf = fields.Monetary(string="Transport", help="Transport", tracking=True)
    studio_apartment_rent = fields.Monetary(string="Studio Apartment Rent", help="Studio Apartment Rent", tracking=True)
    salary_bonus = fields.Integer(string="Salary Bonus %", help="Salary Bonus %", tracking=True)

    payment_type = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank'),
        ('cheque', 'Cheque'),
    ], string='Payment Type', default='cash', tracking=True)
    bank_account_id = fields.Many2one(
        'res.partner.bank', 'Bank Account Number',
        tracking=True,
        help='Employee bank salary account')
