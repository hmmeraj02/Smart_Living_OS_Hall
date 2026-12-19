# -*- coding: utf-8 -*-
import base64
import io
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class DslHallFeeImportWizard(models.TransientModel):
    _name = "dsl.hall.fee.import.wizard"
    _description = "Hall Room Fee Import Wizard"

    # ── Upload fields ──────────────────────────────────────────────────────────
    import_file = fields.Binary(
        string="Excel File (.xlsx)",
        required=True,
        help="Upload an Excel file (.xlsx) with columns: "
             "Booking Type, Semester Type, Description, Amount, Is Publish",
    )
    file_name = fields.Char(string="File Name")

    # ── Options ────────────────────────────────────────────────────────────────
    update_existing = fields.Boolean(
        string="Update Existing Rent Entries",
        default=True,
        help=(
            "When enabled, any rent entry that already matches the same "
            "Booking Type + Semester Type combination will be updated with "
            "the new Description, Amount, and Publish status. "
            "When disabled, only new combinations are created."
        ),
    )

    # ── Result fields (readonly) ───────────────────────────────────────────────
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done")],
        default="draft",
        string="Status",
    )
    total_rows = fields.Integer(string="Rows Processed", readonly=True)
    total_room_types = fields.Integer(string="Room Types Updated", readonly=True)
    created_count = fields.Integer(string="Entries Created", readonly=True)
    updated_count = fields.Integer(string="Entries Updated", readonly=True)
    skipped_count = fields.Integer(string="Rows Skipped", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)

    error_line_ids = fields.One2many(
        "dsl.hall.fee.import.error.line",
        "wizard_id",
        string="Errors",
        readonly=True,
    )

    # =========================================================================
    # Helpers
    # =========================================================================

    def _clean_str(self, val):
        """Return a stripped string or empty string for None/blank."""
        if val is None:
            return ""
        return str(val).strip()

    def _parse_float(self, val, default=0.0):
        """Parse a cell value to float, returning *default* on failure."""
        if val is None or str(val).strip() == "":
            return default
        try:
            return float(str(val).strip().replace(",", ""))
        except (ValueError, TypeError):
            return default

    def _parse_bool(self, val):
        """Interpret Yes/No/True/False/1/0 cell values as Python bool."""
        if val is None:
            return True  # default to published
        s = str(val).strip().lower()
        return s in ("yes", "true", "1", "y")

    # =========================================================================
    # Excel Parsing
    # =========================================================================

    def _parse_excel(self):
        """Read the uploaded .xlsx file and return (headers, data_rows).

        Returns:
            headers  : list[str]  — normalised lowercase header names
            data_rows: list[list] — each element is one data row (list of cell values)

        Raises:
            UserError if openpyxl is missing or the file cannot be parsed.
        """
        if not OPENPYXL_AVAILABLE:
            raise UserError(_(
                "The 'openpyxl' Python library is not installed. "
                "Please install it with: pip install openpyxl"
            ))
        try:
            file_data = base64.b64decode(self.import_file)
            wb = openpyxl.load_workbook(
                io.BytesIO(file_data), read_only=True, data_only=True
            )
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
        except Exception as exc:
            raise UserError(_("Could not read Excel file: %s") % str(exc))

        if not rows:
            raise UserError(_("The uploaded file appears to be empty."))

        # First non-empty row = headers
        headers = [self._clean_str(h).lower() for h in rows[0]]
        data_rows = rows[1:]
        return headers, data_rows

    def _build_col_map(self, headers):
        """Map well-known column names to their index in *headers*.

        Supported column aliases (case-insensitive):
            booking_type  : "booking type", "booking"
            semester_type : "semester type", "semester"
            description   : "description", "desc", "name"
            amount        : "amount", "fee", "cost", "price"
            is_publish    : "is publish", "publish", "published", "active"

        Returns dict: {field_key: col_index_or_None}
        """
        alias_map = {
            "booking_type": ["booking type", "booking", "booking_type"],
            "semester_type": ["semester type", "semester", "semester_type"],
            "description": ["description", "desc", "name"],
            "amount": ["amount", "fee", "cost", "price", "rent", "rent cost"],
            "is_publish": [
                "is publish", "publish", "published", "active",
                "is_publish", "ispublish",
            ],
        }
        col_map = {}
        for field_key, aliases in alias_map.items():
            col_map[field_key] = None
            for idx, hdr in enumerate(headers):
                if hdr in aliases:
                    col_map[field_key] = idx
                    break
        return col_map

    # =========================================================================
    # Template Download
    # =========================================================================

    def action_download_template(self):
        """Generate and download a sample Excel template."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_(
                "openpyxl is not installed. Cannot generate template."
            ))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Fee Template"

        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        headers = [
            "Booking Type",
            "Semester Type",
            "Description",
            "Amount",
            "Is Publish",
        ]
        header_fill = PatternFill("solid", fgColor="00E5FF")
        header_font = Font(bold=True, color="000000")

        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
            ws.column_dimensions[get_column_letter(col_idx)].width = 22

        # Sample rows
        sample_rows = [
            ["Normal", "Tri-Semester", "Tri-Semester Normal Rent", 16000.0, "Yes"],
            ["Normal", "Bi-Semester",  "Bi-Semester Normal Rent",  24000.0, "Yes"],
            ["Old",    "Tri-Semester", "Tri-Semester Old Rent",    14000.0, "Yes"],
            ["Guest",  "Tri-Semester", "Guest Tri-Semester Rent",  20000.0, "No"],
        ]
        for row_idx, row_data in enumerate(sample_rows, start=2):
            for col_idx, value in enumerate(row_data, start=1):
                ws.cell(row=row_idx, column=col_idx, value=value)

        # Freeze header row
        ws.freeze_panes = "A2"

        # Save to buffer
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        file_data = base64.b64encode(buf.read()).decode()

        # Create attachment and return download
        attachment = self.env["ir.attachment"].sudo().create({
            "name": "hall_fee_template.xlsx",
            "type": "binary",
            "datas": file_data,
            "mimetype": (
                "application/vnd.openxmlformats-officedocument"
                ".spreadsheetml.sheet"
            ),
        })
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "new",
        }

    # =========================================================================
    # Main Import Action
    # =========================================================================

    def action_import(self):
        """Parse the Excel file and update rent entries on all active room types."""
        self.ensure_one()

        headers, data_rows = self._parse_excel()
        col_map = self._build_col_map(headers)

        # Validate that mandatory columns exist
        missing = [k for k in ("booking_type", "semester_type", "amount")
                   if col_map.get(k) is None]
        if missing:
            raise UserError(_(
                "Missing required column(s) in the file: %s\n\n"
                "Expected: Booking Type, Semester Type, Description, Amount, Is Publish"
            ) % ", ".join(missing))

        # ── Pre-fetch lookup caches ────────────────────────────────────────────
        BookingType = self.env["dsl.hall.booking.type"].sudo()
        SemesterType = self.env["dsl.semester.type"].sudo()
        RoomType = self.env["dsl.room.type"].sudo()
        RoomRent = self.env["dsl.room.rent"].sudo()

        # Cache all booking types and semester types by name (lower)
        booking_type_cache = {
            rec.name.strip().lower(): rec
            for rec in BookingType.with_context(active_test=False).search([])
        }
        semester_type_cache = {
            rec.name.strip().lower(): rec
            for rec in SemesterType.with_context(active_test=False).search([])
        }

        # ── Parse Excel rows into fee_lines list ──────────────────────────────
        fee_lines = []      # list of dicts: validated, ready-to-apply rows
        error_lines = []    # list of dicts: {row, message}
        skipped = 0

        for idx, row in enumerate(data_rows, start=2):
            if not any(row):        # fully empty row → skip silently
                skipped += 1
                continue

            def _get(key):
                ci = col_map.get(key)
                return row[ci] if ci is not None and ci < len(row) else None

            booking_type_raw = self._clean_str(_get("booking_type"))
            semester_type_raw = self._clean_str(_get("semester_type"))
            description_raw = self._clean_str(_get("description"))
            amount_raw = _get("amount")
            is_publish_raw = _get("is_publish")

            if not booking_type_raw:
                error_lines.append({
                    "row_number": idx,
                    "message": "Missing 'Booking Type'.",
                })
                skipped += 1
                continue

            if not semester_type_raw:
                error_lines.append({
                    "row_number": idx,
                    "message": "Missing 'Semester Type'.",
                })
                skipped += 1
                continue

            # Resolve Booking Type
            bt_rec = booking_type_cache.get(booking_type_raw.lower())
            if not bt_rec:
                # Try to create it on the fly
                bt_rec = BookingType.create({"name": booking_type_raw})
                booking_type_cache[booking_type_raw.lower()] = bt_rec
                _logger.info(
                    "Hall Fee Import: created new booking type '%s'",
                    booking_type_raw,
                )

            # Resolve Semester Type
            st_rec = semester_type_cache.get(semester_type_raw.lower())
            if not st_rec:
                error_lines.append({
                    "row_number": idx,
                    "message": (
                        f"Semester Type '{semester_type_raw}' not found. "
                        "Please create it first in Semester configuration."
                    ),
                })
                skipped += 1
                continue

            amount = self._parse_float(amount_raw, default=0.0)
            is_publish = self._parse_bool(is_publish_raw)
            description = description_raw or f"{booking_type_raw} - {semester_type_raw}"

            fee_lines.append({
                "booking_type_id": bt_rec.id,
                "semester_type_id": st_rec.id,
                "name": description,
                "amount": amount,
                "is_publish": is_publish,
            })

        if not fee_lines:
            raise UserError(_(
                "No valid data rows found in the file. "
                "Please check the column headers and content."
            ))

        # ── Apply fee_lines to all room types with capacity != 0 ──────────────
        eligible_room_types = RoomType.search([("capacity", "!=", 0)])

        if not eligible_room_types:
            raise UserError(_(
                "No Room Types with capacity != 0 found. "
                "Please configure Room Types first."
            ))

        created_count = 0
        updated_count = 0

        for rt in eligible_room_types:
            for line in fee_lines:
                # Look for an existing rent entry matching booking_type + semester_type
                existing = RoomRent.search([
                    ("room_type_id", "=", rt.id),
                    ("booking_type_id", "=", line["booking_type_id"]),
                    ("semester_type_id", "=", line["semester_type_id"]),
                ], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write({
                            "name": line["name"],
                            "amount": line["amount"],
                            "is_publish": line["is_publish"],
                        })
                        updated_count += 1
                else:
                    RoomRent.create({
                        "room_type_id": rt.id,
                        "booking_type_id": line["booking_type_id"],
                        "semester_type_id": line["semester_type_id"],
                        "name": line["name"],
                        "amount": line["amount"],
                        "is_publish": line["is_publish"],
                    })
                    created_count += 1

        # ── Save error lines ───────────────────────────────────────────────────
        error_recs = []
        for e in error_lines:
            error_recs.append(
                self.env["dsl.hall.fee.import.error.line"].create({
                    "wizard_id": self.id,
                    "row_number": e["row_number"],
                    "message": e["message"],
                })
            )

        # ── Build result summary HTML ─────────────────────────────────────────
        color_ok = "#16a34a"
        color_warn = "#d97706"
        color_err = "#dc2626"

        summary_html = f"""
