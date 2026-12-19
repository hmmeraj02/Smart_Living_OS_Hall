# -*- coding: utf-8 -*-
import io
import json
from datetime import datetime, date

from odoo import http, _
from odoo.http import request, content_disposition

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class DslAccountPaymentReportController(http.Controller):

    @http.route("/dsl_account_payment_report/export_xlsx", type="http", auth="user")
    def export_payment_report_xlsx(self, from_date=None, to_date=None, report_type="customer", **kwargs):
        """Generates and downloads an Excel (.xlsx) statement matching Image 2."""
        if not OPENPYXL_AVAILABLE:
            return request.not_found("openpyxl is not installed on the system.")

        report_model = request.env["dsl.account.payment.report.wizard"]
        data = report_model.get_report_data(
            from_date=from_date,
            to_date=to_date,
            payment_report_type=report_type,
            company_id=request.env.company.id,
        )

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Payment Statement"

        # Styles
        title_font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        sub_font = Font(name="Calibri", size=11, bold=True, color="475569")
        header_font = Font(name="Calibri", size=10, bold=True, color="000000")
        total_font = Font(name="Calibri", size=10, bold=True, color="000000")
        regular_font = Font(name="Calibri", size=10, color="000000")

        header_fill = PatternFill(start_color="CDCDCD", end_color="CDCDCD", fill_type="solid")
        summary_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")

        thin_side = Side(style="thin", color="D1D5DB")
        double_side = Side(style="double", color="1E293B")
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        total_border = Border(top=thin_side, bottom=double_side, left=thin_side, right=thin_side)

        align_center = Alignment(horizontal="center", vertical="center")
        align_left = Alignment(horizontal="left", vertical="center")
        align_right = Alignment(horizontal="right", vertical="center")

        num_fmt = "#,##0.00"

        # Title Rows
        ws.merge_cells("A1:G1")
        cell_title = ws["A1"]
        cell_title.value = f"{request.env.company.name} — {data['statement_title']}"
        cell_title.font = title_font
        cell_title.alignment = align_center

        ws.merge_cells("A2:G2")
        cell_sub = ws["A2"]
        cell_sub.value = f"{data['from_date']} To {data['to_date']}"
        cell_sub.font = sub_font
        cell_sub.alignment = align_center

        # Headers (Row 4)
        headers = [
            "DATE",
            data["inv_column_label"],
            "PARTNER NAME",
            "CASH",
            "BANK",
            data["inv_amount_label"],
            "DUE",
        ]
        start_row = 4
        for col_idx, header in enumerate(headers, start=1):
            c = ws.cell(row=start_row, column=col_idx, value=header)
            c.font = header_font
            c.fill = header_fill
            c.border = cell_border
            c.alignment = align_right if col_idx >= 4 else (align_center if col_idx == 1 else align_left)

        # Data Rows: head summary first, invoice/payment details underneath.
        current_row = start_row + 1
        for group in data.get("grouped_lines", []):
            ws.cell(row=current_row, column=1, value="HEAD").alignment = align_center
            ws.cell(row=current_row, column=2, value=group["head_name"]).alignment = align_left
            ws.cell(row=current_row, column=3, value=f"{group.get('head_source', '')} ({group.get('line_count', 0)} details)").alignment = align_left

            c_cash = ws.cell(row=current_row, column=4, value=group["cash"])
            c_cash.number_format = num_fmt
            c_cash.alignment = align_right

            c_bank = ws.cell(row=current_row, column=5, value=group["bank"])
            c_bank.number_format = num_fmt
            c_bank.alignment = align_right

            c_inv = ws.cell(row=current_row, column=6, value=group["inv_amount"])
            c_inv.number_format = num_fmt
            c_inv.alignment = align_right

            c_due = ws.cell(row=current_row, column=7, value=group["due"])
            c_due.number_format = num_fmt
            c_due.alignment = align_right

            for c_i in range(1, 8):
                cell = ws.cell(row=current_row, column=c_i)
                cell.font = total_font
                cell.fill = summary_fill
                cell.border = cell_border

            current_row += 1
            for line in group.get("details", []):
                ws.cell(row=current_row, column=1, value=line["date"]).alignment = align_center
                ws.cell(row=current_row, column=2, value=line["communication"]).alignment = align_left
                ws.cell(row=current_row, column=3, value=line["partner_name"]).alignment = align_left

                c_cash = ws.cell(row=current_row, column=4, value=line["cash"])
                c_cash.number_format = num_fmt
                c_cash.alignment = align_right

                c_bank = ws.cell(row=current_row, column=5, value=line["bank"])
                c_bank.number_format = num_fmt
                c_bank.alignment = align_right

                c_inv = ws.cell(row=current_row, column=6, value=line["inv_amount"])
                c_inv.number_format = num_fmt
                c_inv.alignment = align_right

                c_due = ws.cell(row=current_row, column=7, value=line["due"])
                c_due.number_format = num_fmt
                c_due.alignment = align_right

                for c_i in range(1, 8):
                    cell = ws.cell(row=current_row, column=c_i)
                    cell.font = regular_font
                    cell.border = cell_border

                current_row += 1

        # Totals Row
        ws.cell(row=current_row, column=1, value="Total").alignment = align_left
        ws.cell(row=current_row, column=2, value="")
        ws.cell(row=current_row, column=3, value="")

        c_tot_cash = ws.cell(row=current_row, column=4, value=data["totals"]["cash"])
        c_tot_cash.number_format = num_fmt
        c_tot_cash.alignment = align_right

        c_tot_bank = ws.cell(row=current_row, column=5, value=data["totals"]["bank"])
        c_tot_bank.number_format = num_fmt
        c_tot_bank.alignment = align_right

        c_tot_inv = ws.cell(row=current_row, column=6, value=data["totals"]["inv_amount"])
        c_tot_inv.number_format = num_fmt
        c_tot_inv.alignment = align_right

        c_tot_due = ws.cell(row=current_row, column=7, value=data["totals"]["due"])
        c_tot_due.number_format = num_fmt
        c_tot_due.alignment = align_right

        for c_i in range(1, 8):
            cell = ws.cell(row=current_row, column=c_i)
            cell.font = total_font
            cell.border = total_border

        # Bottom-Right Summary Box (matching 2.png)
        current_row += 3
        summary_items = [
            (data["summary_inv_label"], data["totals"]["inv_amount"]),
            (data["summary_rec_label"], data["totals"]["rec_amount"]),
            ("Total Due Amount", data["totals"]["due"]),
        ]

        for s_lbl, s_val in summary_items:
            ws.merge_cells(start_row=current_row, start_column=5, end_row=current_row, end_column=6)
            c_lbl = ws.cell(row=current_row, column=5, value=s_lbl)
            c_lbl.font = total_font
            c_lbl.alignment = align_left
            c_lbl.fill = summary_fill
            c_lbl.border = cell_border

            # ensure border on merged cell
            ws.cell(row=current_row, column=6).border = cell_border

            c_val = ws.cell(row=current_row, column=7, value=s_val)
            c_val.font = total_font
            c_val.number_format = num_fmt
            c_val.alignment = align_right
            c_val.fill = summary_fill
            c_val.border = cell_border

            current_row += 1

        # Column widths
        widths = [14, 38, 30, 16, 16, 16, 16]
        for idx, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        file_content = output.read()

        filename = f"Payment_Report_{data['raw_from_date']}_to_{data['raw_to_date']}.xlsx"
        return request.make_response(
            file_content,
            headers=[
                ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Content-Disposition", content_disposition(filename)),
            ],
        )

    @http.route("/dsl_account_payment_report/export_pdf", type="http", auth="user")
    def export_payment_report_pdf(self, from_date=None, to_date=None, report_type="customer", **kwargs):
        """Generates and downloads the PDF statement matching Image 2."""
        report_model = request.env["dsl.account.payment.report.wizard"]
        data = report_model.get_report_data(
            from_date=from_date,
            to_date=to_date,
            payment_report_type=report_type,
            company_id=request.env.company.id,
        )

        pdf_content, _ = request.env["ir.actions.report"]._render_qweb_pdf(
            "dsl_account_payment_report.action_report_payment_statement",
            res_ids=[],
            data={"report_data": data},
        )

        filename = f"Payment_Statement_{data['raw_from_date']}_to_{data['raw_to_date']}.pdf"
        return request.make_response(
            pdf_content,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", content_disposition(filename)),
            ],
        )
