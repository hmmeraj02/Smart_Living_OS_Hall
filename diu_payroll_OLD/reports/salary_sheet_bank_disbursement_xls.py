

from odoo import models
import math

class SalarySheetDisbursementXls(models.AbstractModel):
    _name = 'report.diu_payroll.diu_salary_bank_disbursement_report_xls'
    _inherit = 'report.odoo_report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, lines):
        format1 = workbook.add_format({'font_size': 10, 'align': 'vcenter', 'bold': True})
        format2 = workbook.add_format({'font_size': 8, 'align': 'vcenter', })
        sheet = workbook.add_worksheet('Bank Disbursement')

        sheet.set_column(0,0,5)
        sheet.set_column(1,1,20)
        sheet.set_column(2,2,20)
        sheet.set_column(3,3,20)
        sheet.set_column(4,4,20)

        sheet.write(0, 0, 'SN', format1)
        sheet.write(0, 1, 'Employee ID', format1)
        sheet.write(0, 2, 'Name of Employee', format1)
        sheet.write(0, 3, 'Account Number', format1)
        sheet.write(0, 4, 'Amount (BDT)', format1)

        i = 0
        for slip in lines.slip_ids:
            if slip.contract_id.payment_type == 'bank':
                i = i+1
                sheet.write(i, 0, i, format2)
                sheet.write(i, 1, slip.employee_id.employee_id, format2)
                sheet.write(i, 2, slip.contract_id.bank_account_id.acc_holder_name, format2)
                if slip.contract_id.bank_account_id.acc_number:
                    sheet.write(i, 3, slip.contract_id.bank_account_id.acc_number, format2)
                else:
                    sheet.write(i, 3, '', format2)

                for line in slip.line_ids:
                    if line.salary_rule_id.category_id.code == 'NET':
                        sheet.write(i, 4, math.ceil(line.total), format2)
