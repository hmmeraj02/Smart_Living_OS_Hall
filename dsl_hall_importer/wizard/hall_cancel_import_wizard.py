# -*- coding: utf-8 -*-
import base64
import calendar
import csv
from datetime import date, datetime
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


class DslHallCancelImportWizard(models.TransientModel):
    _name = "dsl.hall.cancel.import.wizard"
    _description = "Hall Allocation Cancel Data Import Wizard"

    import_file = fields.Binary(
        string="Import File",
        required=True,
        help="Upload the Excel (.xlsx, .xls) or CSV (.csv) file containing hall allocation cancellations."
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
        help="If enabled, existing cancellation records for the same student will be updated instead of raising duplicate errors."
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
    created_cancels = fields.Integer(string="Cancels Created", readonly=True)
    updated_cancels = fields.Integer(string="Cancels Updated", readonly=True)
    error_count = fields.Integer(string="Rows with Errors", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)

    error_line_ids = fields.One2many(
        "dsl.hall.cancel.import.error.line",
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
        ]
        sample_rows = [
            [
                "2426305101230",
                "263-15-230",
                "Tri-Semester",
                "Fall (Tri-Semester)",
                "2026",
                "09/01/2026 06:00",
                "12/31/2026 06:00",
                "Rowshan Ara Scholar Garden-01- [Bagan Bari] / Level-3 [Bagan Bari] / Bagan Bari-304",
                "Level-3",
                "Bagan Bari-304",
                "Hall Recommended",
                "Want to stay outside of the Hall",
                "09/29/2026 18:51",
            ]
        ]
        return headers, sample_rows

    def action_download_template_excel(self):
        """Generates and downloads a demo Excel template (.xlsx)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to generate Excel templates."))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Hall Cancel Template"
        ws.views.sheetView[0].showGridLines = True

        headers, sample_rows = self._get_template_headers_and_sample()

        header_fill = PatternFill(start_color="00E5FF", end_color="00E5FF", fill_type="solid")
        header_font = Font(name="Arial", size=11, bold=True, color="000000")
        data_font = Font(name="Arial", size=10, color="000000")
        thin_border = Border(
            left=Side(style="thin", color="CCCCCC"),
            right=Side(style="thin", color="CCCCCC"),
            top=Side(style="thin", color="CCCCCC"),
            bottom=Side(style="thin", color="CCCCCC"),
        )

        # Write headers
        ws.append(headers)
        ws.row_dimensions[1].height = 28
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        # Write sample rows
        for row in sample_rows:
            ws.append(row)
            row_idx = ws.max_row
            ws.row_dimensions[row_idx].height = 22
            for col_idx in range(1, len(row) + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = data_font
                cell.border = thin_border
                cell.alignment = Alignment(horizontal="left", vertical="center")

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

        fp = io.BytesIO()
        wb.save(fp)
        fp.seek(0)
        file_data = base64.b64encode(fp.read())
        fp.close()

        attachment = self.env["ir.attachment"].create({
            "name": "hall_cancel_import_template.xlsx",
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
        """Generates and downloads a demo CSV template (.csv)."""
        headers, sample_rows = self._get_template_headers_and_sample()
        output = io.StringIO()
        writer = csv.writer(output, delimiter=",", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(headers)
        for row in sample_rows:
            writer.writerow(row)

        csv_data = base64.b64encode(output.getvalue().encode("utf-8-sig"))
        output.close()

        attachment = self.env["ir.attachment"].create({
            "name": "hall_cancel_import_template.csv",
            "type": "binary",
            "datas": csv_data,
            "mimetype": "text/csv;charset=utf-8",
        })

        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Helper & Parser Methods
    # ──────────────────────────────────────────────────────────────────────────

    def _clean_str(self, val):
        """Strips string and returns None if empty."""
        if val is None:
            return None
        s = str(val).strip()
        return s if s else None

    def _parse_date(self, val, raise_if_invalid=False):
        """Parses a date or datetime value into a date object."""
        if not val:
            return False
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, date):
            return val

        val_str = str(val).strip()
        # Remove trailing time if present or try matching combined formats
        date_formats = [
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %H:%M",
            "%m/%d/%Y",
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%m-%d-%Y",
        ]
        for fmt in date_formats:
            try:
                return datetime.strptime(val_str, fmt).date()
            except ValueError:
                continue

        # If has spaces, try splitting date part
        if " " in val_str:
            first_part = val_str.split(" ")[0].strip()
            for fmt in ["%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"]:
                try:
                    return datetime.strptime(first_part, fmt).date()
                except ValueError:
                    continue

        try:
            val_float = float(val_str)
            if OPENPYXL_AVAILABLE:
                from openpyxl.utils.datetime import from_excel
                dt = from_excel(val_float)
                if isinstance(dt, (datetime, date)):
                    return dt if isinstance(dt, date) else dt.date()
        except (ValueError, TypeError):
            pass

        if raise_if_invalid:
            raise ValueError(_("Invalid date format: '%s'. Expected format: MM/DD/YYYY or DD/MM/YYYY.") % val_str)
        return False

    def _normalize_header(self, header):
        """Normalizes header string for robust matching."""
        if not header:
            return ""
        h = str(header).lower().strip()
        h = re.sub(r"[^a-z0-9]", "", h)
        return h

    def _resolve_booking_type_id(self, year):
        """Return the dsl.hall.booking.type id matching the year-range rule."""
        try:
            y = int(year)
        except (TypeError, ValueError):
            y = date.today().year

        if y <= 2022:
            target_code = "normal_2022"
        elif y <= 2025:
            target_code = "normal_2023_2025"
        else:
            target_code = "normal_2026"

        BookingType = self.env["dsl.hall.booking.type"].sudo().with_context(active_test=False)
        bt = BookingType.search([("code", "=", target_code)], limit=1)
        if not bt:
            bt = BookingType.search([("code", "like", "normal")], limit=1)
        if not bt:
            bt = BookingType.search([], limit=1)
        return bt.id if bt else False

    def _normalize_state_and_pending(self, val):
        """
        Maps state string to valid dsl.sl.allocation.cancel state and is_pending.
        Requirement 5: If state is Pending then Hall Recommended state ('sl_recommended'), is_pending will be true.
        """
        if not val:
            return "requested", False

        v = str(val).lower().strip()
        if "pending" in v:
            return "sl_recommended", True
        elif "hall" in v or "sl" in v or "recommend" in v:
            if "account" in v:
                return "accounts_recommended", False
            return "sl_recommended", False
        elif "account" in v:
            return "accounts_recommended", False
        elif "provost" in v or "approve" in v:
            return "provost_approved", False
        elif "cancel" in v:
            return "cancelled", False
        elif "submit" in v:
            return "submitted", False
        elif "request" in v or "draft" in v:
            return "requested", False
        return "sl_recommended", False

    # ──────────────────────────────────────────────────────────────────────────
    # Main Import Logic
    # ──────────────────────────────────────────────────────────────────────────

    def action_import(self):
        """Processes the uploaded Excel or CSV cancel file row by row."""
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

        created_cancels = 0
        updated_cancels = 0
        error_lines = []

        Student = self.env["dsl.student"].sudo().with_context(active_test=False)
        Sl = self.env["dsl.sl"].sudo()
        Level = self.env["dsl.level"].sudo()
        Room = self.env["dsl.room"].sudo()
        SemesterType = self.env["dsl.semester.type"].sudo()
        Semester = self.env["dsl.semester"].sudo()
        CancelReason = self.env["dsl.cancel.reason"].sudo()
        Allocation = self.env["dsl.sl.allocation.request"].sudo()
        CancelModel = self.env["dsl.sl.allocation.cancel"].sudo().with_context(skip_cancel_notification=True)

        for idx, row in enumerate(data_rows, start=2):
            if not any(row):
                continue

            row_data = {}
            for field_key, col_idx in col_map.items():
                if col_idx is not None and col_idx < len(row):
                    row_data[field_key] = row[col_idx]
                else:
                    row_data[field_key] = None

            student_id_val = self._clean_str(row_data.get("student_id"))
            student_reg_val = self._clean_str(row_data.get("registration_no"))
            sem_type_val = self._clean_str(row_data.get("semester_type"))
            semester_val = self._clean_str(row_data.get("semester"))
            sem_year_val = self._clean_str(row_data.get("semester_year"))
            from_date_raw = row_data.get("from_date")
            to_date_raw = row_data.get("to_date")
            hall_raw = self._clean_str(row_data.get("hall"))
            level_name = self._clean_str(row_data.get("level"))
            room_name = self._clean_str(row_data.get("room"))
            state_raw = self._clean_str(row_data.get("state"))
            cancel_reason_raw = self._clean_str(row_data.get("cancel_reason"))
            cancel_date_raw = row_data.get("cancel_date")

            row_identifier = student_id_val or student_reg_val or f"Row {idx}"

            try:
                with self.env.cr.savepoint():
                    # ──────────────────────────────────────────────────────────
                    # 1. Search Student
                    # Requirement 1: search by student ID (if not found then search Student Registartion No.).
                    # If student id starts with 24 and do not contain "-" then add 0 in start then search in student
                    # (student can be active true/false) model then add in student_id during update dsl.sl.allocation.cancel model.
                    # ──────────────────────────────────────────────────────────
                    if not student_id_val and not student_reg_val:
                        raise ValidationError(_("Row %s: Missing required Student ID or Student Registration No.") % idx)

                    search_id = student_id_val
                    if search_id and search_id.startswith("24") and "-" not in search_id:
                        search_id = "0" + search_id

                    student = False
                    if search_id:
                        student = Student.search([("student_id_string", "=", search_id), ("active", "in", [True, False])], limit=1)
                        if not student and search_id != student_id_val:
                            student = Student.search([("student_id_string", "=", student_id_val), ("active", "in", [True, False])], limit=1)

                    if not student and student_reg_val:
                        student = Student.search([("student_registration_no", "=", student_reg_val), ("active", "in", [True, False])], limit=1)

                    if not student and student_id_val and "-" in student_id_val:
                        student = Student.search([("student_registration_no", "=", student_id_val), ("active", "in", [True, False])], limit=1)

                    if not student:
                        raise ValidationError(_("Row %s: Student with ID '%s' or Reg No '%s' not found.") % (idx, student_id_val or "N/A", student_reg_val or "N/A"))

                    # ──────────────────────────────────────────────────────────
                    # 2. Semester Type & Semester
                    # Requirement 2: In semester column remove (), for example Fall (Tri-Semester) will be Fall
                    # and search semester model then add semester_id during update dsl.sl.allocation.cancel model.
                    # Can be blank.
                    # ──────────────────────────────────────────────────────────
                    sem_type = False
                    if sem_type_val:
                        sem_type = SemesterType.search([
                            "|",
                            ("name", "=ilike", sem_type_val),
                            ("code", "=ilike", sem_type_val)
                        ], limit=1)

                    semester = False
                    if semester_val:
                        clean_sem = re.sub(r"\(.*?\)", "", str(semester_val)).strip()
                        if sem_type:
                            semester = Semester.search([
                                ("name", "=ilike", clean_sem),
                                ("semester_type_id", "=", sem_type.id)
                            ], limit=1)
                        if not semester:
                            semester = Semester.search([("name", "=ilike", clean_sem)], limit=1)
                        if not semester:
                            semester = Semester.search([("name", "=ilike", semester_val.strip())], limit=1)

                    # ──────────────────────────────────────────────────────────
                    # 3. Hall (sl_id)
                    # Requirement 3: In hall column, remove after data "/" example:
                    # Rowshan Ara Scholar Garden-02 (Main) / Level-4 / R-2=410 will be Rowshan Ara Scholar Garden-02 (Main)
                    # then add sl_id.
                    # ──────────────────────────────────────────────────────────
                    if not hall_raw:
                        raise ValidationError(_("Row %s: Missing required field 'Hall'.") % idx)

                    clean_hall_name = hall_raw.split("/")[0].strip()
                    hall = Sl.search([("name", "=ilike", clean_hall_name)], limit=1)
                    if not hall:
                        hall = Sl.search([("name", "ilike", clean_hall_name)], limit=1)
                    if not hall:
                        raise ValidationError(_("Row %s: Hall '%s' not found.") % (idx, clean_hall_name))

                    # ──────────────────────────────────────────────────────────
                    # 4. Level & Room
                    # Requirement 4: If room or level not found by name search show error in which row the issue.
                    # ──────────────────────────────────────────────────────────
                    if not level_name:
                        raise ValidationError(_("Row %s: Missing required field 'Level'.") % idx)

                    level = Level.search([
                        ("sl_id", "=", hall.id),
                        ("name", "=ilike", level_name)
                    ], limit=1)
                    if not level:
                        alt_name = level_name.replace("-", " ") if "-" in level_name else level_name.replace(" ", "-")
                        level = Level.search([
                            ("sl_id", "=", hall.id),
                            ("name", "=ilike", alt_name)
                        ], limit=1)
                    if not level:
                        level = Level.search([
                            ("sl_id", "=", hall.id),
                            ("name", "ilike", level_name)
                        ], limit=1)
                    if not level:
                        raise ValidationError(_("Row %s: Level '%s' not found in Hall '%s'.") % (idx, level_name, hall.name))

                    if not room_name:
                        raise ValidationError(_("Row %s: Missing required field 'Room'.") % idx)

                    room = Room.search([
                        ("sl_id", "=", hall.id),
                        ("level_id", "=", level.id),
                        ("name", "=ilike", room_name)
                    ], limit=1)
                    if not room:
                        room = Room.search([
                            ("sl_id", "=", hall.id),
                            ("level_id", "=", level.id),
                            ("name", "ilike", room_name)
                        ], limit=1)
                    if not room:
                        room = Room.search([
                            ("sl_id", "=", hall.id),
                            ("name", "=ilike", room_name)
                        ], limit=1)
                    if not room:
                        raise ValidationError(_("Row %s: Room '%s' not found in Level '%s' of Hall '%s'.") % (idx, room_name, level.name, hall.name))

                    # ──────────────────────────────────────────────────────────
                    # 5. State & is_pending
                    # Requirement 5: If state is Pending then Hall Recommended state, is_pending will be true.
                    # ──────────────────────────────────────────────────────────
                    target_state, is_pending = self._normalize_state_and_pending(state_raw)

                    # ──────────────────────────────────────────────────────────
                    # 6. Cancel Reason
                    # Requirement 6: Cancel reason search by name in dsl.cancel.reason model if not found
                    # create dsl.cancel.reason. If blank search by name "Semester End / Degree Completion"
                    # ──────────────────────────────────────────────────────────
                    reason_name = cancel_reason_raw or "Semester End / Degree Completion"
                    reason = CancelReason.search([("name", "=ilike", reason_name)], limit=1)
                    if not reason:
                        reason = CancelReason.create({"name": reason_name})
                    cancel_reason_id = reason.id

                    # ──────────────────────────────────────────────────────────
                    # Dates & Semester Year
                    # ──────────────────────────────────────────────────────────
                    cancel_date = self._parse_date(cancel_date_raw, raise_if_invalid=False) or fields.Date.context_today(self)
                    start_date = self._parse_date(from_date_raw, raise_if_invalid=False) or cancel_date
                    end_date = self._parse_date(to_date_raw, raise_if_invalid=False) or cancel_date

                    effective_year = sem_year_val
                    if not effective_year and start_date:
                        effective_year = str(start_date.year)
                    if not effective_year:
                        effective_year = str(date.today().year)

                    # ──────────────────────────────────────────────────────────
                    # 7. Search Allocation (ONLY by student_id and room_id)
                    # If not found: do not create new allocation, allocation remains blank.
                    # If found: update state on the allocation, and link it so it appears in the allocation's cancellation list.
                    # ──────────────────────────────────────────────────────────
                    alloc = Allocation.search([
                        ("student_id", "=", student.id),
                        ("room_id", "=", room.id),
                    ], order="id desc", limit=1)

                    booking_type_id = self._resolve_booking_type_id(effective_year)

                    if alloc:
                        alloc_up = {}
                        if alloc.sl_id != hall:
                            alloc_up["sl_id"] = hall.id
                        if alloc.level_id != level:
                            alloc_up["level_id"] = level.id
                        if semester and alloc.semester_id != semester:
                            alloc_up["semester_id"] = semester.id
                        if sem_type and alloc.semester_type_id != sem_type:
                            alloc_up["semester_type_id"] = sem_type.id
                        if sem_year_val and alloc.semester_year != sem_year_val:
                            alloc_up["semester_year"] = sem_year_val

                        # State update on allocation:
                        if target_state == "cancelled":
                            alloc_up["state"] = "provost_approved"
                        elif target_state == "provost_approved":
                            alloc_up["state"] = "deallocated"
                            alloc_up["end_date"] = cancel_date
                        else:
                            alloc_up["state"] = "deallocated"


                        alloc.write(alloc_up)

                        # If allocation found, remove that user from room_id.allocated_user_ids
                        user = (student.user_id if student else False) or (alloc.user_id if alloc else False)
                        if user:
                            if room:
                                room.sudo().write({"allocated_user_ids": [(3, user.id)]})
                            if alloc.room_id and alloc.room_id != room:
                                alloc.room_id.sudo().write({"allocated_user_ids": [(3, user.id)]})
                    else:
                        if target_state == "provost_approved":
                            user = student.user_id if student else False
                            if user and room:
                                room.sudo().write({"allocated_user_ids": [(3, user.id)]})

                    # ──────────────────────────────────────────────────────────
                    # 8. Create or Update dsl.sl.allocation.cancel
                    # ──────────────────────────────────────────────────────────
                    cancel_vals = {
                        "student_id": student.id,
                        "allocation_id": alloc.id if alloc else False,
                        "cancel_reason_id": cancel_reason_id,
                        "cancel_date": cancel_date,
                        "state": target_state,
                        "is_pending": is_pending,
                        "sl_id": hall.id,
                        "level_id": level.id,
                        "room_id": room.id,
                        "booking_type_id": booking_type_id,
                        "semester_type_id": sem_type.id if sem_type else (semester.semester_type_id.id if semester and semester.semester_type_id else False),
                        "semester_id": semester.id if semester else False,
                        "semester_year": effective_year,
                        "start_date": start_date,
                        "end_date": end_date,
                    }

                    if target_state == "sl_recommended":
                        cancel_vals.update({
                            "sl_recommend_status": "pending" if is_pending else "recommended",
                            "sl_recommend_date": cancel_date,
                        })
                    elif target_state == "accounts_recommended":
                        cancel_vals.update({
                            "sl_recommend_status": "recommended",
                            "sl_recommend_date": cancel_date,
                            "accounts_recommend_status": "recommended",
                            "accounts_recommend_date": cancel_date,
                        })
                    elif target_state == "provost_approved":
                        cancel_vals.update({
                            "sl_recommend_status": "recommended",
                            "sl_recommend_date": cancel_date,
                            "accounts_recommend_status": "recommended",
                            "accounts_recommend_date": cancel_date,
                            "provost_approve_status": "approved",
                            "provost_approve_date": cancel_date,
                        })

                    existing_cancel = False
                    if alloc:
                        existing_cancel = CancelModel.search([
                            ("student_id", "=", student.id),
                            ("allocation_id", "=", alloc.id),
                        ], limit=1)
                    if not existing_cancel:
                        existing_cancel = CancelModel.search([
                            ("student_id", "=", student.id),
                            ("room_id", "=", room.id),
                        ], limit=1)
                    if not existing_cancel:
                        existing_cancel = CancelModel.search([
                            ("student_id", "=", student.id),
                        ], limit=1)

                    if existing_cancel:
                        if self.update_existing:
                            existing_cancel.write(cancel_vals)
                            cancel_rec = existing_cancel
                            updated_cancels += 1
                        else:
                            raise ValidationError(_("Row %s: Cancellation record already exists for student '%s'.") % (idx, student.name))
                    else:
                        cancel_rec = CancelModel.create(cancel_vals)
                        created_cancels += 1

            except (ValidationError, UserError) as e:
                err_msg = str(e).replace("\n", " ").strip()
                error_lines.append({
                    "row_number": idx,
                    "identifier": row_identifier,
                    "error_message": err_msg,
                })
            except Exception as e:
                _logger.exception("Unexpected error importing cancel row %s: %s", idx, e)
                error_lines.append({
                    "row_number": idx,
                    "identifier": row_identifier,
                    "error_message": _("Row %s: Unexpected error: %s") % (idx, str(e)),
                })

        # Save error lines
        if error_lines:
            self.env["dsl.hall.cancel.import.error.line"].create([
                {
                    "wizard_id": self.id,
                    "row_number": el["row_number"],
                    "identifier": el["identifier"],
                    "error_message": el["error_message"],
                }
                for el in error_lines
            ])

        total_processed = len(data_rows)
        error_cnt = len(error_lines)
        success_cnt = created_cancels + updated_cancels

        summary_html = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 13px;">
            <div style="display: flex; gap: 15px; margin-bottom: 15px;">
                <div style="flex: 1; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">Total Rows</div>
                    <div style="font-size: 22px; font-weight: bold; color: #0f172a; margin-top: 4px;">{total_processed}</div>
                </div>
                <div style="flex: 1; background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #16a34a; font-weight: 600;">Created</div>
                    <div style="font-size: 22px; font-weight: bold; color: #16a34a; margin-top: 4px;">{created_cancels}</div>
                </div>
                <div style="flex: 1; background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #2563eb; font-weight: 600;">Updated</div>
                    <div style="font-size: 22px; font-weight: bold; color: #2563eb; margin-top: 4px;">{updated_cancels}</div>
                </div>
                <div style="flex: 1; background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #dc2626; font-weight: 600;">Failed</div>
                    <div style="font-size: 22px; font-weight: bold; color: #dc2626; margin-top: 4px;">{error_cnt}</div>
                </div>
            </div>
        </div>
        """

        self.write({
            "state": "done",
            "total_records": total_processed,
            "created_cancels": created_cancels,
            "updated_cancels": updated_cancels,
            "error_count": error_cnt,
            "result_summary": summary_html,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.cancel.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_reset(self):
        """Resets the wizard to upload another file."""
        self.ensure_one()
        self.write({
            "state": "draft",
            "import_file": False,
            "file_name": False,
            "total_records": 0,
            "created_cancels": 0,
            "updated_cancels": 0,
            "error_count": 0,
            "result_summary": False,
            "error_line_ids": [(5, 0, 0)],
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.cancel.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # File Reading & Header Mapping
    # ──────────────────────────────────────────────────────────────────────────

    def _read_excel_rows(self, file_bytes):
        """Reads rows from an Excel file (.xlsx, .xls)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to read Excel files."))

        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            ws = wb.active
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([cell if cell is not None else "" for cell in row])
            return rows
        except Exception as e:
            raise UserError(_("Error reading Excel file: %s") % str(e))

    def _read_csv_rows(self, file_bytes):
        """Reads rows from a CSV file (.csv)."""
        try:
            content = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                content = file_bytes.decode("latin1")
            except Exception as e:
                raise UserError(_("Could not decode CSV file: %s") % str(e))

        delimiter = self.csv_delimiter or ","
        reader = csv.reader(io.StringIO(content), delimiter=delimiter)
        return [row for row in reader]

    def _map_headers(self, header_row):
        """Maps column indices to field keys based on normalized header names."""
        col_map = {
            "student_id": None,
            "registration_no": None,
            "semester_type": None,
            "semester": None,
            "semester_year": None,
            "from_date": None,
            "to_date": None,
            "hall": None,
            "level": None,
            "room": None,
            "state": None,
            "cancel_reason": None,
            "cancel_date": None,
        }

        aliases = {
            "student_id": ["studentid", "student_id", "id", "sid"],
            "registration_no": ["studentregistartionno", "studentregistrationno", "registrationno", "regno", "reg_no", "registration_no"],
            "semester_type": ["semestertype", "semester_type", "semtype", "type"],
            "semester": ["semester", "semester_id", "sem"],
            "semester_year": ["semesteryear", "semester_year", "year", "semyear"],
            "from_date": ["fromdate", "startdate", "from_date", "start_date", "from", "start"],
            "to_date": ["todate", "enddate", "to_date", "end_date", "to", "end"],
            "hall": ["hall", "sl", "sl_id", "building", "hallname"],
            "level": ["level", "floor", "level_id", "levelname"],
            "room": ["room", "room_id", "roomname", "seat"],
            "state": ["state", "status"],
            "cancel_reason": ["cancelreason", "cancellationreason", "reason", "cancel_reason"],
            "cancel_date": ["cancellationdate", "canceldate", "cancel_date", "date"],
        }

        for idx, col in enumerate(header_row):
            norm = self._normalize_header(col)
            for field_key, alias_list in aliases.items():
                if col_map[field_key] is None and norm in alias_list:
                    col_map[field_key] = idx
                    break

        # Fallback to positional mapping if key columns not matched
        if col_map["student_id"] is None and len(header_row) > 0:
            col_map["student_id"] = 0
        if col_map["registration_no"] is None and len(header_row) > 1:
            col_map["registration_no"] = 1
        if col_map["semester_type"] is None and len(header_row) > 2:
            col_map["semester_type"] = 2
        if col_map["semester"] is None and len(header_row) > 3:
            col_map["semester"] = 3
        if col_map["semester_year"] is None and len(header_row) > 4:
            col_map["semester_year"] = 4
        if col_map["from_date"] is None and len(header_row) > 5:
            col_map["from_date"] = 5
        if col_map["to_date"] is None and len(header_row) > 6:
            col_map["to_date"] = 6
        if col_map["hall"] is None and len(header_row) > 7:
            col_map["hall"] = 7
        if col_map["level"] is None and len(header_row) > 8:
            col_map["level"] = 8
        if col_map["room"] is None and len(header_row) > 9:
            col_map["room"] = 9
        if col_map["state"] is None and len(header_row) > 10:
            col_map["state"] = 10
        if col_map["cancel_reason"] is None and len(header_row) > 11:
            col_map["cancel_reason"] = 11
        if col_map["cancel_date"] is None and len(header_row) > 12:
            col_map["cancel_date"] = 12

        return col_map


class DslHallCancelImportErrorLine(models.TransientModel):
    _name = "dsl.hall.cancel.import.error.line"
    _description = "Hall Allocation Cancel Import Error Detail"
    _order = "row_number asc"

    wizard_id = fields.Many2one(
        "dsl.hall.cancel.import.wizard",
        string="Import Wizard",
        required=True,
        ondelete="cascade",
    )
    row_number = fields.Integer(string="Row #")
    identifier = fields.Char(string="Student / Identifier")
    error_message = fields.Text(string="Error Description")
