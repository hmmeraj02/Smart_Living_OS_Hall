# -*- coding: utf-8 -*-

from odoo import api, models, fields


class ReportItem:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def __getattr__(self, name):
        return self.__dict__.get(name, '')


class AdvanceSalaryReportPdf(models.AbstractModel):
    _name = 'report.diu_payroll_report.advance_salary_report_pdf'
    _description = 'Advance Salary Report PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        report = self.env['ir.actions.report']._get_report_from_name('diu_payroll_report.advance_salary_report_pdf')
        docs = self.env['diu_payroll_advance_salary.report.wizard'].browse(docids)
        return {
            'doc_ids': docs,
            'doc_model': report.model if report else 'diu_payroll_advance_salary.report.wizard',
            'docs': docs,
            'report_data': self.get_data,
        }

    def get_data(self, month, year):
        search = month[0:3] + "-" + str(year)
        data = []
        hr_payslip_run = self.env['hr.payslip.run'].search([('batch_sequence', 'like', search), ('state', '=', 'done')])
        for run in hr_payslip_run:
            for slip in run.slip_ids:
                for val in slip.line_ids:
                    if val.code == 'Adv' and val.total > 0:
                        data.append(ReportItem(
                            name=slip.employee_id.name or '',
                            employee_id=slip.employee_id.employee_id or '',
                            amount=val.total,
                        ))
        return data