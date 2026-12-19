# -*- coding: utf-8 -*-

import json
from odoo import http
from odoo.http import request
from odoo.tools.safe_eval import safe_eval, time


class PrintPreviewController(http.Controller):

    @http.route('/pdf_print_preview/get_report_name', type='json', auth='user')
    def get_report_name(self, report_name=False, data=None):
        file_name = ''
        wkhtmltopdf_state = 'ok'

        try:
            wkhtmltopdf_state = request.env['ir.actions.report'].get_wkhtmltopdf_state()
        except Exception:
            pass

        if report_name:
            try:
                report = request.env['ir.actions.report']._get_report_from_name(report_name)
                if report:
                    print_report_name = report.print_report_name
                    if isinstance(data, str):
                        try:
                            data = json.loads(data)
                        except Exception:
                            data = {}
                    elif not isinstance(data, dict):
                        data = {}

                    res_ids = data.get('active_ids', [])
                    records = request.env[report.model].browse(res_ids)
                    if print_report_name and len(records) == 1:
                        file_name = safe_eval(print_report_name, {'object': records, 'time': time})
            except Exception:
                pass

        return {
            'file_name': file_name,
            'wkhtmltopdf_state': wkhtmltopdf_state,
        }
