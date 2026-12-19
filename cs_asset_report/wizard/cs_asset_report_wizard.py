# -*- coding: utf-8 -*-
import io
import base64
from datetime import datetime

from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None


class CsAssetReportWizard(models.TransientModel):
    _name = 'cs.asset.report.wizard'
    _description = 'CS Fixed Asset Schedule Report Wizard'

    date_from = fields.Date(
        string='Opening Balance as at',
        required=True,
        default=lambda self: datetime(datetime.now().year, 7, 1).date()
    )
    date_to = fields.Date(
        string='Closing Balance as at',
        required=True,
        default=fields.Date.context_today
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company
    )
    report_line_ids = fields.One2many(
        'cs.asset.schedule.report',
        'wizard_id',
        string='Report Lines'
    )

    # ── XLS attachment (generated) ─────────────────────────────────────────
    xls_file = fields.Binary('XLS File', readonly=True)
    xls_filename = fields.Char('XLS Filename', readonly=True)

    # ─────────────────────────────────────────────────────────────────────
    # Core computation
    # ─────────────────────────────────────────────────────────────────────
    def _compute_lines(self):
        """Run SQL to build report lines and return them as a list of dicts."""
        self.ensure_one()
        date_from = str(self.date_from)
        date_to = str(self.date_to)
        company_id = self.company_id.id

        # ── Historical Cost ────────────────────────────────────────────────
        # Opening  : assets whose acquisition date < date_from  (state open or close)
        # Addition : assets acquired within [date_from, date_to]
        # Disposal : assets disposed within [date_from, date_to]  (state close)

        self.env.cr.execute("""
            SELECT
                aaa.category_id,
                aac.name                         AS category_name,
                COALESCE(aac.method_progress_factor * 100, 0)::int AS dep_rate,

                -- Historical Cost ────────────────────────────────────────
                COALESCE((
                    SELECT SUM(a.value)
                    FROM account_asset_asset a
                    WHERE a.category_id = aaa.category_id
                      AND a.company_id  = %(company_id)s
                      AND a.date < %(date_from)s
                      AND a.state IN ('open','close')
                ), 0) AS hist_opening,

                COALESCE((
                    SELECT SUM(a.value)
                    FROM account_asset_asset a
                    WHERE a.category_id = aaa.category_id
                      AND a.company_id  = %(company_id)s
                      AND a.date BETWEEN %(date_from)s AND %(date_to)s
                      AND a.state IN ('open','close')
                ), 0) AS hist_addition,

                COALESCE((
                    SELECT SUM(a.value)
                    FROM account_asset_asset a
                    WHERE a.category_id = aaa.category_id
                      AND a.company_id  = %(company_id)s
                      AND a.date BETWEEN %(date_from)s AND %(date_to)s
                      AND a.state = 'close'
                ), 0) AS hist_disposal,

                -- Accumulated Depreciation – Opening ──────────────────────
                COALESCE((
                    SELECT SUM(dl.amount)
                    FROM account_asset_depreciation_line dl
                    JOIN account_asset_asset a ON a.id = dl.asset_id
                    WHERE a.category_id         = aaa.category_id
                      AND a.company_id          = %(company_id)s
                      AND dl.move_posted_check   = TRUE
                      AND dl.depreciation_date  < %(date_from)s
                ), 0) AS dep_opening,

                -- Depreciation Charge during period ───────────────────────
                COALESCE((
                    SELECT SUM(dl.amount)
                    FROM account_asset_depreciation_line dl
                    JOIN account_asset_asset a ON a.id = dl.asset_id
                    WHERE a.category_id         = aaa.category_id
                      AND a.company_id          = %(company_id)s
                      AND dl.move_posted_check   = TRUE
                      AND dl.depreciation_date BETWEEN %(date_from)s AND %(date_to)s
                      AND a.state = 'open'
                ), 0) AS dep_charge,

                -- Adjustment (disposed assets' accumulated dep in period) ─
                COALESCE((
                    SELECT SUM(dl.amount)
                    FROM account_asset_depreciation_line dl
                    JOIN account_asset_asset a ON a.id = dl.asset_id
                    WHERE a.category_id         = aaa.category_id
                      AND a.company_id          = %(company_id)s
                      AND dl.move_posted_check   = TRUE
                      AND dl.depreciation_date BETWEEN %(date_from)s AND %(date_to)s
                      AND a.state = 'close'
                ), 0) AS dep_adjustment

            FROM account_asset_asset aaa
            JOIN account_asset_category aac ON aac.id = aaa.category_id
            WHERE aaa.company_id = %(company_id)s
              AND aaa.state IN ('open','close')
            GROUP BY aaa.category_id, aac.name, aac.method_progress_factor
            ORDER BY aac.name
        """, {
            'company_id': company_id,
            'date_from': date_from,
            'date_to': date_to,
        })
        rows = self.env.cr.dictfetchall()

        lines = []
        for r in rows:
            hist_closing = (r['hist_opening'] + r['hist_addition']) - r['hist_disposal']
            dep_closing  = (r['dep_opening']  + r['dep_charge'])    - r['dep_adjustment']
            wdv          = hist_closing - dep_closing

            lines.append({
                'category_id': r['category_id'],
                'dep_rate':     r['dep_rate'],

                'hist_opening':  r['hist_opening'],
                'hist_addition': r['hist_addition'],
                'hist_disposal': r['hist_disposal'],
                'hist_closing':  hist_closing,

                'dep_opening':    r['dep_opening'],
                'dep_charge':     r['dep_charge'],
                'dep_adjustment': r['dep_adjustment'],
                'dep_closing':    dep_closing,

                'wdv': wdv,
            })
        return lines

    def _get_or_create_lines(self):
        """Delete old lines for this wizard, recompute, store and return."""
        self.ensure_one()
        # Delete existing lines
        self.report_line_ids.unlink()

        rows = self._compute_lines()
        vals_list = [
            {
                'wizard_id':      self.id,
                'company_id':     self.company_id.id,
                'currency_id':    self.company_id.currency_id.id,
                'date_from':      self.date_from,
                'date_to':        self.date_to,
                'sequence':       seq,
                **{k: v for k, v in r.items()},
            }
            for seq, r in enumerate(rows, start=1)
        ]
        created = self.env['cs.asset.schedule.report'].create(vals_list)
        if not created:
            raise UserError(_('No fixed asset data found for the selected date range.'))
        return created

    # ─────────────────────────────────────────────────────────────────────
    # Actions
    # ─────────────────────────────────────────────────────────────────────
    def action_print_pdf(self):
        lines = self._get_or_create_lines()
        return self.env.ref(
            'cs_asset_report.action_report_cs_asset_schedule'
        ).report_action(lines)

    def action_preview(self):
        lines = self._get_or_create_lines()
        return self.env.ref(
            'cs_asset_report.action_report_cs_asset_schedule_preview'
        ).report_action(lines)

    def action_export_xls(self):
        if not xlsxwriter:
            raise UserError(_('xlsxwriter library is not installed. Please install it: pip install xlsxwriter'))

        lines_data = self._compute_lines()
        company    = self.company_id
        date_from  = self.date_from
        date_to    = self.date_to

        output   = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        ws       = workbook.add_worksheet('Fixed Assets Schedule')

        # ── Formats ────────────────────────────────────────────────────────
        fmt_title = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'font_size': 14,
        })
        fmt_subtitle = workbook.add_format({
            'align': 'center', 'valign': 'vcenter', 'font_size': 11,
        })
        fmt_header_group = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'border': 1, 'bg_color': '#D9E1F2', 'text_wrap': True,
            'font_size': 9,
        })
        fmt_header_sub = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'border': 1, 'bg_color': '#E9EFF9', 'text_wrap': True,
            'font_size': 8,
        })
        fmt_label = workbook.add_format({
            'align': 'left', 'valign': 'vcenter',
            'border': 1, 'text_wrap': True, 'font_size': 9,
        })
        fmt_num = workbook.add_format({
            'num_format': '#,##0', 'align': 'right', 'valign': 'vcenter',
            'border': 1, 'font_size': 9,
        })
        fmt_rate = workbook.add_format({
            'num_format': '0"%"', 'align': 'center', 'valign': 'vcenter',
            'border': 1, 'font_size': 9,
        })
        fmt_total_label = workbook.add_format({
            'bold': True, 'align': 'left', 'valign': 'vcenter',
            'border': 1, 'bg_color': '#F2F2F2',
        })
        fmt_total_num = workbook.add_format({
            'bold': True, 'num_format': '#,##0', 'align': 'right',
            'valign': 'vcenter', 'border': 1, 'bg_color': '#F2F2F2',
        })
        fmt_total_num2 = workbook.add_format({
            'bold': True, 'num_format': '#,##0', 'align': 'right',
            'valign': 'vcenter', 'border': 1, 'bg_color': '#FFFACD',
        })

        # ── Column widths ──────────────────────────────────────────────────
        #   A=Particulars  B=OB-Cost  C=Add  D=Disp  E=CB-Cost
        #   F=Rate  G=OB-Dep  H=Charge  I=Adj  J=CB-Dep  K=WDV
        ws.set_column('A:A', 22)
        ws.set_column('B:E', 16)
        ws.set_column('F:F', 9)
        ws.set_column('G:J', 16)
        ws.set_column('K:K', 16)

        # ── Row 0 : Company name ───────────────────────────────────────────
        ws.merge_range('A1:K1', company.name, fmt_title)
        ws.set_row(0, 22)

        # ── Row 1 : Report name ────────────────────────────────────────────
        ws.merge_range('A2:K2', 'Fixed Assets Schedule', fmt_subtitle)
        ws.set_row(1, 18)

        # ── Row 2 : As at date ─────────────────────────────────────────────
        ws.merge_range(
            'A3:K3',
            'As at {}'.format(date_to.strftime('%d %B %Y') if hasattr(date_to, 'strftime')
                              else str(date_to)),
            fmt_subtitle
        )
        ws.set_row(2, 16)

        # ── Row 3 blank ────────────────────────────────────────────────────
        ws.set_row(3, 6)

        # ── Row 4 : Group headers ──────────────────────────────────────────
        ws.merge_range('A5:A6', 'Particulars', fmt_header_group)
        ws.merge_range('B5:E5', 'Historical Cost', fmt_header_group)
        ws.write('F5', 'Dep rate\n(%)', fmt_header_group)
        ws.merge_range('G5:J5', 'Depreciation', fmt_header_group)
        ws.merge_range('K5:K6',
                       'Written\nDown Value\nas at\n{}'.format(
                           date_to.strftime('%d %b %Y') if hasattr(date_to, 'strftime')
                           else str(date_to)),
                       fmt_header_group)
        ws.set_row(4, 30)

        # ── Row 5 : Sub-headers ────────────────────────────────────────────
        ob_label = 'Opening\nBalance as at\n{}'.format(
            date_from.strftime('%d %b %Y') if hasattr(date_from, 'strftime') else str(date_from))
        cb_label = 'Closing\nBalance as at\n{}'.format(
            date_to.strftime('%d %b %Y') if hasattr(date_to, 'strftime') else str(date_to))

        ws.write('B6', ob_label, fmt_header_sub)
        ws.write('C6', 'Addition\nduring\nthe year', fmt_header_sub)
        ws.write('D6', 'Disposal\nduring\nthe year', fmt_header_sub)
        ws.write('E6', cb_label, fmt_header_sub)
        ws.write('F6', '', fmt_header_sub)
        ws.write('G6', ob_label, fmt_header_sub)
        ws.write('H6', 'Depreciation\nCharge\nduring the year', fmt_header_sub)
        ws.write('I6', 'Adjustment\nduring the year', fmt_header_sub)
        ws.write('J6', cb_label, fmt_header_sub)
        ws.set_row(5, 48)

        # ── Data rows ──────────────────────────────────────────────────────
        row = 6  # 0-indexed; row 7 in spreadsheet
        totals = {k: 0.0 for k in [
            'hist_opening', 'hist_addition', 'hist_disposal', 'hist_closing',
            'dep_opening', 'dep_charge', 'dep_adjustment', 'dep_closing', 'wdv'
        ]}

        # Resolve category names
        cat_names = {}
        if lines_data:
            cats = self.env['account.asset.category'].browse(
                [r['category_id'] for r in lines_data])
            cat_names = {c.id: c.name for c in cats}

        for r in lines_data:
            ws.set_row(row, 16)
            ws.write(row, 0, cat_names.get(r['category_id'], ''), fmt_label)
            ws.write(row, 1, r['hist_opening'],  fmt_num)
            ws.write(row, 2, r['hist_addition'], fmt_num)
            ws.write(row, 3, r['hist_disposal'], fmt_num)
            ws.write(row, 4, r['hist_closing'],  fmt_num)
            ws.write(row, 5, r['dep_rate'],      fmt_rate)
            ws.write(row, 6, r['dep_opening'],    fmt_num)
            ws.write(row, 7, r['dep_charge'],     fmt_num)
            ws.write(row, 8, r['dep_adjustment'], fmt_num)
            ws.write(row, 9, r['dep_closing'],    fmt_num)
            ws.write(row, 10, r['wdv'],           fmt_num)
            for k in totals:
                totals[k] += r[k]
            row += 1

        # ── Totals row ─────────────────────────────────────────────────────
        ws.set_row(row, 18)
        ws.write(row, 0, 'W.D.V. {} Total'.format(
            date_to.strftime('%d %b %Y') if hasattr(date_to, 'strftime') else str(date_to)),
            fmt_total_label)
        ws.write(row, 1, totals['hist_opening'],  fmt_total_num)
        ws.write(row, 2, totals['hist_addition'], fmt_total_num)
        ws.write(row, 3, totals['hist_disposal'], fmt_total_num)
        ws.write(row, 4, totals['hist_closing'],  fmt_total_num)
        ws.write(row, 5, '',                      fmt_total_label)
        ws.write(row, 6, totals['dep_opening'],    fmt_total_num)
        ws.write(row, 7, totals['dep_charge'],     fmt_total_num)
        ws.write(row, 8, totals['dep_adjustment'], fmt_total_num)
        ws.write(row, 9, totals['dep_closing'],    fmt_total_num)
        ws.write(row, 10, totals['wdv'],           fmt_total_num2)

        workbook.close()
        xls_data = base64.b64encode(output.getvalue())
        filename = 'Fixed_Assets_Schedule_{}.xlsx'.format(
            date_to.strftime('%Y%m%d') if hasattr(date_to, 'strftime') else str(date_to))

        self.write({'xls_file': xls_data, 'xls_filename': filename})

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=cs.asset.report.wizard'
                   '&id={}&field=xls_file'
                   '&filename_field=xls_filename'
                   '&download=true'.format(self.id),
            'target': 'self',
        }
