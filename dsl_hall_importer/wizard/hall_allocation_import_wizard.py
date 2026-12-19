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


class DslHallAllocationImportWizard(models.TransientModel):
    _name = "dsl.hall.allocation.import.wizard"
    _description = "Hall Allocation Data Import Wizard"

    import_file = fields.Binary(
        string="Import File",
        required=True,
        help="Upload the Excel (.xlsx, .xls) or CSV (.csv) file containing student hall allocations."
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
        help="If enabled, existing active allocations for the same student will be updated instead of raising duplicate errors."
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
    created_allocations = fields.Integer(string="Allocations Created", readonly=True)
    updated_allocations = fields.Integer(string="Allocations Updated", readonly=True)
    created_invoices = fields.Integer(string="Invoices Created", readonly=True)
    error_count = fields.Integer(string="Rows with Errors", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)

    error_line_ids = fields.One2many(
        "dsl.hall.allocation.import.error.line",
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
        ]
        sample_rows = [
            [
                "2426205101903",
                "262-15-903",
                "Tri-semester",
                "Fall",
                "2026",
                "12/08/2026",
                "01/09/2030",
                "Yunus Khan Scholar Garden- 01 (BLOCK-A)",
                "Level 2",
                "W-203",
                "provost_approved",
            ]
        ]
        return headers, sample_rows

    def action_download_template_excel(self):
        """Generates and downloads a demo Excel template (.xlsx)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to generate Excel templates."))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Hall Allocation Template"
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
        for row_idx, sample in enumerate(sample_rows, start=2):
            ws.append(sample)
            ws.row_dimensions[row_idx].height = 22
            for col_idx in range(1, len(sample) + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = data_font
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center")

        # Column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

        output = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_hall_allocation_import_template.xlsx",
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
        writer = csv.writer(output, delimiter=",")
        writer.writerow(headers)
        for sample in sample_rows:
            writer.writerow(sample)
        file_data = base64.b64encode(output.getvalue().encode("utf-8-sig"))

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_hall_allocation_import_template.csv",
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
        """Cleans strings, converting floats/ints cleanly."""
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

    def _parse_date(self, val, raise_if_invalid=False):
        """Parses various date representations into a python date object.
        Returns False if invalid format and raise_if_invalid is False.
        """
        if not val:
            return False
        if isinstance(val, date):
            return val
        if isinstance(val, datetime):
            return val.date()

        val_str = str(val).strip()
        if not val_str:
            return False

        date_formats = [
            "%d/%m/%Y",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%m/%d/%Y",
            "%d.%m.%Y",
            "%Y/%m/%d",
            "%d/%m/%y",
            "%d-%m-%y",
        ]
        for fmt in date_formats:
            try:
                return datetime.strptime(val_str, fmt).date()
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
            raise ValueError(_("Invalid date format: '%s'. Expected format: DD/MM/YYYY or YYYY-MM-DD.") % val_str)
        return False

    def _normalize_header(self, header):
        """Normalizes header string for robust matching."""
        if not header:
            return ""
        h = str(header).lower().strip()
        h = re.sub(r"[^a-z0-9]", "", h)
        return h

    def _resolve_booking_type_id(self, year):
        """Return the dsl.hall.booking.type id matching the year-range rule.

        Rules:
            2000 – 2022  →  code = 'normal_2022'
            2023 – 2025  →  code = 'normal_2023_2025'
            2026+        →  code = 'normal_2026'

        Falls back to searching by any booking type whose code starts with
        'normal' if the exact code is not found.
        """
        try:
            y = int(year)
        except (TypeError, ValueError):
            y = date.today().year

        if y <= 2022:
            target_code = 'normal_2022'
        elif y <= 2025:
            target_code = 'normal_2023_2025'
        else:
            target_code = 'normal_2026'

        BookingType = self.env['dsl.hall.booking.type'].sudo().with_context(active_test=False)
        bt = BookingType.search([('code', '=', target_code)], limit=1)
        if not bt:
            # Fallback: any booking type whose code starts with 'normal'
            bt = BookingType.search([('code', 'like', 'normal')], limit=1)
        if not bt:
            # Last resort: first booking type available
            bt = BookingType.search([], limit=1)
        return bt.id if bt else False

    def _normalize_state(self, val):
        """Maps state string to valid dsl.sl.allocation.request state."""
        if not val:
            return "provost_approved"
        v = str(val).lower().strip()
        if "provost" in v or "approved" in v or "allocated" in v:
            return "provost_approved"
        elif "account" in v:
            return "accounts_recommended"
        elif "recommend" in v or "hall" in v or "sl" in v:
            return "sl_recommended"
        elif "submit" in v:
            return "submitted"
        elif "request" in v or "draft" in v:
            return "requested"
        elif "cancel" in v:
            return "cancelled"
        elif "deallocat" in v:
            return "deallocated"
        return "provost_approved"

    def _calculate_semester_dates(self, semester, year_val):
        """Calculates start_date and end_date using dsl.sl.allocation.request._onchange_semester_dates."""
        if not semester:
            return False, False
        try:
            Allocation = self.env["dsl.sl.allocation.request"].sudo()
            try:
                clean_year = str(int(float(str(year_val).strip()))) if year_val else str(date.today().year)
            except (ValueError, TypeError):
                clean_year = str(date.today().year)

            temp_alloc = Allocation.new({
                "semester_id": semester.id,
                "semester_year": clean_year,
            })
            temp_alloc._onchange_semester_dates()
            start_d = temp_alloc.start_date or False
            end_d = temp_alloc.end_date or False
            if start_d and end_d:
                return start_d, end_d
        except Exception as e:
            _logger.warning("Failed executing _onchange_semester_dates on Allocation.new: %s", e)

        # Fallback to direct calculation if _onchange_semester_dates didn't set both
        month_map = {
            "january": 1, "february": 2, "march": 3, "april": 4,
            "may": 5, "june": 6, "july": 7, "august": 8,
            "september": 9, "october": 10, "november": 11, "december": 12
        }
        try:
            year = int(float(str(year_val).strip())) if year_val else date.today().year
        except (ValueError, TypeError):
            year = date.today().year

        start_d = False
        end_d = False
        if semester.start_month:
            m = month_map.get(str(semester.start_month).lower(), 1)
            start_d = date(year, m, 1)
        if semester.end_month:
            m = month_map.get(str(semester.end_month).lower(), 12)
            last_day = calendar.monthrange(year, m)[1]
            end_d = date(year, m, last_day)

        return start_d, end_d

    def _ensure_student_user(self, student):
        """Ensures the student has a linked res.users record."""
        if student.user_id:
            return student.user_id

        email = (student.email or "").strip()
        mobile = (student.mobile or student.phone or "").strip()
        login = email or student.student_id_string or student.student_registration_no or f"student_{student.id}"

        user = self.env["res.users"].sudo().search([("login", "=ilike", login)], limit=1)
        if not user and email:
            user = self.env["res.users"].sudo().search([("login", "=ilike", email)], limit=1)

        if not user:
            portal_group = self.env.ref("base.group_portal", raise_if_not_found=False)
            user_vals = {
                "name": student.name or login,
                "login": login,
                "email": email or False,
                "company_id": student.company_id.id if student.company_id else self.env.company.id,
            }
            if portal_group:
                user_vals["groups_id"] = [(6, 0, [portal_group.id])]
            if mobile:
                user_vals["password"] = mobile
            elif student.student_registration_no:
                user_vals["password"] = student.student_registration_no
            else:
                user_vals["password"] = "123456"

            user = self.env["res.users"].sudo().create(user_vals)

        student.sudo().write({"user_id": user.id})
        return user

    # ──────────────────────────────────────────────────────────────────────────
    # Main Import Logic
    # ──────────────────────────────────────────────────────────────────────────

    def action_import(self):
        """Processes the uploaded Excel or CSV allocation file row by row."""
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

        created_allocations = 0
        updated_allocations = 0
        created_invoices = 0
        error_lines = []

        Student = self.env["dsl.student"].sudo()
        Sl = self.env["dsl.sl"].sudo()
        Level = self.env["dsl.level"].sudo()
        Room = self.env["dsl.room"].sudo()
        SemesterType = self.env["dsl.semester.type"].sudo()
        Semester = self.env["dsl.semester"].sudo()
        Allocation = self.env["dsl.sl.allocation.request"].sudo()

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
            hall_name = self._clean_str(row_data.get("hall"))
            level_name = self._clean_str(row_data.get("level"))
            room_name = self._clean_str(row_data.get("room"))
            state_raw = self._clean_str(row_data.get("state"))

            row_identifier = student_id_val or student_reg_val or f"Row {idx}"

            try:
                with self.env.cr.savepoint():
                    # 1. Search Student
                    if not student_id_val and not student_reg_val:
                        raise ValidationError(_("Missing required Student ID or Student Registration No."))

                    student = False
                    if student_id_val:
                        student = Student.search([("student_id_string", "=", student_id_val), ("active", "in", [True,False])], limit=1)
                    if not student and student_reg_val:
                        student = Student.search([("student_registration_no", "=", student_reg_val), ("active", "in", [True,False])], limit=1)

                    if not student:
                        raise ValidationError(_("Student with ID '%s' or Reg No '%s' not found.") % (student_id_val or "N/A", student_reg_val or "N/A"))

                    # 2. Semester Type & Semester
                    if not sem_type_val:
                        raise ValidationError(_("Missing required field 'Semester Type'."))
                    sem_type = SemesterType.search([
                        "|",
                        ("name", "=ilike", sem_type_val),
                        ("code", "=ilike", sem_type_val)
                    ], limit=1)
                    if not sem_type:
                        raise ValidationError(_("Semester Type '%s' does not exist in the system.") % sem_type_val)

                    if not semester_val:
                        raise ValidationError(_("Missing required field 'Semester'."))
                    semester = Semester.search([
                        ("name", "=ilike", semester_val),
                        ("semester_type_id", "=", sem_type.id)
                    ], limit=1)
                    if not semester:
                        semester = Semester.search([("name", "=ilike", semester_val)], limit=1)
                    if not semester:
                        raise ValidationError(_("Semester '%s' for Semester Type '%s' does not exist.") % (semester_val, sem_type.name))

                    # 3. Facility Search (Hall -> Level -> Room)
                    if not hall_name:
                        raise ValidationError(_("Missing required field 'Hall'."))
                    hall = Sl.search([("name", "=ilike", hall_name)], limit=1)
                    if not hall:
                        raise ValidationError(_("Hall '%s' not found.") % hall_name)

                    if not level_name:
                        raise ValidationError(_("Missing required field 'Level'."))
                    level = Level.search([
                        ("name", "=ilike", level_name),
                        ("sl_id", "=", hall.id)
                    ], limit=1)
                    if not level:
                        raise ValidationError(_("Level '%s' not found in Hall '%s'.") % (level_name, hall.name))

                    if not room_name:
                        raise ValidationError(_("Missing required field 'Room'."))
                    room = Room.search([
                        ("name", "=ilike", room_name),
                        ("level_id", "=", level.id),
                        ("sl_id", "=", hall.id)
                    ], limit=1)
                    if not room:
                        raise ValidationError(_("Room '%s' not found in Level '%s' of Hall '%s'.") % (room_name, level.name, hall.name))

                    # 4. Dates
                    start_date = False
                    end_date = False
                    dates_invalid_or_missing = False

                    if from_date_raw:
                        start_date = self._parse_date(from_date_raw, raise_if_invalid=False)
                        if not start_date:
                            dates_invalid_or_missing = True
                    else:
                        dates_invalid_or_missing = True

                    if to_date_raw:
                        end_date = self._parse_date(to_date_raw, raise_if_invalid=False)
                        if not end_date:
                            dates_invalid_or_missing = True
                    else:
                        dates_invalid_or_missing = True

                    # If from_date or to_date has invalid date format or is missing,
                    # run _onchange_semester_dates from dsl.sl.allocation.request model
                    if dates_invalid_or_missing or not start_date or not end_date:
                        calc_start, calc_end = self._calculate_semester_dates(semester, sem_year_val)
                        if not start_date:
                            start_date = calc_start
                        if not end_date:
                            end_date = calc_end

                    # 5. Resolve Booking Type ID from year and State
                    # Determine the year: prefer semester_year column;
                    # fall back to the year extracted from from_date.
                    effective_year = sem_year_val
                    if not effective_year and start_date:
                        effective_year = str(start_date.year)
                    if not effective_year:
                        effective_year = str(date.today().year)

                    booking_type_id = self._resolve_booking_type_id(effective_year)
                    target_state = self._normalize_state(state_raw)

                    # Prepare values dictionary
                    alloc_vals = {
                        "student_id": student.id,
                        "booking_type_id": booking_type_id,
                        "semester_type_id": sem_type.id,
                        "semester_id": semester.id,
                        "semester_year": sem_year_val or str(date.today().year),
                        "start_date": start_date,
                        "end_date": end_date,
                        "sl_id": hall.id,
                        "level_id": level.id,
                        "room_id": room.id,
                        "state": target_state,
                    }

                    # Calculate costing from room type rent entries
                    calc_rent_cost = 0.0
                    calc_reg_cost = 0.0
                    if room and room.room_type_id:
                        calc_reg_cost = room.room_type_id.registration_fee or 0.0
                        rent_ids = room.room_type_id.rent_ids
                        if rent_ids and booking_type_id:
                            matched_lines = False
                            if sem_type:
                                matched_lines = rent_ids.filtered(
                                    lambda r: r.booking_type_id.id == booking_type_id and r.semester_type_id.id == sem_type.id
                                )
                            if not matched_lines:
                                matched_lines = rent_ids.filtered(
                                    lambda r: r.booking_type_id.id == booking_type_id and not r.semester_type_id
                                )
                            if matched_lines:
                                calc_rent_cost = matched_lines[0].amount

                    alloc_vals["rent_cost"] = calc_rent_cost
                    alloc_vals["registration_cost"] = calc_reg_cost

                    if target_state == "provost_approved":
                        alloc_vals.update({
                            "provost_approve_status": "approved",
                            "provost_approve_date": start_date or fields.Date.today(),
                            "sl_recommend_status": "recommended",
                            "sl_recommend_date": start_date or fields.Date.today(),
                            "accounts_recommend_status": "recommended",
                            "accounts_recommend_date": start_date or fields.Date.today(),
                        })

                    # Check for existing active allocation for this student
                    existing_alloc = Allocation.search([
                        ("student_id", "=", student.id),
                        ("state", "in", ["requested", "submitted", "sl_recommended", "accounts_recommended", "provost_approved"])
                    ], limit=1)

                    if existing_alloc:
                        if self.update_existing:
                            existing_alloc.write(alloc_vals)
                            alloc_record = existing_alloc
                            updated_allocations += 1
                        else:
                            raise ValidationError(_("Student '%s' already has an active allocation request.") % student.name)
                    else:
                        alloc_record = Allocation.create(alloc_vals)
                        created_allocations += 1

                    # 5b. Refresh and persist computed costing fields (rent_cost, registration_cost)
                    # and ensure _onchange_semester_dates is executed if dates were invalid/missing
                    if dates_invalid_or_missing or not alloc_record.start_date or not alloc_record.end_date:
                        alloc_record._onchange_semester_dates()
                        if not alloc_record.start_date and start_date:
                            alloc_record.start_date = start_date
                        if not alloc_record.end_date and end_date:
                            alloc_record.end_date = end_date
                        alloc_record.sudo()._write({
                            "start_date": alloc_record.start_date,
                            "end_date": alloc_record.end_date,
                        })

                    alloc_record._compute_costing()
                    final_rent = alloc_record.rent_cost or calc_rent_cost
                    final_reg = alloc_record.registration_cost or calc_reg_cost
                    alloc_record.sudo()._write({
                        "rent_cost": final_rent,
                        "registration_cost": final_reg,
                    })

                    # 6. Ensure student portal user and add to room.allocated_user_ids
                    user = self._ensure_student_user(student)
                    if user and room:
                        if user.id not in room.allocated_user_ids.ids:
                            room.sudo().write({"allocated_user_ids": [(4, user.id)]})

                    # 7. Force student (and linked user/partner) active=True
                    #    An allocated student must always be active.
                    student_ctx = student.with_context(active_test=False)
                    if not student_ctx.active:
                        student_ctx.sudo().write({"active": True})
                        _logger.info(
                            "Row %s: student '%s' forced active=True (has allocation).",
                            idx, student.name,
                        )

                    # Reactivate linked user if inactive
                    user_rec = student_ctx.user_id
                    if user_rec and not user_rec.with_context(active_test=False).active:
                        self.env.flush_all()
                        self.env.invalidate_all()
                        user_rec.with_context(active_test=False).sudo()._write({"active": True})
                        _logger.info(
                            "Row %s: reactivated user '%s' (student has allocation).",
                            idx, user_rec.login,
                        )

                    # Reactivate linked partner if inactive
                    partner_rec = student_ctx.partner_id
                    if partner_rec and not partner_rec.with_context(active_test=False).active:
                        self.env.flush_all()
                        self.env.invalidate_all()
                        partner_rec.with_context(active_test=False).sudo()._write({"active": True})
                        _logger.info(
                            "Row %s: reactivated partner '%s' (student has allocation).",
                            idx, partner_rec.name,
                        )

            except Exception as e:
                err_msg = str(e).strip()
                _logger.warning("Error importing row %s (%s): %s", idx, row_identifier, err_msg)
                error_lines.append((0, 0, {
                    "row_number": idx,
                    "student_identifier": row_identifier,
                    "hall_name": hall_name or _("N/A"),
                    "room_name": room_name or _("N/A"),
                    "error_message": err_msg,
                }))

        total_processed = len(data_rows)

        summary_parts = []
        if created_allocations > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_allocations}</strong> new Hall Allocation(s) created.</li>")
        if updated_allocations > 0:
            summary_parts.append(f"<li style='color: #2563eb;'><strong>{updated_allocations}</strong> existing Hall Allocation(s) updated.</li>")
        if len(error_lines) > 0:
            summary_parts.append(f"<li style='color: #dc2626;'><strong>{len(error_lines)}</strong> row(s) encountered errors and were skipped.</li>")

        summary_html = f"""
        <div style="padding: 12px; border-radius: 8px; background-color: #f8fafc; border: 1px solid #e2e8f0; margin-bottom: 16px;">
            <h4 style="margin-top: 0; color: #1e293b;">Hall Allocation Import Summary</h4>
            <ul style="margin-bottom: 0; padding-left: 20px;">
                {''.join(summary_parts)}
            </ul>
        </div>
        """

        self.write({
            "state": "done",
            "total_records": total_processed,
            "created_allocations": created_allocations,
            "updated_allocations": updated_allocations,
            "created_invoices": created_invoices,
            "error_count": len(error_lines),
            "result_summary": summary_html,
            "error_line_ids": error_lines,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.allocation.import.wizard",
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
        """Maps spreadsheet column positions to allocation field keys based on header names."""
        mapping = {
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
        }

        for idx, col in enumerate(header_row):
            norm = self._normalize_header(col)
            if not norm:
                continue

            if norm in ("studentid", "student_id", "id", "studentidstring", "studentidno"):
                mapping["student_id"] = idx
            elif norm in ("studentregistartionno", "studentregistrationno", "registrationno", "regno", "registration"):
                mapping["registration_no"] = idx
            elif norm in ("semestertype", "semtype", "type"):
                mapping["semester_type"] = idx
            elif norm in ("semester", "sem"):
                mapping["semester"] = idx
            elif norm in ("semesteryear", "year", "sessionyear"):
                mapping["semester_year"] = idx
            elif norm in ("fromdate", "startdate", "from", "start"):
                mapping["from_date"] = idx
            elif norm in ("todate", "enddate", "to", "end"):
                mapping["to_date"] = idx
            elif norm in ("hall", "building", "hallname", "buildingname"):
                mapping["hall"] = idx
            elif norm in ("level", "floor", "levelname", "floorname"):
                mapping["level"] = idx
            elif norm in ("room", "roomno", "roomname", "roomnumber"):
                mapping["room"] = idx
            elif norm in ("state", "status", "allocationstatus"):
                mapping["state"] = idx

        return mapping

    def action_reset(self):
        """Resets the wizard to upload another file."""
        self.ensure_one()
        self.write({
            "state": "draft",
            "import_file": False,
            "file_name": False,
            "total_records": 0,
            "created_allocations": 0,
            "updated_allocations": 0,
            "created_invoices": 0,
            "error_count": 0,
            "result_summary": False,
            "error_line_ids": [(5, 0, 0)],
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.allocation.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class DslHallAllocationImportErrorLine(models.TransientModel):
    _name = "dsl.hall.allocation.import.error.line"
    _description = "Hall Allocation Import Error Line"
    _order = "row_number asc"

    wizard_id = fields.Many2one(
        "dsl.hall.allocation.import.wizard",
        string="Import Wizard",
        ondelete="cascade"
    )
    row_number = fields.Integer(string="Row #")
    student_identifier = fields.Char(string="Student ID / Reg No")
    hall_name = fields.Char(string="Hall / Building")
    room_name = fields.Char(string="Room")
    error_message = fields.Text(string="Error Details")
