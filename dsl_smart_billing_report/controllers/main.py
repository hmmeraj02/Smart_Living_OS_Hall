# -*- coding: utf-8 -*-
import io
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


class DslSmartBillingReportController(http.Controller):

    @http.route("/dsl_smart_billing_report/export_pdf", type="http", auth="user")
    def export_collection_report_pdf(
        self,
        report_mode="daily",
        start_date=None,
        end_date=None,
        hall_ids=None,
        level_ids=None,
        journal_ids=None,
        journal_id=None,
        user_ids=None,
        payment_type="all",
        search_query=None,
        **kwargs
    ):
        """Generates and downloads a Portrait PDF statement with filter summary, tables, and 3 signature blocks."""
        wizard_model = request.env["dsl.smart.billing.report.wizard"]
        data = wizard_model.get_report_data(
            report_mode=report_mode,
            start_date=start_date,
            end_date=end_date,
            hall_ids=hall_ids,
            level_ids=level_ids,
            journal_ids=journal_ids or journal_id,
            user_ids=user_ids,
            payment_type=payment_type,
            company_id=request.env.company.id,
            search_query=search_query,
        )

        report_action = request.env.ref("dsl_smart_billing_report.action_report_smart_billing_collection")
        pdf_content, _ = report_action.sudo()._render_qweb_pdf(
            report_action.id,
            res_ids=[],
            data={"report_data": data},
        )

        filename_prefix = "Daily_Collection_Report" if report_mode == "daily" else "Monthly_Collection_Report"
        date_str = f"_{data['start_date']}_to_{data['end_date']}" if (data.get('start_date') and data.get('end_date')) else "_All"
        filename = f"{filename_prefix}{date_str}.pdf"

        pdfhttpheaders = [
            ("Content-Type", "application/pdf"),
            ("Content-Length", len(pdf_content)),
            ("Content-Disposition", content_disposition(filename)),
        ]
        return request.make_response(pdf_content, headers=pdfhttpheaders)

    @http.route("/dsl_smart_billing_report/export_xlsx", type="http", auth="user")
    def export_collection_report_xlsx(
        self,
        report_mode="daily",
        start_date=None,
        end_date=None,
        hall_ids=None,
        level_ids=None,
        journal_ids=None,
        journal_id=None,
        user_ids=None,
        payment_type="all",
        search_query=None,
        **kwargs
    ):
        """Generates and downloads an Excel (.xlsx) statement matching the report specifications."""
        if not OPENPYXL_AVAILABLE:
            return request.not_found("openpyxl is not installed on the system.")

        wizard_model = request.env["dsl.smart.billing.report.wizard"]
        data = wizard_model.get_report_data(
            report_mode=report_mode,
            start_date=start_date,
            end_date=end_date,
            hall_ids=hall_ids,
            level_ids=level_ids,
            journal_ids=journal_ids or journal_id,
            user_ids=user_ids,
            payment_type=payment_type,
            company_id=request.env.company.id,
            search_query=search_query,
        )

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Collection Report"
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.paperSize = ws.PAPERSIZE_A4

        # Typography and styles
        title_font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        sub_font = Font(name="Calibri", size=11, bold=True, color="475569")
        filter_label_font = Font(name="Calibri", size=9, bold=True, color="334155")
        filter_val_font = Font(name="Calibri", size=9, color="0F172A")
        header_font = Font(name="Calibri", size=10, bold=True, color="000000")
        total_font = Font(name="Calibri", size=10, bold=True, color="000000")
        regular_font = Font(name="Calibri", size=10, color="000000")

        header_fill = PatternFill(start_color="CDCDCD", end_color="CDCDCD", fill_type="solid")
        summary_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        filter_box_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

        thin_side = Side(style="thin", color="CBD5E1")
        dark_side = Side(style="thin", color="000000")
        double_side = Side(style="double", color="000000")

        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        dark_border = Border(left=dark_side, right=dark_side, top=dark_side, bottom=dark_side)
        total_border = Border(top=thin_side, bottom=double_side, left=thin_side, right=thin_side)

        align_center = Alignment(horizontal="center", vertical="center")
        align_left = Alignment(horizontal="left", vertical="center")
        align_right = Alignment(horizontal="right", vertical="center")

        num_fmt = "#,##0.00"

        # Determine column count
        if report_mode == "daily":
            col_count = 10
            headers = [
                "SL NO", "DATE", "STUDENT ID", "NAME", "INVOICE NO",
                "PAYMENT MODE", "REG. AMOUNT", "RENT AMOUNT", "OTHER AMOUNT", "TOTAL"
            ]
        else:
            col_count = 6
            headers = ["SL NO", "DATE", "REG. AMOUNT", "RENT AMOUNT", "OTHER AMOUNT", "TOTAL"]

        end_col_letter = get_column_letter(col_count)

        # 1. Title Rows
        ws.merge_cells(f"A1:{end_col_letter}1")
        cell_title = ws["A1"]
        cell_title.value = f"{data['company_name']} — {data['title']}"
        cell_title.font = title_font
        cell_title.alignment = align_center

        ws.merge_cells(f"A2:{end_col_letter}2")
        cell_sub = ws["A2"]
        cell_sub.value = f"Period: {data['start_date']} To {data['end_date']}"
        cell_sub.font = sub_font
        cell_sub.alignment = align_center

        # 2. Filter Summary Block
        ws.cell(row=4, column=1, value="FILTER SUMMARY").font = filter_label_font
        ws.cell(row=5, column=1, value=f"Halls: {data['filters']['halls']}  |  Levels: {data['filters']['levels']}").font = filter_val_font
        ws.cell(row=6, column=1, value=f"Journal: {data['filters']['journal']}  |  Collected By: {data['filters']['users']}  |  Payment Type: {data['filters']['payment_type']}").font = filter_val_font

        # 3. Main Headers (Row 8)
        header_row = 8
        for col_idx, header in enumerate(headers, start=1):
            c = ws.cell(row=header_row, column=col_idx, value=header)
            c.font = header_font
            c.fill = header_fill
            c.border = dark_border
            if report_mode == "daily":
                c.alignment = align_right if col_idx >= 7 else (align_center if col_idx in (1, 2) else align_left)
            else:
                c.alignment = align_right if col_idx >= 3 else align_center

        # 4. Data Rows
        current_row = header_row + 1
        for row in data["lines"]:
            if report_mode == "daily":
                ws.cell(row=current_row, column=1, value=row["sl_no"]).alignment = align_center
                ws.cell(row=current_row, column=2, value=row["date"]).alignment = align_center
                ws.cell(row=current_row, column=3, value=row["student_id"]).alignment = align_center
                ws.cell(row=current_row, column=4, value=row["name"]).alignment = align_left
                ws.cell(row=current_row, column=5, value=row["invoice_no"]).alignment = align_left
                ws.cell(row=current_row, column=6, value=row["payment_mode"]).alignment = align_left

                c_reg = ws.cell(row=current_row, column=7, value=row["reg_amount"])
                c_reg.number_format = num_fmt
                c_reg.alignment = align_right

                c_rent = ws.cell(row=current_row, column=8, value=row["rent_amount"])
                c_rent.number_format = num_fmt
                c_rent.alignment = align_right

                c_other = ws.cell(row=current_row, column=9, value=row["other_amount"])
                c_other.number_format = num_fmt
                c_other.alignment = align_right

                c_tot = ws.cell(row=current_row, column=10, value=row["total"])
                c_tot.number_format = num_fmt
                c_tot.alignment = align_right
            else:
                ws.cell(row=current_row, column=1, value=row["sl_no"]).alignment = align_center
                ws.cell(row=current_row, column=2, value=row["date"]).alignment = align_center

                c_reg = ws.cell(row=current_row, column=3, value=row["reg_amount"])
                c_reg.number_format = num_fmt
                c_reg.alignment = align_right

                c_rent = ws.cell(row=current_row, column=4, value=row["rent_amount"])
                c_rent.number_format = num_fmt
                c_rent.alignment = align_right

                c_other = ws.cell(row=current_row, column=5, value=row["other_amount"])
                c_other.number_format = num_fmt
                c_other.alignment = align_right

                c_tot = ws.cell(row=current_row, column=6, value=row["total"])
                c_tot.number_format = num_fmt
                c_tot.alignment = align_right

            for col_idx in range(1, col_count + 1):
                ws.cell(row=current_row, column=col_idx).border = cell_border
                ws.cell(row=current_row, column=col_idx).font = regular_font

            current_row += 1

        # 5. Table Total Row
        if data["lines"]:
            if report_mode == "daily":
                ws.cell(row=current_row, column=1, value="Total").font = total_font
                for col_idx in range(1, 7):
                    ws.cell(row=current_row, column=col_idx).border = total_border
                    ws.cell(row=current_row, column=col_idx).font = total_font

                for idx, key in enumerate(["total_reg", "total_rent", "total_other", "grand_total"], start=7):
                    c = ws.cell(row=current_row, column=idx, value=data["totals"][key])
                    c.font = total_font
                    c.number_format = num_fmt
                    c.alignment = align_right
                    c.border = total_border
            else:
                ws.cell(row=current_row, column=1, value="Total").font = total_font
                ws.cell(row=current_row, column=2, value="").border = total_border
                ws.cell(row=current_row, column=1).border = total_border

                for idx, key in enumerate(["total_reg", "total_rent", "total_other", "grand_total"], start=3):
                    c = ws.cell(row=current_row, column=idx, value=data["totals"][key])
                    c.font = total_font
                    c.number_format = num_fmt
                    c.alignment = align_right
                    c.border = total_border

            current_row += 2

        # 6. Bottom Summary Box (Total Reg Fee, Total Rent Fee, Total Other Fee, Grand Total)
        sum_start_col = max(col_count - 3, 1)
        summary_rows = [
            ("Total Registration Fee", data["totals"]["total_reg"]),
            ("Total Rent Fee", data["totals"]["total_rent"]),
            ("Total Other Fee", data["totals"]["total_other"]),
            ("Grand Total Collection", data["totals"]["grand_total"]),
        ]

        for s_title, s_val in summary_rows:
            ws.merge_cells(
                start_row=current_row,
                start_column=sum_start_col,
                end_row=current_row,
                end_column=col_count - 1
            )
            c_label = ws.cell(row=current_row, column=sum_start_col, value=s_title)
            c_label.font = total_font
            c_label.fill = summary_fill
            c_label.border = dark_border
            c_label.alignment = align_left

            c_amt = ws.cell(row=current_row, column=col_count, value=s_val)
            c_amt.font = total_font
            c_amt.fill = summary_fill
            c_amt.border = dark_border
            c_amt.alignment = align_right
            c_amt.number_format = num_fmt
            current_row += 1

        # 7. Signatures at bottom (Prepared By, Checked By, Director/Head/Principal)
        current_row += 4
        sig_col_1 = 1
        sig_col_2 = max(col_count // 2, 2)
        sig_col_3 = col_count - 1

        ws.cell(row=current_row, column=sig_col_1, value="_________________________").alignment = align_center
        ws.cell(row=current_row, column=sig_col_2, value="_________________________").alignment = align_center
        ws.cell(row=current_row, column=sig_col_3, value="_________________________").alignment = align_center

        ws.cell(row=current_row + 1, column=sig_col_1, value="PREPARED BY").font = total_font
        ws.cell(row=current_row + 1, column=sig_col_1).alignment = align_center

        ws.cell(row=current_row + 1, column=sig_col_2, value="CHECKED BY").font = total_font
        ws.cell(row=current_row + 1, column=sig_col_2).alignment = align_center

        ws.cell(row=current_row + 1, column=sig_col_3, value="DIRECTOR / HEAD").font = total_font
        ws.cell(row=current_row + 1, column=sig_col_3).alignment = align_center

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val_str = str(cell.value or "")
                if len(val_str) > max_len and not cell.coordinate in ws.merged_cells:
                    max_len = len(val_str)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

        stream = io.BytesIO()
        wb.save(stream)
        stream.seek(0)

        filename_prefix = "Daily_Collection_Report" if report_mode == "daily" else "Monthly_Collection_Report"
        filename = f"{filename_prefix}_{data['start_date']}_to_{data['end_date']}.xlsx"

        return request.make_response(
            stream.getvalue(),
            headers=[
                ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Content-Disposition", content_disposition(filename)),
            ],
        )

    @http.route("/dsl_smart_billing_report/export_due_pdf", type="http", auth="user")
    def export_due_report_pdf(
        self,
        start_date=None,
        end_date=None,
        hall_ids=None,
        student_ids=None,
        semester_id=None,
        semester_year=None,
        due_report_type="dues",
        search_query=None,
        **kwargs
    ):
        """Generates and downloads a landscape PDF statement matching Picture 1 & Picture 2."""
        wizard_model = request.env["dsl.smart.billing.report.wizard"]
        data = wizard_model.get_due_report_data(
            start_date=start_date,
            end_date=end_date,
            hall_ids=hall_ids,
            student_ids=student_ids,
            semester_id=semester_id,
            semester_year=semester_year,
            due_report_type=due_report_type,
            company_id=request.env.company.id,
            search_query=search_query,
        )

        report_action = request.env.ref("dsl_smart_billing_report.action_report_smart_billing_due")
        pdf_content, _ = report_action.sudo()._render_qweb_pdf(
            report_action.id,
            res_ids=[],
            data={"report_data": data},
        )

        date_str = f"_{data['start_date']}_to_{data['end_date']}" if (data.get('start_date') and data.get('end_date')) else "_All"
        filename = f"Student_Ledger_Due_Report{date_str}.pdf"

        pdfhttpheaders = [
            ("Content-Type", "application/pdf"),
            ("Content-Length", len(pdf_content)),
            ("Content-Disposition", content_disposition(filename)),
        ]
        return request.make_response(pdf_content, headers=pdfhttpheaders)

    @http.route("/dsl_smart_billing_report/export_due_xlsx", type="http", auth="user")
    def export_due_report_xlsx(
        self,
        start_date=None,
        end_date=None,
        hall_ids=None,
        student_ids=None,
        semester_id=None,
        semester_year=None,
        due_report_type="dues",
        search_query=None,
        **kwargs
    ):
        """Generates and downloads an Excel statement for Due Report / Student Ledger."""
        if not OPENPYXL_AVAILABLE:
            return request.not_found("openpyxl is not installed on the system.")

        wizard_model = request.env["dsl.smart.billing.report.wizard"]
        data = wizard_model.get_due_report_data(
            start_date=start_date,
            end_date=end_date,
            hall_ids=hall_ids,
            student_ids=student_ids,
            semester_id=semester_id,
            semester_year=semester_year,
            due_report_type=due_report_type,
            company_id=request.env.company.id,
            search_query=search_query,
        )

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Student Ledger"

        # Fonts & Styles
        title_font = Font(name="Calibri", size=15, bold=True, color="00509D")
        sub_font = Font(name="Calibri", size=12, bold=True, color="00509D")
        period_font = Font(name="Calibri", size=10, italic=True, color="475569")
        header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="00509D", end_color="00509D", fill_type="solid")
        
        data_font = Font(name="Calibri", size=10)
        debit_font = Font(name="Calibri", size=10, bold=True, color="D90429")
        credit_font = Font(name="Calibri", size=10, bold=True, color="16A34A")
        total_font = Font(name="Calibri", size=10, bold=True, color="000000")

        align_center = Alignment(horizontal="center", vertical="center")
        align_left = Alignment(horizontal="left", vertical="center")
        align_right = Alignment(horizontal="right", vertical="center")

        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )
        total_border = Border(
            top=Side(style="medium", color="000000"),
            bottom=Side(style="double", color="000000"),
        )

        num_fmt = "#,##0.00"

        # Header titles
        ws.merge_cells("A1:I1")
        ws.cell(row=1, column=1, value="Student Ledger").font = title_font
        ws.cell(row=1, column=1).alignment = align_center

        ws.merge_cells("A2:I2")
        ws.cell(row=2, column=1, value=data.get("subtitle", "All Students")).font = sub_font
        ws.cell(row=2, column=1).alignment = align_center

        period_text = f"From: {data.get('start_date')} Till: {data.get('end_date')}" if (data.get('start_date') and data.get('end_date')) else "All Transactions / All Dates"
        ws.merge_cells("A3:I3")
        ws.cell(row=3, column=1, value=period_text).font = period_font
        ws.cell(row=3, column=1).alignment = align_center

        # Columns
        headers = ["SL NO", "STUDENT ID", "REGISTRATION NO.", "STUDENT", "HALL / LEVEL / ROOM", "DEBIT", "CREDIT", "BALANCE", "DR/CR"]
        header_row = 5
        for col_idx, h_text in enumerate(headers, start=1):
            cell = ws.cell(row=header_row, column=col_idx, value=h_text)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = align_center
        current_row = 6
        for line in data.get("lines", []):
            ws.cell(row=current_row, column=1, value=line.get("sl_no")).alignment = align_center

            c_sid = ws.cell(row=current_row, column=2, value=str(line.get("student_id_string") or ""))
            c_sid.number_format = "@"
            c_sid.alignment = align_center

            c_reg_no = ws.cell(row=current_row, column=3, value=str(line.get("reg_no") or ""))
            c_reg_no.number_format = "@"
            c_reg_no.alignment = align_center

            ws.cell(row=current_row, column=4, value=line.get("student_name", "")).alignment = align_left
            ws.cell(row=current_row, column=5, value=line.get("hall_info", "")).alignment = align_left
            
            c_deb = ws.cell(row=current_row, column=6, value=line.get("debit", 0.0))
            c_deb.font = debit_font
            c_deb.number_format = num_fmt
            c_deb.alignment = align_right

            c_crd = ws.cell(row=current_row, column=7, value=line.get("credit", 0.0))
            c_crd.font = credit_font
            c_crd.number_format = num_fmt
            c_crd.alignment = align_right

            c_bal = ws.cell(row=current_row, column=8, value=line.get("balance", 0.0))
            c_bal.font = data_font
            c_bal.number_format = num_fmt
            c_bal.alignment = align_right

            ws.cell(row=current_row, column=9, value=line.get("dr_cr", "")).alignment = align_center

            for c in range(1, 10):
                ws.cell(row=current_row, column=c).border = thin_border
            current_row += 1

        # Totals Row
        ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=5)
        ws.cell(row=current_row, column=1, value="Total:").font = total_font
        ws.cell(row=current_row, column=1).alignment = align_center

        t_deb = ws.cell(row=current_row, column=6, value=data.get("totals", {}).get("total_debit", 0.0))
        t_deb.font = debit_font
        t_deb.number_format = num_fmt
        t_deb.alignment = align_right

        t_crd = ws.cell(row=current_row, column=7, value=data.get("totals", {}).get("total_credit", 0.0))
        t_crd.font = credit_font
        t_crd.number_format = num_fmt
        t_crd.alignment = align_right

        t_bal = ws.cell(row=current_row, column=8, value=data.get("totals", {}).get("total_balance", 0.0))
        t_bal.font = total_font
        t_bal.number_format = num_fmt
        t_bal.alignment = align_right

        t_drcr = ws.cell(row=current_row, column=9, value=data.get("totals", {}).get("total_balance_dr_cr", "Dr"))
        t_drcr.font = total_font
        t_drcr.alignment = align_center

        for c in range(1, 10):
            ws.cell(row=current_row, column=c).border = total_border

        # Summary Box
        current_row += 3
        totals_data = data.get("totals", {})
        
        ws.merge_cells(start_row=current_row, start_column=6, end_row=current_row, end_column=8)
        ws.cell(row=current_row, column=6, value="Total Transactional Students").font = total_font
        ws.cell(row=current_row, column=6).alignment = align_left
        ws.cell(row=current_row, column=9, value=totals_data.get("total_transactional_students", 0)).font = total_font
        ws.cell(row=current_row, column=9).alignment = align_right

        current_row += 1
        ws.merge_cells(start_row=current_row, start_column=6, end_row=current_row, end_column=8)
        ws.cell(row=current_row, column=6, value="Total Invoice (Debit)").font = total_font
        ws.cell(row=current_row, column=6).alignment = align_left
        ws.cell(row=current_row, column=9, value=f"{totals_data.get('total_debit', 0.0):,.2f} Dr").font = total_font
        ws.cell(row=current_row, column=9).alignment = align_right

        current_row += 1
        ws.merge_cells(start_row=current_row, start_column=6, end_row=current_row, end_column=8)
        ws.cell(row=current_row, column=6, value="Total Paid (Credit)").font = total_font
        ws.cell(row=current_row, column=6).alignment = align_left
        ws.cell(row=current_row, column=9, value=f"{totals_data.get('total_credit', 0.0):,.2f} Cr").font = total_font
        ws.cell(row=current_row, column=9).alignment = align_right

        current_row += 1
        ws.merge_cells(start_row=current_row, start_column=6, end_row=current_row, end_column=8)
        ws.cell(row=current_row, column=6, value="Total Active Dues (Balance)").font = total_font
        ws.cell(row=current_row, column=6).alignment = align_left
        bal_val = abs(totals_data.get('total_active_dues', 0.0))
        ws.cell(row=current_row, column=9, value=f"{bal_val:,.2f} Dr").font = total_font
        ws.cell(row=current_row, column=9).alignment = align_right

        current_row += 1
        ws.merge_cells(start_row=current_row, start_column=6, end_row=current_row, end_column=8)
        ws.cell(row=current_row, column=6, value="Total Advance").font = total_font
        ws.cell(row=current_row, column=6).alignment = align_left
        adv_val = totals_data.get('total_advance', 0.0)
        ws.cell(row=current_row, column=9, value=f"{adv_val:,.2f} Cr").font = total_font
        ws.cell(row=current_row, column=9).alignment = align_right

        # Notes Box
        current_row += 2
        notes = data.get("notes", {})
        ws.cell(row=current_row, column=1, value="Note:").font = Font(bold=True)
        current_row += 1
        ws.cell(row=current_row, column=1, value=f"• Students with Multiple Invoices: {notes.get('multi_inv_students', 0)} Students (Total Invoices: {notes.get('total_multi_invoices', 0)})")
        current_row += 1
        ws.cell(row=current_row, column=1, value=f"• Students with Multiple Payments: {notes.get('multi_pay_students', 0)} Students (Total Payments: {notes.get('total_multi_payments', 0)})")
        current_row += 1
        ws.cell(row=current_row, column=1, value=f"• Students with Invoices (No Payment Received Yet): {notes.get('no_pay_students', 0)} Student(s)")

        # Signatures
        current_row += 4
        ws.cell(row=current_row, column=1, value="_________________________").alignment = align_center
        ws.cell(row=current_row, column=5, value="_________________________").alignment = align_center
        ws.cell(row=current_row, column=8, value="_________________________").alignment = align_center

        ws.cell(row=current_row + 1, column=1, value="PREPARED BY").font = total_font
        ws.cell(row=current_row + 1, column=1).alignment = align_center

        ws.cell(row=current_row + 1, column=5, value="CHECKED BY").font = total_font
        ws.cell(row=current_row + 1, column=5).alignment = align_center

        ws.cell(row=current_row + 1, column=8, value="DIRECTOR / HEAD").font = total_font
        ws.cell(row=current_row + 1, column=8).alignment = align_center

        # Auto column widths
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val_str = str(cell.value or "")
                if len(val_str) > max_len and not cell.coordinate in ws.merged_cells:
                    max_len = len(val_str)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

        stream = io.BytesIO()
        wb.save(stream)
        stream.seek(0)

        date_str = f"_{data['start_date']}_to_{data['end_date']}" if (data.get('start_date') and data.get('end_date')) else "_All"
        filename = f"Student_Ledger_Due_Report{date_str}.xlsx"
        return request.make_response(
            stream.getvalue(),
            headers=[
                ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Content-Disposition", content_disposition(filename)),
            ],
        )
