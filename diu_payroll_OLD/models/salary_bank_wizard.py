# -*- coding: utf-8 -*-

import base64
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from .salary_deduction_wizard import read_excel_rows


class SalaryBankWizard(models.TransientModel):
    _name = 'diu_payroll.salary_bank_wizard'
    _description = 'Salary Bank Wizard'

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
                contract = self.env['hr.contract'].sudo().search([('state', '=', 'open'), ('employee_id', '=', employee.id)], limit=1)
                if contract:
                    holder_name = str(row[1]).strip() if len(row) > 1 and row[1] is not None else employee.name
                    acc_num = str(row[2]).strip() if len(row) > 2 and row[2] is not None else ''
                    if acc_num.endswith('.0'):
                        acc_num = acc_num[:-2]

                    if acc_num:
                        partner = employee.user_id.partner_id if employee.user_id else employee.work_contact_id or False
                        bank_account = self.env['res.partner.bank'].sudo().search([('acc_number', '=', acc_num)], limit=1)
                        if not bank_account:
                            bank_account = self.env['res.partner.bank'].sudo().create({
                                'acc_holder_name': holder_name,
                                'acc_number': acc_num,
                                'partner_id': partner.id if partner else False,
                                'company_id': employee.company_id.id if employee.company_id else self.env.company.id,
                            })
                        else:
                            bank_account.acc_holder_name = holder_name

                        contract.payment_type = 'bank'
                        contract.bank_account_id = bank_account.id

        return {'type': 'ir.actions.act_window_close'}
