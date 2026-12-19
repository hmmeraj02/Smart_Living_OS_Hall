# -*- coding: utf-8 -*-
import base64
import csv
import io
import logging
import re
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class DslHallImportWizard(models.TransientModel):
    _name = "dsl.hall.import.wizard"
    _description = "Hall Data Import Wizard"

    import_file = fields.Binary(
        string="Import File",
        required=True,
        help="Upload the Excel (.xlsx, .xls) or CSV (.csv) file containing hall structure and pricing."
    )
    file_name = fields.Char(string="File Name")
    file_type = fields.Selection(
        [
            ("auto", "Auto Detect"),
            ("excel", "Excel (.xlsx, .xls)"),
            ("csv", "CSV (.csv)"),
        ],
        string="File Type",
        default="auto",
        required=True,
    )
    csv_delimiter = fields.Selection(
        [
            (",", "Comma (,)"),
            (";", "Semicolon (;)"),
            ("\t", "Tab"),
        ],
        string="CSV Delimiter",
        default=",",
        help="Field delimiter used in the CSV file.",
    )
    update_existing = fields.Boolean(
        string="Update Existing Records",
        default=True,
        help="If enabled, matching existing Halls, Levels, Room Types, Rooms, and Rent rules will be updated with new values."
    )

    # State & Results
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("done", "Done"),
        ],
        string="Status",
        default="draft",
    )
    total_records = fields.Integer(string="Total Rows Processed", readonly=True)
    created_halls = fields.Integer(string="Halls Created", readonly=True)
    created_levels = fields.Integer(string="Levels Created", readonly=True)
    created_rooms = fields.Integer(string="Rooms Created", readonly=True)
    created_room_types = fields.Integer(string="Room Types Created", readonly=True)
    created_rents = fields.Integer(string="Rent Rules Configured", readonly=True)
    error_count = fields.Integer(string="Rows with Errors", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)

    error_line_ids = fields.One2many(
        "dsl.hall.import.error.line",
        "wizard_id",
        string="Error Details",
        readonly=True,
    )

    # ──────────────────────────────────────────────────────────────────────────
    # Template Generation
    # ──────────────────────────────────────────────────────────────────────────

    def _get_template_headers_and_sample(self):
        """Returns header list and sample rows for template downloads."""
        headers = [
            "Hall",
            "Level",
            "Room",
            "Room Type",
            "Capacity",
            "Registration Cost",
            "Semester Type",
            "Booking Type",
            "Rent Cost",
        ]
        sample_rows = [
            [
                "Yunus Khan Scholar Garden- 01 (BLOCK-A)",
                "Level 1",
                "E-103",
                "Quadruple",
                4,
                5000.0,
                "Tri-Semester",
                "Normal",
                16000.0,
            ],
            [
                "Yunus Khan Scholar Garden- 01 (BLOCK-A)",
                "Level 1",
                "E-103",
                "Quadruple",
                4,
                5000.0,
                "Bi-Semester",
                "Normal",
                24000.0,
            ],
        ]
        return headers, sample_rows

    def action_download_template_excel(self):
        """Generates and downloads a beautifully styled demo Excel template (.xlsx)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to generate Excel templates. Please install openpyxl."))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Hall Import Template"
        ws.views.sheetView[0].showGridLines = True

        headers, sample_rows = self._get_template_headers_and_sample()

        # Modern styling matching system design
        header_fill = PatternFill(start_color="00E5FF", end_color="00E5FF", fill_type="solid")
        header_font = Font(name="Arial", size=11, bold=True, color="000000")
        data_font = Font(name="Arial", size=10, color="000000")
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
            cell.fill = header_fill
            cell.font = header_font
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        # Write sample data rows
        for row_idx, sample in enumerate(sample_rows, start=2):
            ws.append(sample)
            ws.row_dimensions[row_idx].height = 22
            for col_idx in range(1, len(sample) + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = data_font
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center")

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

        output = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_hall_import_template.xlsx",
            "type": "binary",
            "datas": file_data,
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    def action_download_template_csv(self):
        """Generates and downloads a sample CSV template (.csv)."""
        headers, sample_rows = self._get_template_headers_and_sample()

        output = io.StringIO()
        writer = csv.writer(output, delimiter=",")
        writer.writerow(headers)
        for sample in sample_rows:
            writer.writerow(sample)
        file_data = base64.b64encode(output.getvalue().encode("utf-8-sig"))

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_hall_import_template.csv",
            "type": "binary",
            "datas": file_data,
            "mimetype": "text/csv",
        })
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Helper / Parser Methods
    # ──────────────────────────────────────────────────────────────────────────

    def _clean_str(self, val):
        """Cleans and strips strings, handling floats/integers seamlessly."""
        if val is None or val is False:
            return ""
        if isinstance(val, float) and val.is_integer():
            return str(int(val)).strip()
        return str(val).strip()

    def _parse_float(self, val, default=0.0):
        """Safely parses float numeric values."""
        if val is None or val is False or val == "":
            return default
        try:
            return float(str(val).replace(",", "").strip())
        except (ValueError, TypeError):
            return default

    def _parse_int(self, val, default=1):
        """Safely parses integer numeric values."""
        if val is None or val is False or val == "":
            return default
        try:
            return int(float(str(val).replace(",", "").strip()))
        except (ValueError, TypeError):
            return default

    def _normalize_header(self, header):
        """Normalizes header string for robust matching."""
        if not header:
            return ""
        h = str(header).lower().strip()
        h = re.sub(r"[^a-z0-9]", "", h)
        return h

    def _normalize_booking_type(self, val):
        """Normalizes booking type value into valid selection key and human label."""
        if not val:
            return "normal", "Normal"
        v = str(val).lower().strip().replace(" ", "_").replace("-", "_")
        booking_map = {
            "normal": ("normal", "Normal"),
            "special": ("special", "Special"),
            "guest": ("guest", "Guest"),
            "foreign": ("foreign", "Foreign"),
            "re_admission": ("re_admission", "Re-admission"),
            "readmission": ("re_admission", "Re-admission"),
            "readmit": ("re_admission", "Re-admission"),
        }
        return booking_map.get(v, ("normal", "Normal"))

    # ──────────────────────────────────────────────────────────────────────────
    # Main Import Logic
    # ──────────────────────────────────────────────────────────────────────────

    def action_import(self):
        """Processes the uploaded Excel or CSV file row by row."""
        self.ensure_one()
        if not self.import_file:
            raise UserError(_("Please select and upload a file first."))

        file_bytes = base64.b64decode(self.import_file)
        file_name = (self.file_name or "").lower()

        # Determine file type
        is_excel = False
        if self.file_type == "excel" or (self.file_type == "auto" and (file_name.endswith(".xlsx") or file_name.endswith(".xls"))):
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

        rows = []
        if is_excel:
            rows = self._read_excel_rows(file_bytes)
        else:
            rows = self._read_csv_rows(file_bytes)

        if not rows or len(rows) < 2:
            raise UserError(_("The uploaded file is empty or missing headers."))

        header_row = rows[0]
        data_rows = rows[1:]

        # Map column headers
        col_map = self._map_headers(header_row)

        created_halls = 0
        created_levels = 0
        created_room_types = 0
        created_rooms = 0
        created_rents = 0
        error_lines = []

        Sl = self.env["dsl.sl"].sudo()
        SlType = self.env["dsl.sl.type"].sudo()
        Level = self.env["dsl.level"].sudo()
        RoomType = self.env["dsl.room.type"].sudo()
        Room = self.env["dsl.room"].sudo()
        SemesterType = self.env["dsl.semester.type"].sudo()
        RoomRent = self.env["dsl.room.rent"].sudo()

        # Find 'Student Hall' SL type (search_code='SH', name='Student Hall')
        # Use active_test=False because the type record may be marked inactive in data.
        sh_type = SlType.with_context(active_test=False).search(
            [("search_code", "=", "SH")], limit=1
        )
        if not sh_type:
            sh_type = SlType.with_context(active_test=False).search(
                [("name", "=ilike", "Student Hall")], limit=1
            )

        for idx, row in enumerate(data_rows, start=2):
            # Skip entirely empty rows
            if not any(row):
                continue

            row_data = {}
            for field_key, col_idx in col_map.items():
                if col_idx is not None and col_idx < len(row):
                    row_data[field_key] = row[col_idx]
                else:
                    row_data[field_key] = None

            hall_name = self._clean_str(row_data.get("hall"))
            level_name = self._clean_str(row_data.get("level"))
            room_name = self._clean_str(row_data.get("room"))
            room_type_name = self._clean_str(row_data.get("room_type"))
            capacity_raw = row_data.get("capacity")
            reg_cost_raw = row_data.get("reg_cost")
            sem_type_raw = self._clean_str(row_data.get("semester_type"))
            booking_type_raw = self._clean_str(row_data.get("booking_type"))
            rent_cost_raw = row_data.get("rent_cost")

            capacity_val = self._parse_int(capacity_raw, default=1)
            reg_cost_val = self._parse_float(reg_cost_raw, default=0.0)
            rent_cost_val = self._parse_float(rent_cost_raw, default=0.0)
            booking_type_key, booking_type_label = self._normalize_booking_type(booking_type_raw)

            row_identifier = f"Hall: {hall_name or '-'}, Room: {room_name or '-'}"

            try:
                with self.env.cr.savepoint():
                    # Validations for mandatory hierarchy fields
                    if not hall_name:
                        raise ValidationError(_("Missing required field 'Hall'."))
                    if not level_name:
                        raise ValidationError(_("Missing required field 'Level'."))
                    if not room_name:
                        raise ValidationError(_("Missing required field 'Room'."))
                    if not room_type_name:
                        raise ValidationError(_("Missing required field 'Room Type'."))

                    # 1. Hall (dsl.sl)
                    hall = Sl.search([("name", "=ilike", hall_name)], limit=1)
                    if not hall:
                        hall_vals = {
                            "name": hall_name,
                            "company_id": self.env.company.id,
                        }
                        if sh_type:
                            hall_vals["sl_type_id"] = sh_type.id
                        hall = Sl.create(hall_vals)
                        created_halls += 1

                    # 2. Level (dsl.level)
                    level = Level.search([
                        ("name", "=ilike", level_name),
                        ("sl_id", "=", hall.id)
                    ], limit=1)
                    if not level:
                        level = Level.create({
                            "name": level_name,
                            "sl_id": hall.id,
                        })
                        created_levels += 1

                    # 3. Room Type (dsl.room.type)
                    room_type = RoomType.search([("name", "=ilike", room_type_name)], limit=1)
                    if not room_type:
                        rt_vals = {
                            "name": room_type_name,
                            "capacity": capacity_val,
                            "registration_fee": reg_cost_val,
                        }
                        if sh_type:
                            rt_vals["sl_type_id"] = sh_type.id
                        room_type = RoomType.create(rt_vals)
                        created_room_types += 1
                    else:
                        if self.update_existing:
                            update_rt_vals = {}
                            if capacity_raw is not None and capacity_raw != "":
                                update_rt_vals["capacity"] = capacity_val
                            if reg_cost_raw is not None and reg_cost_raw != "":
                                update_rt_vals["registration_fee"] = reg_cost_val
                            if update_rt_vals:
                                room_type.write(update_rt_vals)

                    # 4. Room (dsl.room)
                    room = Room.search([
                        ("name", "=ilike", room_name),
                        ("level_id", "=", level.id),
                        ("sl_id", "=", hall.id)
                    ], limit=1)
                    if not room:
                        room = Room.create({
                            "name": room_name,
                            "level_id": level.id,
                            "sl_id": hall.id,
                            "room_type_id": room_type.id,
                        })
                        created_rooms += 1
                    else:
                        if self.update_existing and room.room_type_id != room_type:
                            room.write({"room_type_id": room_type.id})

                    # 5. Semester Type & Room Rent (dsl.room.rent)
                    if sem_type_raw:
                        sem_type = SemesterType.search([
                            "|",
                            ("name", "=ilike", sem_type_raw),
                            ("code", "=ilike", sem_type_raw)
                        ], limit=1)
                        if not sem_type:
                            raise ValidationError(_("Semester Type '%s' does not exist in the system.") % sem_type_raw)

                        # Generate rent description: "{Semester Type} - {Booking Type}"
                        rent_name = f"{sem_type.name} - {booking_type_label}"

                        # Search existing room rent
                        existing_rent = RoomRent.search([
                            ("room_type_id", "=", room_type.id),
                            ("semester_type_id", "=", sem_type.id),
                            ("booking_type", "=", booking_type_key),
                        ], limit=1)

                        if existing_rent:
                            if self.update_existing:
                                existing_rent.write({
                                    "name": rent_name,
                                    "amount": rent_cost_val,
                                    "is_publish": True,
                                })
                        else:
                            RoomRent.create({
                                "room_type_id": room_type.id,
                                "semester_type_id": sem_type.id,
                                "booking_type": booking_type_key,
                                "name": rent_name,
                                "amount": rent_cost_val,
                                "is_publish": True,
                            })
                            created_rents += 1

            except Exception as e:
                err_msg = str(e).strip()
                _logger.warning("Error importing row %s (%s): %s", idx, row_identifier, err_msg)
                error_lines.append((0, 0, {
                    "row_number": idx,
                    "hall_name": hall_name or _("N/A"),
                    "room_name": room_name or _("N/A"),
                    "error_message": err_msg,
                }))

        total_processed = len(data_rows)

        # Build clean summary HTML
        summary_parts = []
        if created_halls > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_halls}</strong> new Hall(s) created.</li>")
        if created_levels > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_levels}</strong> new Level(s) created.</li>")
        if created_room_types > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_room_types}</strong> new Room Type(s) created.</li>")
        if created_rooms > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_rooms}</strong> new Room(s) created.</li>")
        if created_rents > 0:
            summary_parts.append(f"<li style='color: #2563eb;'><strong>{created_rents}</strong> Room Rent rule(s) configured.</li>")
        if len(error_lines) > 0:
            summary_parts.append(f"<li style='color: #dc2626;'><strong>{len(error_lines)}</strong> row(s) encountered errors and were skipped.</li>")

        if not summary_parts:
            summary_parts.append("<li style='color: #4b5563;'>All existing records were validated and updated successfully.</li>")

        summary_html = f"""
        <div style="padding: 12px; border-radius: 8px; background-color: #f8fafc; border: 1px solid #e2e8f0; margin-bottom: 16px;">
            <h4 style="margin-top: 0; color: #1e293b;">Hall Import Execution Summary</h4>
            <ul style="margin-bottom: 0; padding-left: 20px;">
                {''.join(summary_parts)}
            </ul>
        </div>
        """

        self.write({
            "state": "done",
            "total_records": total_processed,
            "created_halls": created_halls,
            "created_levels": created_levels,
            "created_room_types": created_room_types,
            "created_rooms": created_rooms,
            "created_rents": created_rents,
            "error_count": len(error_lines),
            "result_summary": summary_html,
            "error_line_ids": error_lines,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # File Readers & Header Mapping
    # ──────────────────────────────────────────────────────────────────────────

    def _read_excel_rows(self, file_bytes):
        """Reads rows from Excel (.xlsx) file using openpyxl."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to read Excel files."))
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            ws = wb.active
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([cell for cell in row])
            return rows
        except Exception as e:
            raise UserError(_("Could not parse Excel file: %s") % str(e))

    def _read_csv_rows(self, file_bytes):
        """Reads rows from CSV file with automatic encoding support."""
        encodings = ["utf-8-sig", "utf-8", "latin-1", "iso-8859-1", "cp1252"]
        text_content = None
        for enc in encodings:
            try:
                text_content = file_bytes.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue

        if text_content is None:
            raise UserError(_("Could not decode CSV file. Please ensure it is saved in UTF-8 encoding."))

        delimiter = self.csv_delimiter or ","
        reader = csv.reader(io.StringIO(text_content), delimiter=delimiter)
        return [row for row in reader]

    def _map_headers(self, header_row):
        """Maps spreadsheet column positions to model field keys based on header names."""
        mapping = {
            "hall": None,
            "level": None,
            "room": None,
            "room_type": None,
            "capacity": None,
            "reg_cost": None,
            "semester_type": None,
            "booking_type": None,
            "rent_cost": None,
        }

        for idx, col in enumerate(header_row):
            norm = self._normalize_header(col)
            if not norm:
                continue

            if norm in ("hall", "hallname", "building", "buildingname", "hallbuilding"):
                mapping["hall"] = idx
            elif norm in ("level", "levelname", "floor", "floorname", "levelnumber"):
                mapping["level"] = idx
            elif norm in ("room", "roomno", "roomnumber", "roomname", "roomnum"):
                mapping["room"] = idx
            elif norm in ("roomtype", "type", "roomtypename", "typename"):
                mapping["room_type"] = idx
            elif norm in ("capacity", "cap", "person", "persons", "roomcapacity", "seat", "seats"):
                mapping["capacity"] = idx
            elif norm in ("registrationcost", "registrationfee", "regcost", "regfee", "admissionfee", "admissioncost"):
                mapping["reg_cost"] = idx
            elif norm in ("semestertype", "semtype", "semester", "sessiontype"):
                mapping["semester_type"] = idx
            elif norm in ("bookingtype", "booking", "typebooking", "renttype"):
                mapping["booking_type"] = idx
            elif norm in ("rentcost", "rent", "cost", "rentamount", "amount", "roomrent", "fee"):
                mapping["rent_cost"] = idx

        return mapping

    def action_reset(self):
        """Resets the wizard to upload another file."""
        self.ensure_one()
        self.write({
            "state": "draft",
            "import_file": False,
            "file_name": False,
            "total_records": 0,
            "created_halls": 0,
            "created_levels": 0,
            "created_room_types": 0,
            "created_rooms": 0,
            "created_rents": 0,
            "error_count": 0,
            "result_summary": False,
            "error_line_ids": [(5, 0, 0)],
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class DslHallImportErrorLine(models.TransientModel):
    _name = "dsl.hall.import.error.line"
    _description = "Hall Import Error Line"
    _order = "row_number asc"

    wizard_id = fields.Many2one(
        "dsl.hall.import.wizard",
        string="Import Wizard",
        ondelete="cascade"
    )
    row_number = fields.Integer(string="Row #")
    hall_name = fields.Char(string="Hall / Building")
    room_name = fields.Char(string="Room")
    error_message = fields.Text(string="Error Details")
