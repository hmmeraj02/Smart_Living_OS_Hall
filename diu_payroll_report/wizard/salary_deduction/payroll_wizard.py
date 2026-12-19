# -*- coding: utf-8 -*-

import base64
from io import BytesIO
from datetime import datetime
import xlsxwriter
from odoo import fields, models, api, _


class SalaryDeductionReportWizard(models.TransientModel):
    _name = 'diu_payroll_salary_deduction.report.wizard'
    _description = 'Salary Deduction Report Wizard'

    @api.model
    def year_selection(self):
        year_list = []
        for year in range(2016, datetime.now().year + 2):
            year_list.append((str(year), str(year)))
        return year_list

    year = fields.Selection(
        year_selection,
        string="Year",
        default=lambda self: str(datetime.now().year),
    )
    month = fields.Selection(
        [('January', 'January'), ('February', 'February'), ('March', 'March'), ('April', 'April'),
         ('May', 'May'), ('June', 'June'), ('July', 'July'), ('August', 'August'),
         ('September', 'September'), ('October', 'October'), ('November', 'November'), ('December', 'December')],
        string='Month',
        default=lambda self: str(datetime.now().strftime('%B')),
    )

    view_by = fields.Selection([('pdf', 'PDF'), ('xls', 'XLS')], string='View by', required=True, default='pdf')
    state = fields.Selection([('choose', 'choose'), ('get', 'get')], default='choose')
    file_data = fields.Binary(string='File')
    file_name = fields.Char(string='File Name', readonly=True)

    def print_report(self):
        if self.view_by == 'pdf':
            return self.env.ref('diu_payroll_report.diu_payroll_salary_deduction_report').report_action(self)
        else:
            self.generate_xls_report()
            return {
                'name': _('Salary Deduction Report'),
                'res_model': self._name,
                'view_mode': 'form',
                'res_id': self.id,
                'target': 'new',
                'type': 'ir.actions.act_window',
            }

    def generate_xls_report(self):
        self.ensure_one()
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Salary Deduction Report')

        style_title = workbook.add_format({'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter'})
        style_sub = workbook.add_format({'bold': True, 'font_size': 11, 'align': 'center', 'valign': 'vcenter'})
        style_header = workbook.add_format({'bold': True, 'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'bg_color': '#f2f2f2'})
        style_center = workbook.add_format({'font_size': 9, 'align': 'center', 'valign': 'vcenter', 'border': 1})
        style_left = workbook.add_format({'font_size': 9, 'align': 'left', 'valign': 'vcenter', 'border': 1})
        style_num = workbook.add_format({'font_size': 9, 'align': 'right', 'valign': 'vcenter', 'border': 1, 'num_format': '#,##0'})

        worksheet.merge_range(0, 0, 0, 3, 'Salary Deduction Report', style_title)
        worksheet.merge_range(1, 0, 1, 3, f'Year: {self.year}   Month: {self.month}', style_sub)

        worksheet.set_column(0, 0, 8)
        worksheet.set_column(1, 1, 20)
        worksheet.set_column(2, 2, 30)
        worksheet.set_column(3, 3, 20)

        worksheet.write(2, 0, 'SN', style_header)
        worksheet.write(2, 1, 'Employee ID', style_header)
        worksheet.write(2, 2, 'Name of Employee', style_header)
        worksheet.write(2, 3, 'Amount (BDT)', style_header)

        search = self.month[0:3] + "-" + self.year
        hr_payslip_run = self.env['hr.payslip.run'].search([('batch_sequence', 'like', search), ('state', '=', 'done')])
        row_idx = 3
        sn = 1
        for run in hr_payslip_run:
            for slip in run.slip_ids:
                for line in slip.line_ids:
                    if line.code == 'SD' and line.total > 0:
                        worksheet.write(row_idx, 0, sn, style_center)
                        worksheet.write(row_idx, 1, slip.employee_id.employee_id or '', style_left)
                        worksheet.write(row_idx, 2, slip.employee_id.name or '', style_left)
                        worksheet.write(row_idx, 3, int(line.total), style_num)
                        row_idx += 1
                        sn += 1

        workbook.close()
        output.seek(0)
        f_name = f"Salary-Deduction-Report-{self.month}-{self.year}.xlsx"
        self.write({
            'state': 'get',
            'file_data': base64.b64encode(output.getvalue()),
            'file_name': f_name,
        })