# -*- coding: utf-8 -*-

import base64
import io
import math
import xlsxwriter
from odoo import models, api, _


class HrPayslipRunExport(models.Model):
    _inherit = 'hr.payslip.run'

    def action_export_salary_sheet_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Salary Sheet')

        format_header = workbook.add_format({'font_size': 10, 'bold': True, 'align': 'center', 'valign': 'vcenter'})
        format_data = workbook.add_format({'font_size': 8, 'valign': 'vcenter'})
        format_num = workbook.add_format({'font_size': 8, 'valign': 'vcenter', 'num_format': '#,##0'})

        sheet.set_column(0, 0, 4)
        sheet.set_column(1, 1, 10)
        sheet.set_column(2, 2, 20)
        sheet.set_column(3, 3, 18)
        for x in range(4, 23):
            sheet.set_column(x, x, 8)

        headers = [
            'SN', 'ID', 'Name', 'DESIGNATION', 'B.P', 'H.R', 'M.A', 'C.A', 'R.A', 'O.A',
            'Total', 'P.F', 'C.P.L', 'S.D', 'Adv.', 'Tax', 'G.I.', 'CLPB', 'TranF', 'BF', 'SAR',
            'Total Ded', 'Netpay'
        ]
        for col_num, header in enumerate(headers):
            sheet.write(0, col_num, header, format_header)

        row = 1
        for idx, slip in enumerate(self.slip_ids, start=1):
            sheet.write(row, 0, idx, format_data)
            sheet.write(row, 1, slip.employee_id.employee_id or '', format_data)
            sheet.write(row, 2, slip.employee_id.name or '', format_data)
            sheet.write(row, 3, slip.employee_id.job_title or (slip.employee_id.job_id.name if slip.employee_id.job_id else ''), format_data)

            j = 3
            jd = 10
            allow_total = 0.0
            ded = 0.0
            gross_val = 0.0
            net_val = 0.0

            for line in slip.line_ids:
                code_cat = line.salary_rule_id.category_id.code if line.salary_rule_id and line.salary_rule_id.category_id else ''
                if code_cat not in ('DED', 'NET', 'GROSS'):
                    allow_total += line.total
                    j += 1
                    if j < 10:
                        sheet.write(row, j, int(line.total), format_num)

                if code_cat == 'DED':
                    jd += 1
                    ded += line.total
                    if jd <= 20:
                        sheet.write(row, jd, int(line.total), format_num)

                if code_cat == 'GROSS' or line.code == 'GROSS':
                    gross_val = line.total
                if code_cat == 'NET' or line.code == 'NET':
                    net_val = line.total

            if not gross_val:
                gross_val = allow_total
            if not net_val:
                net_val = allow_total - ded

            sheet.write(row, 10, int(gross_val), format_num)
            sheet.write(row, 21, int(ded), format_num)
            sheet.write(row, 22, int(net_val), format_num)
            row += 1

        workbook.close()
        output.seek(0)
        filename = f"Salary_Sheet_{self.name or 'Batch'}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name,
            'res_id': self.id,
            'type': 'binary',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    def action_export_bank_disbursement_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Bank Disbursement')

        format_header = workbook.add_format({'font_size': 10, 'bold': True, 'align': 'center', 'valign': 'vcenter'})
        format_data = workbook.add_format({'font_size': 8, 'valign': 'vcenter'})
        format_num = workbook.add_format({'font_size': 8, 'valign': 'vcenter', 'num_format': '#,##0'})

        sheet.set_column(0, 0, 5)
        sheet.set_column(1, 1, 15)
        sheet.set_column(2, 2, 25)
        sheet.set_column(3, 3, 25)
        sheet.set_column(4, 4, 15)

        sheet.write(0, 0, 'SN', format_header)
        sheet.write(0, 1, 'Employee ID', format_header)
        sheet.write(0, 2, 'Name of Employee', format_header)
        sheet.write(0, 3, 'Account Number', format_header)
        sheet.write(0, 4, 'Amount (BDT)', format_header)

        row = 1
        idx = 1
        for slip in self.slip_ids:
            if slip.contract_id and slip.contract_id.payment_type == 'bank':
                sheet.write(row, 0, idx, format_data)
                sheet.write(row, 1, slip.employee_id.employee_id or '', format_data)
                holder_name = slip.contract_id.bank_account_id.acc_holder_name if slip.contract_id.bank_account_id else slip.employee_id.name
                sheet.write(row, 2, holder_name or '', format_data)
                acc_no = slip.contract_id.bank_account_id.acc_number if slip.contract_id.bank_account_id else ''
                sheet.write(row, 3, acc_no or '', format_data)

                net_amount = 0.0
                allow_total = 0.0
                ded_total = 0.0
                for line in slip.line_ids:
                    code_cat = line.salary_rule_id.category_id.code if line.salary_rule_id and line.salary_rule_id.category_id else ''
                    if code_cat == 'NET' or line.code == 'NET':
                        net_amount = line.total
                    elif code_cat == 'DED':
                        ded_total += line.total
                    elif code_cat not in ('NET', 'GROSS'):
                        allow_total += line.total
                if not net_amount:
                    net_amount = allow_total - ded_total
                sheet.write(row, 4, math.ceil(net_amount), format_num)
                row += 1
                idx += 1

        workbook.close()
        output.seek(0)
        filename = f"Bank_Disbursement_{self.name or 'Batch'}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name,
            'res_id': self.id,
            'type': 'binary',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    def action_export_bonus_sheet_xlsx(self):
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Bonus Sheet')

        format_header = workbook.add_format({'font_size': 10, 'bold': True, 'align': 'center', 'valign': 'vcenter'})
        format_data = workbook.add_format({'font_size': 8, 'valign': 'vcenter'})
        format_num = workbook.add_format({'font_size': 8, 'valign': 'vcenter', 'num_format': '#,##0'})

        sheet.set_column(0, 0, 4)
        sheet.set_column(1, 1, 12)
        sheet.set_column(2, 2, 22)
        sheet.set_column(3, 3, 18)
        sheet.set_column(4, 4, 14)
        for x in range(5, 20):
            sheet.set_column(x, x, 10)

        sheet.write(0, 0, 'SN', format_header)
        sheet.write(0, 1, 'ID', format_header)
        sheet.write(0, 2, 'Name', format_header)
        sheet.write(0, 3, 'DESIGNATION', format_header)
        sheet.write(0, 4, 'Joining Date', format_header)

        row = 1
        for idx, slip in enumerate(self.slip_ids, start=1):
            sheet.write(row, 0, idx, format_data)
            sheet.write(row, 1, slip.employee_id.employee_id or '', format_data)
            sheet.write(row, 2, slip.employee_id.name or '', format_data)
            sheet.write(row, 3, slip.employee_id.job_title or (slip.employee_id.job_id.name if slip.employee_id.job_id else ''), format_data)
            jdate = str(slip.contract_id.date_start) if slip.contract_id and slip.contract_id.date_start else ''
            sheet.write(row, 4, jdate, format_data)

            col = 5
            for line in slip.line_ids:
                if row == 1:
                    sheet.write(0, col, line.salary_rule_id.code if line.salary_rule_id else line.code, format_header)
                sheet.write(row, col, int(line.total), format_num)
                col += 1
            row += 1

        workbook.close()
        output.seek(0)
        filename = f"Bonus_Sheet_{self.name or 'Batch'}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name,
            'res_id': self.id,
            'type': 'binary',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

