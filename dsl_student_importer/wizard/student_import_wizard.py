# -*- coding: utf-8 -*-
import io
import csv
import base64
import re
import logging
from datetime import datetime, date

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


class DslStudentImportWizard(models.TransientModel):
    _name = "dsl.student.import.wizard"
    _description = "Student Bulk Importer Wizard"

    import_file = fields.Binary(
        string="Upload File",
        help="Upload an Excel (.xlsx, .xls) or CSV (.csv) file."
    )
    file_name = fields.Char(string="File Name")
    file_type = fields.Selection(
        [
            ("auto", "Auto Detect (Recommended)"),
            ("excel", "Excel (.xlsx, .xls)"),
            ("csv", "CSV (.csv)"),
        ],
        string="File Format",
        default="auto",
        required=True
    )
    csv_delimiter = fields.Selection(
        [
            (",", "Comma (,)"),
            (";", "Semicolon (;)"),
            ("\t", "Tab (\\t)"),
        ],
        string="CSV Delimiter",
        default=","
    )
    update_existing = fields.Boolean(
        string="Update Existing Students",
        default=True,
        help="If checked, existing students matched by Student ID, Registration No., or Email will be updated with new data."
    )
    batch_size = fields.Integer(
        string="Batch Size",
        default=200,
        help="Number of rows to process per batch. Larger batches are faster but may time out. Recommended: 100–200."
    )
    create_portal_users = fields.Boolean(
        string="Create Portal Users",
        default=False,
        help="If checked, a portal user (login=email, password=mobile) and partner will be created/linked for each student. "
             "WARNING: This is very slow for large imports (200+ rows). Leave unchecked for bulk imports and create users separately."
    )

    # State & Results
    state = fields.Selection(
        [
            ("draft", "Upload"),
            ("done", "Result"),
        ],
        string="Status",
        default="draft"
    )
    total_records = fields.Integer(string="Total Rows Processed", readonly=True)
    created_count = fields.Integer(string="Created", readonly=True)
    updated_count = fields.Integer(string="Updated", readonly=True)
    error_count = fields.Integer(string="Failed Rows", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)
    error_line_ids = fields.One2many(
        "dsl.student.import.error.line",
        "wizard_id",
        string="Error Details",
        readonly=True
    )

    # ──────────────────────────────────────────────────────────────────────────
    # Template Generation Actions
    # ──────────────────────────────────────────────────────────────────────────

    @api.model
    def _get_template_headers_and_sample(self):
        """Returns standard headers and a sample row matching the template specification."""
        headers = [
            "Student Name",
            "Student ID",
            "Student Registartion No.",
            "Mobile",
            "Email",
            "Date of Birth",
            "Address",
            "Country",
            "Semester Type",
            "Semester",
            "Semester Year",
            "Active / Inactive",
            "Is Alumni",
        ]
        sample_row = [
            "Md. Mayeed Islam",
            "2426205101903",
            "262-15-903",
            "01316646789",
            "262-15-903@diu.edu.bd",
            "01/04/2007",
            "Thana road, Mohanganj, mymenshing",
            "Bangladesh",
            "Bi-Semester",
            "Spring",
            "2025",
            "Yes",
            "No",
        ]
        return headers, sample_row

    def action_download_template_excel(self):
        """Generates and downloads a formatted sample Excel template (.xlsx)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("The 'openpyxl' library is required to generate Excel files."))

        headers, sample = self._get_template_headers_and_sample()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Student Import Template"

        # Styling
        cyan_fill = PatternFill(start_color="00E5FF", end_color="00E5FF", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="000000")
        data_font = Font(name="Calibri", size=11)
        thin_border = Border(
            left=Side(style="thin", color="CCCCCC"),
            right=Side(style="thin", color="CCCCCC"),
            top=Side(style="thin", color="CCCCCC"),
            bottom=Side(style="thin", color="CCCCCC"),
        )

        ws.append(headers)
        ws.append(sample)

        # Style header row
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = cyan_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border

        # Style sample data row
        for col_idx in range(1, len(sample) + 1):
            cell = ws.cell(row=2, column=col_idx)
            cell.font = data_font
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

        # Auto column width
        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

        output = io.BytesIO()
        wb.save(output)
        file_data = base64.b64encode(output.getvalue())

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_student_import_template.xlsx",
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
        headers, sample = self._get_template_headers_and_sample()

        output = io.StringIO()
        writer = csv.writer(output, delimiter=",")
        writer.writerow(headers)
        writer.writerow(sample)
        file_data = base64.b64encode(output.getvalue().encode("utf-8-sig"))

        attachment = self.env["ir.attachment"].create({
            "name": "dsl_student_import_template.csv",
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

    def _split_full_name(self, full_name):
        """Splits full name string into (first_name, middle_name, last_name)."""
        if not full_name:
            return "", "", ""
        parts = str(full_name).strip().split()
        if len(parts) == 1:
            return parts[0], "", ""
        elif len(parts) == 2:
            return parts[0], "", parts[1]
        else:
            return parts[0], " ".join(parts[1:-1]), parts[-1]

    def _parse_date(self, val):
        """Parses diverse date formats into a standard Python date object."""
        if not val:
            return False
        if isinstance(val, date):
            return val
        if isinstance(val, datetime):
            return val.date()

        val_str = str(val).strip()
        # Common date patterns — M/D/YYYY listed first (matches Excel US-style dates like 8/19/2019)
        date_formats = [
            "%m/%d/%Y",
            "%d/%m/%Y",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d.%m.%Y",
            "%Y/%m/%d",
            "%m/%d/%y",
            "%d/%m/%y",
            "%d-%m-%y",
        ]
        for fmt in date_formats:
            try:
                parsed = datetime.strptime(val_str, fmt).date()
                # Reject obviously out-of-range years
                if 1900 <= parsed.year <= 2099:
                    return parsed
            except ValueError:
                continue

        # Handle numeric/Excel serial format if passed as string/float
        try:
            val_float = float(val_str)
            if OPENPYXL_AVAILABLE:
                from openpyxl.utils.datetime import from_excel
                dt = from_excel(val_float)
                if isinstance(dt, (datetime, date)):
                    result = dt if isinstance(dt, date) else dt.date()
                    if 1900 <= result.year <= 2099:
                        return result
        except (ValueError, TypeError):
            pass

        _logger.warning("Unrecognised date value '%s' — date of birth will be skipped.", val_str)
        return False

    def _parse_boolean(self, val, default=True):
        """Parses yes/no/true/false/1/0 into a boolean value."""
        if val is None or val is False or val == "":
            return default
        if isinstance(val, bool):
            return val
        val_str = str(val).strip().lower()
        if val_str in ("yes", "y", "true", "1", "active", "t"):
            return True
        if val_str in ("no", "n", "false", "0", "inactive", "f"):
            return False
        return default

    def _clean_str(self, val):
        """Cleans and strips strings, handling floats/integers seamlessly."""
        if val is None or val is False:
            return ""
        if isinstance(val, float) and val.is_integer():
            return str(int(val)).strip()
        return str(val).strip()

    def _normalize_header(self, header):
        """Normalizes header string for robust matching."""
        if not header:
            return ""
        # Remove punctuation, extra spaces and lowercase
        h = str(header).lower().strip()
        h = re.sub(r'[^a-z0-9]', '', h)
        return h

    def _sync_student_user_and_partner(self, student):
        """Automatically creates or links portal user and partner for the student.

        Logic:
        1. If email is present, search res.users by login (email).
           - FOUND    → reuse existing user; take partner from user.partner_id.
           - NOT FOUND → create a new portal user (Odoo auto-creates the partner).
        2. If no email, fall back to a standalone partner create/update.
        3. Finally, write user_id / partner_id on the student record if changed.
        """
        if not student:
            return

        email = (student.email or "").strip()
        mobile = (student.mobile or student.phone or "").strip()
        student_name = student.name or email or f"Student {student.student_id_string or student.id}"

        partner = False
        user = False

        if email:
            # ── Step 1: Search existing user by email (login) ──────────────────
            existing_user = self.env["res.users"].sudo().search(
                [("login", "=ilike", email)], limit=1
            )

            if existing_user:
                # Reuse the existing user and its linked partner
                user = existing_user
                partner = existing_user.partner_id

                # Update partner contact info to keep it in sync
                partner_update = {
                    "name": student_name,
                    "mobile": mobile or partner.mobile or False,
                    "phone": student.phone or mobile or partner.phone or False,
                    "street": student.street or partner.street or False,
                    "country_id": (
                        student.country_id.id if student.country_id
                        else partner.country_id.id if partner.country_id
                        else False
                    ),
                }
                if "sl_partner_type" in self.env["res.partner"]._fields:
                    partner_update["sl_partner_type"] = "student"
                partner.sudo().write(partner_update)

            else:
                # ── Step 2: Create new portal user (Odoo auto-creates partner) ──
                portal_group = self.env.ref("base.group_portal", raise_if_not_found=False)
                user_vals = {
                    "name": student_name,
                    "login": email,
                    "email": email,
                    "company_id": student.company_id.id if student.company_id else self.env.company.id,
                }
                if portal_group:
                    user_vals["groups_id"] = [(6, 0, [portal_group.id])]
                if mobile:
                    user_vals["password"] = mobile

                # no_reset_password=True suppresses the "New User Invite" email
                # which requires auth_signup module (signup_url attribute).
                user = self.env["res.users"].sudo().with_context(no_reset_password=True).create(user_vals)
                partner = user.partner_id

                # Enrich the auto-created partner with student address/contact data
                partner_extra = {
                    "mobile": mobile or False,
                    "phone": student.phone or mobile or False,
                    "street": student.street or False,
                    "country_id": student.country_id.id if student.country_id else False,
                }
                if "sl_partner_type" in self.env["res.partner"]._fields:
                    partner_extra["sl_partner_type"] = "student"
                partner.sudo().write(partner_extra)

        else:
            # ── Step 3: No email — manage partner only ─────────────────────────
            partner = student.partner_id
            if not partner:
                partner = self.env["res.partner"].sudo().search(
                    [("name", "=ilike", student_name)], limit=1
                )

            partner_vals = {
                "name": student_name,
                "mobile": mobile or False,
                "phone": student.phone or mobile or False,
                "street": student.street or False,
                "country_id": student.country_id.id if student.country_id else False,
                "company_id": student.company_id.id if student.company_id else self.env.company.id,
            }
            if "sl_partner_type" in self.env["res.partner"]._fields:
                partner_vals["sl_partner_type"] = "student"

            if partner:
                partner.sudo().write(partner_vals)
            else:
                partner = self.env["res.partner"].sudo().create(partner_vals)

        # ── Step 4: Link user_id / partner_id back to the student ──────────────
        update_vals = {}
        if partner and student.partner_id != partner:
            update_vals["partner_id"] = partner.id
        if user and student.user_id != user:
            update_vals["user_id"] = user.id

        if update_vals:
            student.sudo().write(update_vals)

        # ── Step 5: Sync user.active with student.active ───────────────────────
        # If student is inactive, deactivate the portal user too.
        # Use active_test=False context so Odoo doesn't filter out already-inactive records.
        if user:
            student_active = student.active
            if user.with_context(active_test=False).active != student_active:
                user.with_context(active_test=False).sudo().write({"active": student_active})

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
            # Fallback auto-detection by attempting Excel open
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

        created_count = 0
        updated_count = 0
        error_lines = []

        Student = self.env["dsl.student"].sudo()

        # ── Pre-load lookup caches ─────────────────────────────────────────────
        # Load ALL countries, semester types, and semesters into Python dicts
        # ONCE before the loop. This eliminates O(n) DB round-trips for 800+
        # rows and keeps the whole import in a single fast transaction.
        _logger.info("Student import: building lookup caches...")

        # Country cache: name.lower() and code.lower() → country_id
        country_cache = {}
        for c in self.env["res.country"].sudo().search([]):
            country_cache[c.name.lower()] = c.id
            if c.code:
                country_cache[c.code.lower()] = c.id

        # Semester type cache: name.lower() and code.lower() → sem_type_id
        sem_type_cache = {}
        for st in self.env["dsl.semester.type"].sudo().search([]):
            sem_type_cache[st.name.lower()] = st.id
            if hasattr(st, "code") and st.code:
                sem_type_cache[st.code.lower()] = st.id

        # Semester cache: (name.lower(), sem_type_id) → semester_id
        # Also build (name.lower(), False) as fallback
        semester_cache = {}  # (base_name, sem_type_id_or_False) → semester_id
        for s in self.env["dsl.semester"].sudo().search([]):
            key_with_type = (s.name.lower(), s.semester_type_id.id if s.semester_type_id else False)
            key_no_type = (s.name.lower(), False)
            semester_cache[key_with_type] = s.id
            if key_no_type not in semester_cache:
                semester_cache[key_no_type] = s.id

        _logger.info(
            "Caches ready: %s countries, %s semester types, %s semesters",
            len(country_cache), len(sem_type_cache), len(semester_cache),
        )

        # ── Batch Processing (logical grouping, NO intermediate commits) ───────
        # Rows are split into logical batches purely for progress logging.
        # All processing happens in one transaction to prevent wizard GC issues.
        batch_size = max(1, self.batch_size or 200)
        total_rows = len(data_rows)
        total_batches = (total_rows + batch_size - 1) // batch_size

        _logger.info(
            "Student import started: %s rows, batch_size=%s, total_batches=%s",
            total_rows, batch_size, total_batches,
        )

        for batch_num in range(total_batches):
            batch_start = batch_num * batch_size
            batch_end = min(batch_start + batch_size, total_rows)
            batch_rows = data_rows[batch_start:batch_end]

            _logger.info(
                "Processing batch %s/%s (rows %s–%s)",
                batch_num + 1, total_batches, batch_start + 2, batch_end + 1,
            )

            for row_offset, row in enumerate(batch_rows):
                # Spreadsheet row number (header=1, data starts at 2)
                idx = batch_start + row_offset + 2

                # Skip entirely blank rows
                if not any(row):
                    continue

                row_data = {}
                for field_key, col_idx in col_map.items():
                    if col_idx is not None and col_idx < len(row):
                        row_data[field_key] = row[col_idx]
                    else:
                        row_data[field_key] = None

                student_name = self._clean_str(row_data.get("name"))
                student_id = self._clean_str(row_data.get("student_id"))
                registration_no = self._clean_str(row_data.get("registration_no"))
                email = self._clean_str(row_data.get("email"))
                mobile = self._clean_str(row_data.get("mobile"))
                address = self._clean_str(row_data.get("address"))
                country_val = self._clean_str(row_data.get("country"))
                sem_type_val = self._clean_str(row_data.get("semester_type"))
                semester_val = self._clean_str(row_data.get("semester"))
                sem_year_val = self._clean_str(row_data.get("semester_year"))
                dob_val = row_data.get("date_of_birth")
                active_val = row_data.get("active")
                alumni_val = row_data.get("is_alumni")

                row_identifier = student_id or registration_no or email or student_name or f"Row {idx}"

                try:
                    with self.env.cr.savepoint():
                        if not student_name:
                            raise ValidationError(_("Missing required field 'Student Name'."))

                        first_name, middle_name, last_name = self._split_full_name(student_name)

                        # Parse Date of Birth — skip silently on bad/unrecognised values
                        parsed_dob = False
                        if dob_val:
                            try:
                                parsed_dob = self._parse_date(dob_val)
                            except Exception:
                                _logger.warning(
                                    "Row %s: unrecognised date of birth value '%s' — field skipped.",
                                    idx, dob_val
                                )
                                parsed_dob = False

                        # ── Resolve Country (cache hit) ────────────────────────
                        country_id = False
                        if country_val:
                            country_id = (
                                country_cache.get(country_val.lower())
                                or country_cache.get(country_val.upper())
                                or False
                            )
                            if not country_id:
                                _logger.info("Country '%s' not found for row %s", country_val, idx)

                        # ── Resolve Semester Type (cache hit) ──────────────────
                        sem_type_id = False
                        if sem_type_val:
                            sem_type_id = (
                                sem_type_cache.get(sem_type_val.lower())
                                or False
                            )
                            if not sem_type_id:
                                raise ValidationError(
                                    _("Column 'Semester Type': value '%s' not found in the system (row %s).") % (sem_type_val, idx)
                                )

                        # ── Resolve Semester (cache hit) ───────────────────────
                        # Extract base name and optional type hint from parenthetical
                        # e.g. "Spring (Tri-Semester)" → base="Spring", hint="Tri-Semester"
                        semester_id = False
                        if semester_val:
                            paren_match = re.search(r'^(.*?)\s*\(([^)]+)\)\s*$', semester_val.strip())
                            if paren_match:
                                base_sem_name = paren_match.group(1).strip()
                                sem_type_hint = paren_match.group(2).strip()
                            else:
                                base_sem_name = semester_val.strip()
                                sem_type_hint = None

                            base_lower = base_sem_name.lower()

                            # Resolve hint to sem_type_id if not already resolved
                            hint_type_id = sem_type_id
                            if not hint_type_id and sem_type_hint:
                                hint_type_id = sem_type_cache.get(sem_type_hint.lower(), False)

                            # Try cache: (base_name, resolved_type_id)
                            semester_id = (
                                semester_cache.get((base_lower, hint_type_id))
                                or semester_cache.get((base_lower, False))
                                or False
                            )

                            if semester_id and not sem_type_id:
                                # Back-fill sem_type_id from matched semester
                                matched_key = next(
                                    (k for k, v in semester_cache.items() if v == semester_id and k[1]),
                                    None,
                                )
                                if matched_key:
                                    sem_type_id = matched_key[1]

                            if not semester_id:
                                hint_info = f", type='{sem_type_hint}'" if sem_type_hint else ""
                                raise ValidationError(
                                    _("Column 'Semester': value '%s' (searched as name='%s'%s) not found in the system (row %s).") % (
                                        semester_val, base_sem_name, hint_info, idx,
                                    )
                                )

                        # Active & Alumni booleans
                        is_active = self._parse_boolean(active_val, default=True)
                        is_alumni = self._parse_boolean(alumni_val, default=False)

                        # Prepare student record dictionary
                        vals = {
                            "first_name": first_name,
                            "middle_name": middle_name,
                            "last_name": last_name,
                            "phone": mobile,
                            "mobile": mobile,
                            "email": email or False,
                            "street": address or False,
                            "country_id": country_id,
                            "semester_type_id": sem_type_id,
                            "semester_id": semester_id,
                            "active": is_active,
                        }

                        if hasattr(Student, "is_alumni"):
                            vals["is_alumni"] = is_alumni

                        if student_id:
                            vals["student_id_string"] = student_id
                        if registration_no:
                            vals["student_registration_no"] = registration_no
                        if parsed_dob:
                            vals["date_of_birth"] = parsed_dob
                        if sem_year_val:
                            vals["semester_year"] = sem_year_val

                        # ── Look for existing student ──────────────────────────
                        # Priority rules:
                        #   • Both student_id AND registration_no present
                        #       → search ONLY by student_id (reg_no ignored)
                        #   • Only student_id present
                        #       → search ONLY by student_id
                        #   • Only registration_no present
                        #       → search ONLY by registration_no
                        #   • Neither present
                        #       → fall back to email (or create new record)
                        existing_student = False
                        if student_id:
                            # student_id takes full priority — do NOT cascade to reg_no
                            existing_student = Student.with_context(active_test=False).search(
                                [("student_id_string", "=", student_id)], limit=1
                            )
                        elif registration_no:
                            # Only reg_no provided — search exclusively by it
                            existing_student = Student.with_context(active_test=False).search(
                                [("student_registration_no", "=", registration_no)], limit=1
                            )
                        if not existing_student and email:
                            # Neither ID matched or both were blank → try email
                            existing_student = Student.with_context(active_test=False).search(
                                [("email", "=", email)], limit=1
                            )

                        if existing_student:
                            if self.update_existing:
                                try:
                                    existing_student.write(vals)
                                except Exception as write_err:
                                    # If the error is date-related, retry without date_of_birth
                                    if "date" in str(write_err).lower() and "date_of_birth" in vals:
                                        _logger.warning(
                                            "Row %s: date_of_birth '%s' rejected by ORM — retrying without it.",
                                            idx, vals.pop("date_of_birth")
                                        )
                                        existing_student.write(vals)
                                    else:
                                        raise
                                student_record = existing_student
                                updated_count += 1
                            else:
                                raise ValidationError(_("Student '%s' already exists and 'Update Existing' is disabled.") % row_identifier)
                        else:
                            try:
                                student_record = Student.create(vals)
                            except Exception as create_err:
                                # If the error is date-related, retry without date_of_birth
                                if "date" in str(create_err).lower() and "date_of_birth" in vals:
                                    _logger.warning(
                                        "Row %s: date_of_birth '%s' rejected by ORM — retrying without it.",
                                        idx, vals.pop("date_of_birth")
                                    )
                                    student_record = Student.create(vals)
                                else:
                                    raise
                            created_count += 1

                        # Auto create / sync user and partner (skipped for large imports for performance)
                        if self.create_portal_users:
                            self._sync_student_user_and_partner(student_record)

                except Exception as e:
                    err_msg = str(e).strip()
                    _logger.warning("Error importing row %s (%s): %s", idx, row_identifier, err_msg)
                    error_lines.append((0, 0, {
                        "row_number": idx,
                        "student_identifier": row_identifier,
                        "error_message": err_msg,
                    }))

            _logger.info(
                "Batch %s/%s complete — running totals: created=%s, updated=%s, errors=%s",
                batch_num + 1, total_batches, created_count, updated_count, len(error_lines),
            )

        total_processed = created_count + updated_count + len(error_lines)

        # Build informative result summary
        summary_parts = []
        if created_count > 0:
            summary_parts.append(f"<li style='color: #059669;'><strong>{created_count}</strong> student(s) created successfully.</li>")
        if updated_count > 0:
            summary_parts.append(f"<li style='color: #2563eb;'><strong>{updated_count}</strong> existing student(s) updated successfully.</li>")
        if len(error_lines) > 0:
            summary_parts.append(f"<li style='color: #dc2626;'><strong>{len(error_lines)}</strong> row(s) encountered errors and were skipped.</li>")

        summary_html = f"""
        <div style="padding: 12px; border-radius: 8px; background-color: #f8fafc; border: 1px solid #e2e8f0; margin-bottom: 16px;">
            <h4 style="margin-top: 0; color: #1e293b;">Import Execution Summary</h4>
            <ul style="margin-bottom: 0; padding-left: 20px;">
                {''.join(summary_parts)}
            </ul>
        </div>
        """

        self.write({
            "state": "done",
            "total_records": total_processed,
            "created_count": created_count,
            "updated_count": updated_count,
            "error_count": len(error_lines),
            "result_summary": summary_html,
            "error_line_ids": error_lines,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.student.import.wizard",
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
            raise UserError(_("Could not decode CSV file. Please make sure it is saved in UTF-8 encoding."))

        delimiter = self.csv_delimiter or ","
        reader = csv.reader(io.StringIO(text_content), delimiter=delimiter)
        return [row for row in reader]

    def _map_headers(self, header_row):
        """Maps spreadsheet column positions to model field keys based on header names."""
        mapping = {
            "name": None,
            "student_id": None,
            "registration_no": None,
            "mobile": None,
            "email": None,
            "date_of_birth": None,
            "address": None,
            "country": None,
            "semester_type": None,
            "semester": None,
            "semester_year": None,
            "active": None,
            "is_alumni": None,
        }

        for idx, col in enumerate(header_row):
            norm = self._normalize_header(col)
            if not norm:
                continue

            if norm in ("studentname", "name", "fullname", "student"):
                mapping["name"] = idx
            elif norm in ("studentid", "id", "studentidstring", "studentidno"):
                mapping["student_id"] = idx
            elif norm in ("studentregistartionno", "studentregistrationno", "registrationno", "regno", "registration"):
                mapping["registration_no"] = idx
            elif norm in ("mobile", "phone", "contact", "mobileno", "phoneno"):
                mapping["mobile"] = idx
            elif norm in ("email", "emailaddress", "mail"):
                mapping["email"] = idx
            elif norm in ("dateofbirth", "dob", "birthdate"):
                mapping["date_of_birth"] = idx
            elif norm in ("address", "street", "presentaddress", "permanentaddress"):
                mapping["address"] = idx
            elif norm in ("country", "nationality"):
                mapping["country"] = idx
            elif norm in ("semestertype", "type"):
                mapping["semester_type"] = idx
            elif norm in ("semester", "sem"):
                mapping["semester"] = idx
            elif norm in ("semesteryear", "year", "sessionyear"):
                mapping["semester_year"] = idx
            elif norm in ("activeinactive", "active", "status", "isactive"):
                mapping["active"] = idx
            elif norm in ("isalumni", "alumni", "isgraduated"):
                mapping["is_alumni"] = idx

        return mapping

    def action_reset(self):
        """Resets the wizard to upload another file."""
        self.ensure_one()
        self.write({
            "state": "draft",
            "import_file": False,
            "file_name": False,
            "total_records": 0,
            "created_count": 0,
            "updated_count": 0,
            "error_count": 0,
            "result_summary": False,
            "error_line_ids": [(5, 0, 0)],
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.student.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class DslStudentImportErrorLine(models.TransientModel):
    _name = "dsl.student.import.error.line"
    _description = "Student Import Error Line"
    _order = "row_number asc"

    wizard_id = fields.Many2one(
        "dsl.student.import.wizard",
        string="Import Wizard",
        ondelete="cascade"
    )
    row_number = fields.Integer(string="Row #")
    student_identifier = fields.Char(string="Identifier / Name")
    error_message = fields.Text(string="Reason / Error Details")
