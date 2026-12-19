# -*- coding: utf-8 -*-

import base64
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from .salary_deduction_wizard import read_excel_rows


class EtinWizard(models.TransientModel):
    _name = 'diu_payroll.etin_wizard'
    _description = 'E-TIN Import Wizard'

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
            if employee and len(row) > 1 and row[1] is not None:
                val = str(row[1]).strip()
                if val.endswith('.0'):
                    val = val[:-2]
                employee.etin = val

        return {'type': 'ir.actions.act_window_close'}
