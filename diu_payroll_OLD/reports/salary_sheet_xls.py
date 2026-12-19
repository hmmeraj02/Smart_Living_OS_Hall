

from odoo import models
import math
class SalarySheetXls(models.AbstractModel):
    _name = 'report.diu_payroll.report_salary_sheet_xls'
    _inherit = 'report.odoo_report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, lines):
        format1 = workbook.add_format({'font_size': 10, 'align': 'vcenter', 'bold': True})
        format2 = workbook.add_format({'font_size': 8, 'align': 'vcenter', })
        sheet = workbook.add_worksheet('Salary Sheet')

        sheet.set_column(0,0,3)
        sheet.set_column(1,1,8)
        sheet.set_column(2,2,14)
        sheet.set_column(3,3,12)
        for x in range(4,22):
            sheet.set_column(x,x,5)

        sheet.write(0, 0, 'SN', format1)
        sheet.write(0, 1, 'ID', format1)
        sheet.write(0, 2, 'Name', format1)
        sheet.write(0, 3, 'DESIGNATION', format1)
        sheet.write(0, 4, 'B.P', format1)
        sheet.write(0, 5, 'H.R', format1)
        sheet.write(0, 6, 'M.A', format1)
        sheet.write(0, 7, 'C.A', format1)
        sheet.write(0, 8, 'R.A', format1)
        sheet.write(0, 9, 'O.A', format1)
        sheet.write(0, 10, 'Total', format1)
        sheet.write(0, 11, 'P.F', format1)
        sheet.write(0, 12, 'C.P.L', format1)
        sheet.write(0, 13, 'S.D', format1)
        sheet.write(0, 14, 'Adv.', format1)
        sheet.write(0, 15, 'Tax', format1)
        sheet.write(0, 16, 'G.I.', format1)
        sheet.write(0, 17, 'CLPB', format1)
        sheet.write(0, 18, 'TranF', format1)
        sheet.write(0, 19, 'BF', format1)
        sheet.write(0, 20, 'SAR', format1)
        sheet.write(0, 21, 'Total', format1)
        sheet.write(0, 22, 'Netpay', format1)

        # sheet.write(2, 3, lines.name, format2)
        # sheet.write(3, 2, 'Age', format1)
        # sheet.write(3, 3, "hello", format2)
        i = 0
        for slip in lines.slip_ids:
            i = i+1
            sheet.write(i, 0, i, format2)
            sheet.write(i, 1, slip.employee_id.employee_id, format2)
            sheet.write(i, 2, slip.employee_id.name, format2)
            sheet.write(i, 3, slip.employee_id.job_title, format2)
            j = 3
            jd = 10
            ded = 0
            for line in slip.line_ids:
                if line.salary_rule_id.category_id.code != 'DED' and line.salary_rule_id.category_id.code != 'NET' and line.salary_rule_id.category_id.code != 'GROSS':
                    j = j + 1
                    if j < 10:
                        sheet.write(i, j, int(line.total), format2)

                if line.salary_rule_id.category_id.code == 'DED':
                    jd = jd + 1
                    ded = ded + line.total
                    sheet.write(i, jd, int(line.total), format2)

                sheet.write(i, 21, int(ded), format2)

                if line.salary_rule_id.category_id.code == 'GROSS':
                    sheet.write(i, 10, int(line.total), format2)
                if line.salary_rule_id.category_id.code == 'NET':
                    sheet.write(i, 22, int(line.total), format2)
