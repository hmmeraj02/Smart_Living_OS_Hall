# -*- coding: utf-8 -*-
"""Flat, format-agnostic tables shared by the PDF and XLSX exports."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DslFinReportExport(models.AbstractModel):
    _name = 'dsl.fin.report.export'
    _description = 'DSL Hall Financial Report Export Table'

    @api.model
    def build_table(self, kind, filters=None, aged_kind='receivable'):
        """Return ``{title, subtitle, company, halls_text, currency, headers, rows, num_start, pct_cols}``.

        Each row is ``{'cells': [...], 'lvl': int, 'cls': 'group|layer|account|subtotal|total'}``.
        """
        engine = self.env['dsl.fin.report']
        if kind in ('payment_register', 'cash_book', 'gl_group'):
            return self.env['dsl.fin.report'].get_operational(kind, filters)
        if kind == 'aged':
            return self._aged_table(engine, filters, aged_kind)
        if kind == 'gl':
            return self._gl_table(engine, filters)
        env = engine.get_statement(kind, filters)
        headers = [_("Code"), _("Description")] + [c['label'] for c in env['columns']]
        pct_cols = {2 + i for i, c in enumerate(env['columns']) if c['type'] == 'pct'}
        rows = []
        for r in env['rows']:
            rows.append({'cells': [r['code'], r['name']] + r['values'], 'lvl': r['lvl'],
                         'cls': r['type'] if r['type'] != 'layer' else ('group' if r['lvl'] == 0 else 'layer')})
        return {
            'title': env['title'], 'subtitle': env['subtitle'], 'company': env['company'],
            'halls_text': env['halls_text'], 'currency': env['currency_name'], 'headers': headers,
            'rows': rows, 'num_start': 2, 'pct_cols': pct_cols,
            'posted_only': env['posted_only'],
        }

    def _meta(self, engine, filters, title, subtitle):
        f = engine._normalize_filters(filters)
        env = engine._envelope('tb', f, engine._periods('tb', f), [], [])
        return {'title': title, 'subtitle': subtitle, 'company': env['company'],
                'halls_text': env['halls_text'], 'currency': env['currency_name'],
                'posted_only': env['posted_only'], 'pct_cols': set()}

    def _gl_table(self, engine, filters):
        f = engine._normalize_filters(filters)
        ledger = engine.get_ledger_export(filters)
        subtitle = "%s – %s" % (f['date_from'].strftime('%d %b %Y'), f['date_to'].strftime('%d %b %Y'))
        out = self._meta(engine, filters, _("General Ledger"), subtitle)
        out.update(headers=[_("Date"), _("Entry"), _("Journal"), _("Partner"), _("Description"), _("Hall"),
                            _("Debit"), _("Credit"), _("Balance")], num_start=6)
        rows = []
        for acc in ledger:
            rows.append({'cells': ['', '', '', '', "%s %s" % (acc['code'], acc['name']), '', '', '', ''], 'lvl': 0, 'cls': 'group'})
            balance = acc['opening']
            rows.append({'cells': ['', '', '', '', _("Opening balance"), '', '', '', round(balance, 2)], 'lvl': 1, 'cls': 'account'})
            tot_d = tot_c = 0.0
            for ln in acc['lines']:
                balance += ln['debit'] - ln['credit']
                tot_d += ln['debit']
                tot_c += ln['credit']
                rows.append({'cells': [ln['date'], ln['move'], ln['journal'], ln['partner'], ln['label'], ln['hall'],
                                       round(ln['debit'], 2), round(ln['credit'], 2), round(balance, 2)],
                             'lvl': 1, 'cls': 'account'})
            rows.append({'cells': ['', '', '', '', _("Total / closing"), '', round(tot_d, 2), round(tot_c, 2), round(balance, 2)],
                         'lvl': 0, 'cls': 'subtotal'})
        out['rows'] = rows
        return out

    def _aged_table(self, engine, filters, aged_kind):
        data = engine.get_aged(filters, aged_kind)
        title = _("Aged Receivables") if aged_kind == 'receivable' else _("Aged Payables")
        out = self._meta(engine, filters, title, _("As of %s", fields.Date.from_string(data['as_of']).strftime('%d %b %Y')))
        out.update(headers=[_("Partner")] + data['columns'], num_start=1)
        out['rows'] = [{'cells': [r['name']] + r['values'], 'lvl': 0, 'cls': 'account'} for r in data['rows']]
        out['rows'].append({'cells': [_("Total")] + data['totals'], 'lvl': 0, 'cls': 'total'})
        return out


class ReportStatement(models.AbstractModel):
    _name = 'report.dsl_financial_reports.statement'
    _description = 'DSL Hall Financial Statement (PDF)'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        table = self.env['dsl.fin.report.export'].build_table(
            data.get('kind'), data.get('filters'), data.get('aged_kind') or 'receivable')

        def fmt(value, col):
            if value is None or value == '':
                return ''
            if isinstance(value, (int, float)):
                if col in table['pct_cols']:
                    return "%.1f%%" % value
                if abs(value) < 0.005:
                    return "–"
                text = "{:,.2f}".format(abs(value))
                return "(%s)" % text if value < 0 else text
            return value

        rows = []
        for r in table['rows']:
            rows.append({'cls': r['cls'], 'lvl': r['lvl'],
                         'cells': [fmt(v, i) for i, v in enumerate(r['cells'])]})
        return {'doc_ids': docids, 'doc_model': False, 'data': data, 'table': table, 'rows': rows,
                'num_start': table['num_start']}
