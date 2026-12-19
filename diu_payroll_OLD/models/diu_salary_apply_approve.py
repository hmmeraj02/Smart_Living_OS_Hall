# -*- coding: utf-8 -*-

from odoo import api, fields, models, tools, _


class DiuSalaryApplyApprove(models.Model):
    _name = 'diu_payroll.salary_apply_approve'
    _description = 'Salary Apply and Approve'
    _inherit = ['mail.thread']

    name = fields.Char(string='Name', tracking=True)
    payslip_sheet_id = fields.Many2one('hr.payslip.run', string='Payslip Sheet', required=True, tracking=True)
    payslip_id = fields.Many2one('hr.payslip', string='Payslip', tracking=True)
    line_ids = fields.Many2many('hr.payslip.line', string='Payslip Line', compute="_get_payslip_line")

    payment_type = fields.Char(string='Payment Type', compute="_get_payment_type")
    bank_account_id = fields.Many2one(
        'res.partner.bank', 'Bank Account Number',
        tracking=True,
        help='Employee bank salary account', compute="_get_bank_account")

    apply_employee_id = fields.Many2one('hr.employee', string='Salary Applied By', required=True, tracking=True)
    approve_employee_id = fields.Many2one('hr.employee', string='Salary Approved By', required=True, tracking=True)
    start_date = fields.Datetime(string='Start Date', tracking=True)
    end_date = fields.Datetime(string='End Date', tracking=True)
    make_visible_apply = fields.Boolean(string="Apply", compute='is_apply')
    make_visible_approve = fields.Boolean(string="Approve", compute='is_approve')
    show_payslip = fields.Boolean(string="Payslip", compute='is_show_payslip')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('apply', 'Apply'),
        ('approve', 'Approve'),
        ('process', 'Process'),
        ('done', 'Done'),
        ('close', 'Close')
    ], string="Status", index=True, default='draft', tracking=True)

    def salary_apply(self):
        for line in self:
            employee_payslips = self.env['hr.payslip'].search([
                ('payslip_run_id', '=', line.payslip_sheet_id.id),
                ('employee_id', '=', line.apply_employee_id.id)
            ])
            for slip in employee_payslips:
                slip.track_state = 'apply'
            line.write({'state': 'apply'})

    def salary_approve(self):
        for line in self:
            employee_payslips = self.env['hr.payslip'].search([
                ('payslip_run_id', '=', line.payslip_sheet_id.id),
                ('employee_id', '=', line.apply_employee_id.id)
            ])
            for slip in employee_payslips:
                slip.track_state = 'approve'
            line.write({'state': 'approve'})

    def salary_draft(self):
        return self.write({'state': 'draft'})

    def _get_payment_type(self):
        for row in self:
            if row.payslip_id and row.payslip_id.contract_id:
                row.payment_type = row.payslip_id.contract_id.payment_type
            else:
                row.payment_type = False

    def _get_bank_account(self):
        for row in self:
            if row.payslip_id and row.payslip_id.contract_id:
                row.bank_account_id = row.payslip_id.contract_id.bank_account_id
            else:
                row.bank_account_id = False

    def _get_payslip_line(self):
        for row in self:
            if row.payslip_id:
                row.line_ids = row.payslip_id.line_ids
            else:
                row.line_ids = False

    def is_show_payslip(self):
        current_uid = self.env.uid
        for line in self:
            line.show_payslip = bool(line.apply_employee_id and line.apply_employee_id.user_id.id == current_uid)

    def is_apply(self):
        current_uid = self.env.uid
        for line in self:
            line.make_visible_apply = bool(
                line.apply_employee_id and line.apply_employee_id.user_id.id == current_uid and line.state == 'draft'
            )

    def is_approve(self):
        current_uid = self.env.uid
        for line in self:
            line.make_visible_approve = bool(
                line.approve_employee_id and line.approve_employee_id.user_id.id == current_uid and line.state == 'apply'
            )
