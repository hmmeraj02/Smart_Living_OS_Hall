# -*- coding: utf-8 -*-

import base64
from io import BytesIO
from datetime import datetime
import xlsxwriter
from odoo import fields, models, api, _


class GroupInsuranceReportWizard(models.TransientModel):
    _name = 'diu_payroll_group_insurance.report.wizard'
    _description = 'Group Insurance Report Wizard'

    @api.model
    def year_selection(self):
        year_list = []
        for year in range(2016, datetime.now().year + 2):
            year_list.append((str(year), str(year)))
        return year_list

    start_date = fields.Date(string='Start Date', required=True)
    end_date = fields.Date(string='End Date', required=True)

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
            return self.env.ref('diu_payroll_report.diu_payroll_group_insurance_report').report_action(self)
        else:
            self.generate_xls_report()
            return {
                'name': _('Group Insurance Report'),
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
        worksheet = workbook.add_worksheet('Group Insurance Report')

        style_title = workbook.add_format({'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter'})
        style_sub = workbook.add_format({'bold': True, 'font_size': 11, 'align': 'center', 'valign': 'vcenter'})
        style_header = workbook.add_format({'bold': True, 'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'bg_color': '#f2f2f2'})
        style_center = workbook.add_format({'font_size': 9, 'align': 'center', 'valign': 'vcenter', 'border': 1})
        style_left = workbook.add_format({'font_size': 9, 'align': 'left', 'valign': 'vcenter', 'border': 1})
        style_num = workbook.add_format({'font_size': 9, 'align': 'right', 'valign': 'vcenter', 'border': 1, 'num_format': '#,##0'})

        worksheet.merge_range(0, 0, 0, 6, 'Group Insurance Report', style_title)
        worksheet.merge_range(1, 0, 1, 6, f'Start Date: {self.start_date}   End Date: {self.end_date}', style_sub)

        worksheet.set_column(0, 0, 8)
        worksheet.set_column(1, 1, 18)
        worksheet.set_column(2, 2, 25)
        worksheet.set_column(3, 3, 22)
        worksheet.set_column(4, 4, 16)
        worksheet.set_column(5, 5, 10)
        worksheet.set_column(6, 6, 18)

        worksheet.write(2, 0, 'SN', style_header)
        worksheet.write(2, 1, 'Employee ID', style_header)
        worksheet.write(2, 2, 'Employee Name', style_header)
        worksheet.write(2, 3, 'Employee Designation', style_header)
        worksheet.write(2, 4, 'Birthday', style_header)
        worksheet.write(2, 5, 'Age', style_header)
        worksheet.write(2, 6, 'Amount (BDT)', style_header)

        data = []
        domain = [('date_from', '>=', self.start_date), ('date_from', '<=', self.end_date), ('state', '=', 'done')]
        hr_payslip = self.env['hr.payslip'].search(domain)
        today = datetime.today()

        emp_totals = {}
        for slip in hr_payslip:
            emp = slip.employee_id
            emp_key = emp.employee_id or str(emp.id)
            if emp_key not in emp_totals:
                age_val = ''
                bday_val = ''
                if emp.birthday:
                    bday = emp.birthday
                    bday_val = str(bday)
                    over_thresh = (today.month, today.day) < (bday.month, bday.day)
                    age_val = today.year - bday.year - 1 if over_thresh else today.year - bday.year

                emp_totals[emp_key] = {
                    'employee_id': emp.employee_id or '',
                    'name': emp.name or '',
                    'designation': emp.job_title or (emp.job_id.name if emp.job_id else ''),
                    'birthday': bday_val,
                    'age': age_val,
                    'amount': 0.0,
                }

            for line in slip.line_ids:
                if line.code in ('G.I', 'GL') and line.total > 0:
                    emp_totals[emp_key]['amount'] += line.total

        row_idx = 3
        sn = 1
        for key, rec in emp_totals.items():
            if rec['amount'] > 0:
                worksheet.write(row_idx, 0, sn, style_center)
                worksheet.write(row_idx, 1, rec['employee_id'], style_left)
                worksheet.write(row_idx, 2, rec['name'], style_left)
                worksheet.write(row_idx, 3, rec['designation'], style_left)
                worksheet.write(row_idx, 4, rec['birthday'], style_center)
                worksheet.write(row_idx, 5, rec['age'], style_center)
                worksheet.write(row_idx, 6, int(rec['amount']), style_num)
                row_idx += 1
                sn += 1

        workbook.close()
        output.seek(0)
        f_name = f"Group-Insurance-Report-{self.month}-{self.year}.xlsx"
        self.write({
            'state': 'get',
            'file_data': base64.b64encode(output.getvalue()),
            'file_name': f_name,
        })
