# -*- coding: utf-8 -*-
from odoo import models, api


class DslSlReportAbstract(models.AbstractModel):
    _name = 'report.dsl_sl_report.report_sl_management'
    _description = 'Smart Living Consolidated Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        if data is None:
            data = {}

        wizard = self.env['dsl.sl.report.wizard'].browse(docids) if docids else self.env['dsl.sl.report.wizard']

        return {
            'doc_ids': docids,
            'doc_model': 'dsl.sl.report.wizard',
            'docs': wizard,
            'report_type': data.get('report_type', 'availability'),
            'report_docs': data.get('report_docs', []),
            'totals': data.get('totals', {}),
            'filters': data.get('filters', {}),
        }
