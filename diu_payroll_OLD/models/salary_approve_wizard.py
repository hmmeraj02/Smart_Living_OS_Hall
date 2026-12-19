# -*- coding: utf-8 -*-

import base64
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from .salary_deduction_wizard import read_excel_rows


class SalaryApproveWizard(models.TransientModel):
    _name = 'diu_payroll.salary_approve_wizard'
    _description = 'Salary Approve Wizard'

    payslip_run_id = fields.Many2one('hr.payslip.run', string='Payslip Batches', required=True)
    file_data = fields.Binary(string='xls/xlsx File', required=True)

    def generate(self):
        if not self.file_data:
            raise ValidationError(_("Please upload an Excel file."))
        file_bytes = base64.b64decode(self.file_data)
        rows = read_excel_rows(file_bytes)

        for row in rows[1:]:
            if not row or row[0] is None or str(row[0]).strip() == '':
                continue
            raw_emp_id = str(row[0]).strip()
            if raw_emp_id.endswith('.0'):
                raw_emp_id = raw_emp_id[:-2]

            employee = self.env['hr.employee'].sudo().search([('employee_id', '=', raw_emp_id)])
            if len(employee) > 1:
                raise ValidationError(_("Duplicate Employee ID: %s") % raw_emp_id)
            if employee:
                payslips = self.env['hr.payslip'].sudo().search([
                    ('payslip_run_id', '=', self.payslip_run_id.id),
                    ('track_state', '=', 'approve'),
                    ('employee_id', '=', employee.id)
                ])
                for payslip in payslips:
                    payslip.salary_disbursement = True

        return {'type': 'ir.actions.act_window_close'}
