# -*- coding: utf-8 -*-
import io
import base64
from datetime import date
from dateutil.relativedelta import relativedelta

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class DslSlDiningDueReportWizard(models.TransientModel):
    _name = 'dsl.sl.dining.due.report.wizard'
    _description = 'Dining Due Report Wizard'

    # ── Filters ──
    from_date = fields.Date(
        string='From Date',
        required=True,
        default=lambda self: date.today().replace(day=1),
    )
    to_date = fields.Date(
        string='To Date',
        required=True,
        default=lambda self: date.today().replace(day=1) + relativedelta(months=1, days=-1),
    )
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
    )
    user_ids = fields.Many2many(
        'res.users',
        'dining_due_report_user_rel',
        'wizard_id',
        'user_id',
        string='Users',
        domain=[('share', '=', False)],
    )

    # ── Data ──
    def _get_report_data(self):
        """
        Returns a list of dicts, one per dining registration.
        Columns: sl, name, reg_no, dining_type, session,
                 payable, paid, due
        """
        Registration = self.env['dsl.sl.dining.registration']

        domain = [('state', '=', 'register')]
        if self.sl_type_id:
            domain += [('sl_type_id', '=', self.sl_type_id.id)]
        if self.user_ids:
            domain += [('user_id', 'in', self.user_ids.ids)]

        registrations = Registration.search(domain)
        rows = []

        for reg in registrations:
            # ── Session & dining type from registration lines ──
            sessions = reg.line_ids.mapped('session_id')
            session_names = ', '.join(sessions.mapped('name')) or '-'
            dining_types = list(filter(None, sessions.mapped('dining_type_id.name')))
            dining_type = ', '.join(dict.fromkeys(dining_types)) or '-'  # unique, ordered

            # ── Payable: orders in date range ──
            # o.date may be datetime.datetime or datetime.date — normalise to date
            orders_in_range = reg.dining_order_ids.filtered(
                lambda o: o.date and (
                    self.from_date
                    <= (o.date.date() if hasattr(o.date, 'date') else o.date)
                    <= self.to_date
                )
            )
            payable = sum(
                o.total_meal * (o.meal_cost + (o.menu_id.total_profit if o.menu_id else 0.0))
                for o in orders_in_range
            )

            # ── Paid: posted invoices in date range ──
            paid_invoices = reg.move_ids.filtered(
                lambda m: m.state == 'posted'
                and m.move_type in ('out_invoice', 'out_receipt')
                and m.invoice_date
                and self.from_date
                    <= (m.invoice_date.date() if hasattr(m.invoice_date, 'date') else m.invoice_date)
                    <= self.to_date
            )
            paid = sum(
                (inv.amount_total - inv.amount_residual)
                for inv in paid_invoices
            )

            due = payable - paid

            rows.append({
                'sl':          reg.building_id.name or '-',
                'name':        reg.user_id.name or '-',
                'reg_no':      reg.registration_no or '-',
                'dining_type': dining_type,
                'session':     session_names,
                'payable':     round(payable, 2),
                'paid':        round(paid, 2),
                'due':         round(due, 2),
            })

        # Sort by name
        rows.sort(key=lambda r: r['name'])
        return rows

    # ── PDF ──
    def action_print_pdf(self):
        return self.env.ref(
            'dsl_sl_dining_report.action_report_dining_due'
        ).report_action(self)

    # ── Excel ──
    def action_print_excel(self):
        try:
            import xlsxwriter
        except ImportError:
            raise UserError(_('xlsxwriter is not installed. Run: pip install xlsxwriter'))

        rows = self._get_report_data()
        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = wb.add_worksheet('Dining Due Report')

        # ── Formats ──
        title_fmt = wb.add_format({
            'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#1b4332', 'font_color': '#ffffff',
        })
        sub_fmt = wb.add_format({'italic': True, 'font_color': '#555555', 'font_size': 9})
        header_fmt = wb.add_format({
            'bold': True, 'bg_color': '#2d6a4f', 'font_color': '#ffffff',
            'border': 1, 'align': 'center', 'valign': 'vcenter', 'text_wrap': True,
        })
        cell_fmt = wb.add_format({'border': 1, 'align': 'left', 'valign': 'vcenter'})
        money_fmt = wb.add_format({
            'border': 1, 'num_format': '#,##0.00', 'align': 'right', 'valign': 'vcenter',
        })
        total_lbl_fmt = wb.add_format({
            'bold': True, 'border': 1, 'align': 'right', 'bg_color': '#d8f3dc',
        })
        total_fmt = wb.add_format({
            'bold': True, 'border': 1, 'num_format': '#,##0.00',
            'align': 'right', 'bg_color': '#d8f3dc',
        })

        # ── Column widths ──
        col_widths = [18, 28, 12, 16, 28, 16, 16, 16]
        for col, w in enumerate(col_widths):
            ws.set_column(col, col, w)

        # ── Title ──
        ws.set_row(0, 28)
        ws.merge_range('A1:H1', 'Dining Due Report', title_fmt)
        ws.merge_range('A2:H2',
            f'Period: {self.from_date}  →  {self.to_date}'
            + (f'   |   SL Type: {self.sl_type_id.name}' if self.sl_type_id else ''),
            sub_fmt,
        )

        # ── Headers ──
        headers = ['SL', 'Name', 'Reg No', 'Type', 'Session', 'Payable', 'Paid', 'Due']
        ws.set_row(3, 20)
        for col, h in enumerate(headers):
            ws.write(3, col, h, header_fmt)

        # ── Data rows ──
        for r, row in enumerate(rows, start=4):
            ws.write(r, 0, row['sl'],          cell_fmt)
            ws.write(r, 1, row['name'],         cell_fmt)
            ws.write(r, 2, row['reg_no'],       cell_fmt)
            ws.write(r, 3, row['dining_type'],  cell_fmt)
            ws.write(r, 4, row['session'],      cell_fmt)
            ws.write(r, 5, row['payable'],      money_fmt)
            ws.write(r, 6, row['paid'],         money_fmt)
            ws.write(r, 7, row['due'],          money_fmt)

        # ── Totals ──
        total_row = 4 + len(rows)
        ws.merge_range(total_row, 0, total_row, 4, 'Total', total_lbl_fmt)
        ws.write(total_row, 5, sum(r['payable'] for r in rows), total_fmt)
        ws.write(total_row, 6, sum(r['paid']    for r in rows), total_fmt)
        ws.write(total_row, 7, sum(r['due']     for r in rows), total_fmt)

        wb.close()
        output.seek(0)
        xlsx_data = base64.b64encode(output.read())

        filename = f'dining_due_report_{self.from_date}_to_{self.to_date}.xlsx'
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': xlsx_data,
            'mimetype': (
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            ),
            'res_model': self._name,
            'res_id': self.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }
