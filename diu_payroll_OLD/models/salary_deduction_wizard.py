# -*- coding: utf-8 -*-

import base64
import io
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


def read_excel_rows(file_bytes):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(filename=io.BytesIO(file_bytes), data_only=True)
        sheet = wb.active
        rows = []
        for row in sheet.iter_rows(values_only=True):
            if any(cell is not None for cell in row):
                rows.append(list(row))
        if rows:
            return rows
    except Exception:
        pass

    try:
        import xlrd
        wb = xlrd.open_workbook(file_contents=file_bytes)
        sheet = wb.sheet_by_index(0)
        rows = []
        for r in range(sheet.nrows):
            rows.append([sheet.cell(r, c).value for c in range(sheet.ncols)])
        return rows
    except Exception as e:
        raise ValidationError(_("Could not read the uploaded Excel file: %s") % str(e))


class SalaryDeductionWizard(models.TransientModel):
    _name = 'diu_payroll.salary_wizard'
    _description = 'Salary Deduction Wizard'

    payslip_run_id = fields.Many2one('hr.payslip.run', string='Payslip Batches', required=True)
    code = fields.Char(string='Code name', required=True)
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
                    ('employee_id', '=', employee.id)
                ])
                try:
                    amount_val = float(row[1]) if len(row) > 1 and row[1] not in (None, '') else 0.0
                except (ValueError, TypeError):
                    amount_val = 0.0

                for payslip in payslips:
                    gross = 0.0
                    deduction = 0.0
                    for line in payslip.line_ids:
                        if line.code == self.code:
                            line.amount = amount_val
                            line.total = amount_val
                        if line.category_id.name in ('Basic', 'Allowance'):
                            gross += line.total
                        if line.category_id.name == 'Deduction':
                            deduction += line.total
                        if line.code == 'GROSS':
                            line.amount = gross
                            line.total = gross
                        if line.code == 'NET':
                            line.amount = gross - deduction
                            line.total = gross - deduction

        return {'type': 'ir.actions.act_window_close'}
