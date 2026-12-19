

from odoo import models
import math
class SalarySheetXls(models.AbstractModel):
    _name = 'report.diu_payroll.report_salary_bonus_sheet_xls'
    _inherit = 'report.odoo_report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, lines):
        format1 = workbook.add_format({'font_size': 10, 'align': 'vcenter', 'bold': True})
        format2 = workbook.add_format({'font_size': 8, 'align': 'vcenter', })
        sheet = workbook.add_worksheet('Salary Sheet')

        sheet.set_column(0,0,3)
        sheet.set_column(1,1,8)
        sheet.set_column(2,2,14)
        sheet.set_column(3,3,12)
        sheet.set_column(4,4,12)
        for x in range(5,22):
            sheet.set_column(x,x,5)

        sheet.write(0, 0, 'SN', format1)
        sheet.write(0, 1, 'ID', format1)
        sheet.write(0, 2, 'Name', format1)
        sheet.write(0, 3, 'DESIGNATION', format1)
        sheet.write(0, 4, 'Joining Date', format1)
        i = 1
        for slip in lines.slip_ids:
            sheet.write(i, 0, i, format2)
            sheet.write(i, 1, slip.employee_id.employee_id, format2)
            sheet.write(i, 2, slip.employee_id.name, format2)
            sheet.write(i, 3, slip.employee_id.job_title, format2)
            sheet.write(i, 4, slip.contract_id.date_start, format2)
            j = 5
            for line in slip.line_ids:
                if i == 1:
                    sheet.write(0, j, line.salary_rule_id.code, format1)
                sheet.write(i, j, int(line.total), format2)
                j = j + 1
            i = i + 1

