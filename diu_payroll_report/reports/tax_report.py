# -*- coding: utf-8 -*-

from odoo import api, models, fields


class ReportItem:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def __getattr__(self, name):
        return self.__dict__.get(name, '')


class TaxReportPdf(models.AbstractModel):
    _name = 'report.diu_payroll_report.tax_report_pdf'
    _description = 'Tax Report PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        report = self.env['ir.actions.report']._get_report_from_name('diu_payroll_report.tax_report_pdf')
        docs = self.env['diu_payroll_tax_report.report.wizard'].browse(docids)
        return {
            'doc_ids': docs,
            'doc_model': report.model if report else 'diu_payroll_tax_report.report.wizard',
            'docs': docs,
            'report_data': self.get_data,
        }

    def get_data(self, start_date, end_date):
        domain = [('date_from', '>=', start_date), ('date_from', '<=', end_date), ('state', '=', 'done')]
        hr_payslip = self.env['hr.payslip'].search(domain)

        emp_totals = {}
        for slip in hr_payslip:
            emp = slip.employee_id
            emp_key = emp.employee_id or str(emp.id)
            if emp_key not in emp_totals:
                emp_totals[emp_key] = {
                    'name': emp.name or '',
                    'designation': emp.job_title or (emp.job_id.name if emp.job_id else ''),
                    'employee_id': emp.employee_id or '',
                    'etin': getattr(emp, 'etin', '') or '',
                    'amount': 0.0,
                }

            for val in slip.line_ids:
                if val.code == 'Tax' and val.total > 0:
                    emp_totals[emp_key]['amount'] += val.total

        data = [ReportItem(**item) for item in emp_totals.values() if item['amount'] > 0]
        return data