<div style="font-family: sans-serif; font-size: 13px; line-height: 1.6;">
  <h5 style="margin-bottom: 8px; color: #0f172a;">📋 Import Result Summary</h5>
  <table style="border-collapse: collapse; width: 100%; max-width: 500px;">
    <tr>
      <td style="padding: 4px 12px 4px 0; color: #334155;">✅ Rows Processed</td>
      <td style="padding: 4px 0; font-weight: 600; color: {color_ok};">{len(fee_lines) + skipped}</td>
    </tr>
    <tr>
      <td style="padding: 4px 12px 4px 0; color: #334155;">🏠 Room Types Updated</td>
      <td style="padding: 4px 0; font-weight: 600; color: {color_ok};">{len(eligible_room_types)}</td>
    </tr>
    <tr>
      <td style="padding: 4px 12px 4px 0; color: #334155;">➕ Entries Created</td>
      <td style="padding: 4px 0; font-weight: 600; color: {color_ok};">{created_count}</td>
    </tr>
    <tr>
      <td style="padding: 4px 12px 4px 0; color: #334155;">✏️  Entries Updated</td>
      <td style="padding: 4px 0; font-weight: 600; color: {color_warn};">{updated_count}</td>
    </tr>
    <tr>
      <td style="padding: 4px 12px 4px 0; color: #334155;">⚠️  Rows Skipped</td>
      <td style="padding: 4px 0; font-weight: 600; color: {color_err};">{skipped}</td>
    </tr>
  </table>
  {"<p style='color:#dc2626; margin-top: 8px;'>⚠️ Some rows had errors — see the Errors tab below.</p>" if error_lines else ""}
</div>
"""

        self.write({
            "state": "done",
            "total_rows": len(fee_lines) + skipped,
            "total_room_types": len(eligible_room_types),
            "created_count": created_count,
            "updated_count": updated_count,
            "skipped_count": skipped,
            "result_summary": summary_html,
        })

        _logger.info(
            "Hall Fee Import: %d rows processed | %d room types | "
            "%d created | %d updated | %d skipped",
            len(fee_lines) + skipped,
            len(eligible_room_types),
            created_count,
            updated_count,
            skipped,
        )

        # Re-open the wizard to show results
        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.fee.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class DslHallFeeImportErrorLine(models.TransientModel):
    _name = "dsl.hall.fee.import.error.line"
    _description = "Hall Fee Import Error Line"

    wizard_id = fields.Many2one(
        "dsl.hall.fee.import.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    row_number = fields.Integer(string="Row #")
    message = fields.Char(string="Error Message")
