# -*- coding: utf-8 -*-
import base64
from datetime import date, datetime
import io
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class DslHallCancelImportWizardInherit(models.TransientModel):
    _inherit = "dsl.hall.cancel.import.wizard"

    saved_failed_count = fields.Integer(
        string="Total Saved Failed Rows",
        compute="_compute_saved_failed_count",
    )

    def _compute_saved_failed_count(self):
        total = self.env["dsl.hall.cancel.failed.row"].sudo().search_count([])
        for rec in self:
            rec.saved_failed_count = total

    def _format_raw_cell_value(self, val):
        """Formats raw Excel/CSV cell value into a clean string without losing original data."""
        if val is None or val is False:
            return ""
        if isinstance(val, datetime):
            if val.second:
                return val.strftime("%m/%d/%Y %H:%M:%S")
            return val.strftime("%m/%d/%Y %H:%M")
        if isinstance(val, date):
            return val.strftime("%m/%d/%Y")
        if isinstance(val, float) and val.is_integer():
            return str(int(val)).strip()
        return str(val).strip()

    def action_import(self):
        """Overrides action_import to persist all failed rows with all Excel columns into dsl.hall.cancel.failed.row."""
        res = super().action_import()
        try:
            self._save_failed_rows_to_table()
        except Exception as e:
            _logger.exception("Failed saving error rows to dsl.hall.cancel.failed.row: %s", e)
        return res

    def _save_failed_rows_to_table(self):
        """Extracts all 13 Excel columns + Row # + Error Description for failed rows and saves them persistently."""
        self.ensure_one()
        if not self.error_line_ids or not self.import_file:
            return

        file_bytes = base64.b64decode(self.import_file)
        file_name = (self.file_name or "").lower()

        is_excel = False
        if self.file_type == "excel" or (
            self.file_type == "auto" and (file_name.endswith(".xlsx") or file_name.endswith(".xls"))
        ):
            is_excel = True
        elif self.file_type == "csv" or (self.file_type == "auto" and file_name.endswith(".csv")):
            is_excel = False
        else:
            if OPENPYXL_AVAILABLE:
                try:
                    openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True)
                    is_excel = True
                except Exception:
                    is_excel = False

        rows = self._read_excel_rows(file_bytes) if is_excel else self._read_csv_rows(file_bytes)
        if not rows or len(rows) < 2:
            return

        header_row = rows[0]
        col_map = self._map_headers(header_row)

        failed_vals_list = []
        for err_line in self.error_line_ids:
            row_idx = err_line.row_number
            raw_row = rows[row_idx - 1] if (row_idx and 0 < row_idx - 1 < len(rows)) else []

            def get_cell(field_key):
                col_idx = col_map.get(field_key)
                if col_idx is not None and col_idx < len(raw_row):
                    return self._format_raw_cell_value(raw_row[col_idx])
                return ""

            failed_vals_list.append({
                "row_number": row_idx,
                "student_id_str": get_cell("student_id"),
                "registration_no": get_cell("registration_no"),
                "semester_type": get_cell("semester_type"),
                "semester": get_cell("semester"),
                "semester_year": get_cell("semester_year"),
                "from_date": get_cell("from_date"),
                "to_date": get_cell("to_date"),
                "hall": get_cell("hall"),
                "level": get_cell("level"),
                "room": get_cell("room"),
                "state_val": get_cell("state"),
                "cancel_reason": get_cell("cancel_reason"),
                "cancel_date": get_cell("cancel_date"),
                "error_message": err_line.error_message or "",
                "file_name": self.file_name or "",
            })

        if failed_vals_list:
            self.env["dsl.hall.cancel.failed.row"].sudo().create(failed_vals_list)

    def action_view_saved_failed_rows(self):
        """Opens the persistent Hall Cancel Failed Rows table."""
        return {
            "name": _("Hall Cancel Failed Rows"),
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.cancel.failed.row",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_export_saved_failed_rows_excel(self):
        """Exports all accumulated failed rows from dsl.hall.cancel.failed.row to Excel (.xlsx)."""
        return self.env["dsl.hall.cancel.failed.row"].sudo().action_export_excel()

