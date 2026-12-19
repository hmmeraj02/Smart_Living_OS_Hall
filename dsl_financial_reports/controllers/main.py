# -*- coding: utf-8 -*-
import io
import json
import re

from odoo import http, _
from odoo.http import request, content_disposition

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class DslFinReportController(http.Controller):

    @http.route('/dsl_fin/export', type='http', auth='user', methods=['POST'], csrf=True)
    def export(self, data, **kwargs):
        """Download a statement as PDF or XLSX. ``data`` is a JSON string {kind, fmt, filters, aged_kind}."""
        payload = json.loads(data)
        kind = payload.get('kind') or 'pl'
        fmt = payload.get('fmt') or 'xlsx'
        request.env['dsl.fin.report']._check_access_rights_fin()
        table = request.env['dsl.fin.report.export'].build_table(
            kind, payload.get('filters'), payload.get('aged_kind') or 'receivable')
        stem = re.sub(r'[^A-Za-z0-9]+', '_', table['title']).strip('_')
        if fmt == 'pdf':
            report = request.env.ref('dsl_financial_reports.action_report_dsl_statement')
            pdf, _mime = report._render_qweb_pdf(report.report_name, [], data={
                'kind': kind, 'filters': payload.get('filters'), 'aged_kind': payload.get('aged_kind')})
            return request.make_response(pdf, headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', content_disposition('%s.pdf' % stem)),
            ])
        content = self._xlsx(table)
        return request.make_response(content, headers=[
            ('Content-Type', XLSX_MIME),
            ('Content-Disposition', content_disposition('%s.xlsx' % stem)),
        ])

    # ------------------------------------------------------------------
    def _xlsx(self, table):
        import xlsxwriter
        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {'in_memory': True})
        ws = wb.add_worksheet(table['title'][:31])
        navy, ink = '#0B1E36', '#0F172A'
        base = {'font_name': 'Calibri', 'font_size': 10, 'font_color': ink}
        f_title = wb.add_format(dict(base, bold=True, font_size=16, font_color=navy))
        f_sub = wb.add_format(dict(base, font_color='#475569'))
        f_head = wb.add_format(dict(base, bold=True, font_color='#FFFFFF', bg_color=navy, border=1,
                                    border_color=navy, valign='vcenter', text_wrap=True))
        f_head_num = wb.add_format(dict(base, bold=True, font_color='#FFFFFF', bg_color=navy, border=1,
                                        border_color=navy, align='right', valign='vcenter', text_wrap=True))
        num_fmt = '#,##0.00;[Red](#,##0.00);"-"'
        styles = {
            'group': dict(bold=True, bg_color='#E8EEF7'),
            'layer': dict(bold=True, bg_color='#F6F8FB'),
            'account': dict(),
            'subtotal': dict(bold=True, bg_color='#F1F5F9', top=1),
            'total': dict(bold=True, bg_color='#E8EEF7', top=2, bottom=6),
        }
        cache = {}

        def fmt_for(cls, kind, lvl=0):
            key = (cls, kind, lvl if kind == 'text' else 0)
            if key not in cache:
                props = dict(base, **styles.get(cls, {}))
                if kind == 'num':
                    props.update(num_format=num_fmt, align='right')
                elif kind == 'pct':
                    props.update(num_format='0.0"%";[Red]-0.0"%";"-"', align='right')
                else:
                    props.update(indent=lvl)
                cache[key] = wb.add_format(props)
            return cache[key]

        ws.write(0, 0, table['title'], f_title)
        ws.write(1, 0, '%s  |  %s' % (table['company'], table['subtitle']), f_sub)
        ws.write(2, 0, 'Halls: %s  |  %s  |  Amounts in %s' % (
            table['halls_text'], 'Posted entries only' if table.get('posted_only') else 'Including drafts', table['currency']), f_sub)
        header_row = 4
        num_start = table['num_start']
        for c, h in enumerate(table['headers']):
            ws.write(header_row, c, h, f_head_num if c >= num_start else f_head)
        row_idx = header_row + 1
        for r in table['rows']:
            for c, value in enumerate(r['cells']):
                if c >= num_start and isinstance(value, (int, float)):
                    kind = 'pct' if c in table['pct_cols'] else 'num'
                    ws.write_number(row_idx, c, value, fmt_for(r['cls'], kind))
                else:
                    indent = r['lvl'] if c == (num_start - 1 if num_start > 1 else 0) else 0
                    ws.write(row_idx, c, value if value is not None else '', fmt_for(r['cls'], 'text', indent))
            row_idx += 1
        ws.freeze_panes(header_row + 1, num_start)
        widths = [14, 46] if num_start == 2 else ([38] if num_start == 1 else [11, 14, 10, 24, 40, 18])
        for c in range(len(table['headers'])):
            ws.set_column(c, c, widths[c] if c < len(widths) else 18)
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
        ws.repeat_rows(header_row)
        wb.close()
        return out.getvalue()
