# -*- coding: utf-8 -*-
import base64
import io
from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class DslHallCancelFailedRow(models.Model):
    _name = "dsl.hall.cancel.failed.row"
    _description = "Hall Allocation Cancel Failed Import Row"
    _order = "id asc"

    row_number = fields.Integer(string="Row #", index=True)
    student_id_str = fields.Char(string="Student ID", index=True)
    registration_no = fields.Char(string="Student Registartion No.", index=True)
    semester_type = fields.Char(string="Semester Type")
    semester = fields.Char(string="Semester")
    semester_year = fields.Char(string="Semester Year")
    from_date = fields.Char(string="From Date")
    to_date = fields.Char(string="To Date")
    hall = fields.Char(string="Hall")
    level = fields.Char(string="Level")
    room = fields.Char(string="Room")
    state_val = fields.Char(string="State")
    cancel_reason = fields.Char(string="Cancel Reason")
    cancel_date = fields.Char(string="Cancellation Date")
    error_message = fields.Text(string="Error Description")
    file_name = fields.Char(string="Source File Name")

    @api.depends("row_number", "student_id_str", "registration_no")
    def _compute_display_name(self):
        for rec in self:
            ident = rec.student_id_str or rec.registration_no or _("N/A")
            rec.display_name = f"Row {rec.row_number or 0} ({ident})"

    def _get_export_headers_and_rows(self, records):
        """Returns header list and row data for Excel/CSV export."""
        headers = [
            "Row #",
            "Student ID",
            "Student Registartion No.",
            "Semester Type",
            "Semester",
            "Semester Year",
            "From Date",
            "To Date",
            "Hall",
            "Level",
            "Room",
            "State",
            "Cancel Reason",
            "Cancellation Date",
            "Error Description",
        ]
        rows = []
        for rec in records:
            rows.append([
                rec.row_number or 0,
                rec.student_id_str or "",
                rec.registration_no or "",
                rec.semester_type or "",
                rec.semester or "",
                rec.semester_year or "",
                rec.from_date or "",
                rec.to_date or "",
                rec.hall or "",
                rec.level or "",
                rec.room or "",
                rec.state_val or "",
                rec.cancel_reason or "",
                rec.cancel_date or "",
                rec.error_message or "",
            ])
        return headers, rows

    def action_export_excel(self):
        """Exports selected failed rows (or all failed rows if none selected) to an Excel (.xlsx) file."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to export Excel files."))

        records = self if self else self.search([], order="id asc")
        if not records:
            raise UserError(_("No failed rows available to export."))

        headers, data_rows = self._get_export_headers_and_rows(records)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Hall Cancel Failed Rows"
        ws.views.sheetView[0].showGridLines = True

        header_fill = PatternFill(start_color="00E5FF", end_color="00E5FF", fill_type="solid")
        error_header_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
        header_font = Font(name="Arial", size=11, bold=True, color="000000")
        data_font = Font(name="Arial", size=10, color="000000")
        error_font = Font(name="Arial", size=10, color="B91C1C")
        thin_border = Border(
            left=Side(style="thin", color="CCCCCC"),
            right=Side(style="thin", color="CCCCCC"),
            top=Side(style="thin", color="CCCCCC"),
            bottom=Side(style="thin", color="CCCCCC"),
        )

        # Write header row
        ws.append(headers)
        ws.row_dimensions[1].height = 28
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = error_header_fill if col_idx in (1, len(headers)) else header_fill
            cell.font = header_font
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        # Write data rows
        for row_data in data_rows:
            ws.append(row_data)
            row_idx = ws.max_row
            ws.row_dimensions[row_idx].height = 22
            for col_idx in range(1, len(row_data) + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = error_font if col_idx == len(row_data) else data_font
                cell.border = thin_border
                cell.alignment = Alignment(
                    horizontal="center" if col_idx == 1 else "left",
                    vertical="center",
                )

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 60)

        fp = io.BytesIO()
        wb.save(fp)
        fp.seek(0)
        file_data = base64.b64encode(fp.read())
        fp.close()

        attachment = self.env["ir.attachment"].create({
            "name": "hall_cancel_failed_rows.xlsx",
            "type": "binary",
            "datas": file_data,
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }


