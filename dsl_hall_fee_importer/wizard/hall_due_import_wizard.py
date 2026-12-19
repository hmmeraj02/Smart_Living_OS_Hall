# -*- coding: utf-8 -*-
import base64
import csv
from datetime import date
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


class DslHallDueImportWizard(models.TransientModel):
    _name = "dsl.hall.due.import.wizard"
    _description = "Student Hall Due Import Wizard"

    # ── Upload fields ──────────────────────────────────────────────────────────
    import_file = fields.Binary(
        string="Upload File (.xlsx, .csv)",
        required=True,
        help="Upload an Excel (.xlsx) or CSV (.csv) file containing columns: "
             "Student ID, Student registration no, and due.",
    )
    file_name = fields.Char(string="File Name")

    invoice_date = fields.Date(
        string="Invoice Date",
        default=fields.Date.context_today,
        required=True,
    )
    auto_post = fields.Boolean(
        string="Post Invoices Immediately",
        default=True,
        help="If enabled, generated customer invoices will be automatically posted.",
    )

    # ── Result fields (readonly) ───────────────────────────────────────────────
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done")],
        default="draft",
        string="Status",
    )
    total_rows = fields.Integer(string="Rows Processed", readonly=True)
    created_invoices = fields.Integer(string="Invoices Created", readonly=True)
    updated_allocations = fields.Integer(string="Allocations Linked", readonly=True)
    skipped_count = fields.Integer(string="Rows Skipped / Errors", readonly=True)
    result_summary = fields.Html(string="Result Summary", readonly=True)

    created_move_ids = fields.Many2many(
        "account.move",
        string="Created Invoices",
        readonly=True,
    )
    error_line_ids = fields.One2many(
        "dsl.hall.due.import.error.line",
        "wizard_id",
        string="Error Details",
        readonly=True,
    )

    # =========================================================================
    # Helpers
    # =========================================================================

    def _clean_str(self, val):
        """Cleans strings, converting floats/ints cleanly without scientific/floating artifacts."""
        if val is None or val is False:
            return ""
        if isinstance(val, float):
            if val.is_integer():
                return str(int(val)).strip()
            return ("%f" % val).rstrip("0").rstrip(".")
        if isinstance(val, int):
            return str(val).strip()
        s = str(val).strip()
        if s.endswith(".0"):
            s = s[:-2]
        return s

    def _parse_float(self, val, default=0.0):
        """Parse a cell value to float, returning default on failure."""
        if val is None or val is False or str(val).strip() == "":
            return default
        try:
            return float(str(val).strip().replace(",", ""))
        except (ValueError, TypeError):
            return default

    def _normalize_header(self, header):
        """Normalizes header string for robust matching."""
        if not header:
            return ""
        h = str(header).lower().strip()
        return re.sub(r"[^a-z0-9]", "", h)

    # =========================================================================
    # File Reading & Column Mapping
    # =========================================================================

    def _read_excel_rows(self, file_bytes):
        """Read rows from Excel (.xlsx) file using openpyxl."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_(
                "The 'openpyxl' Python library is not installed. "
                "Please install it with: pip install openpyxl"
            ))
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            ws = wb.active
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([cell for cell in row])
            return rows
        except Exception as exc:
            raise UserError(_("Could not read Excel file: %s") % str(exc))

    def _read_csv_rows(self, file_bytes):
        """Read rows from CSV file with automatic encoding fallback."""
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

        reader = csv.reader(io.StringIO(text_content))
        return [row for row in reader]

    def _build_col_map(self, header_row):
        """Map column names to their index in header_row.

        Expected 3 columns:
            1. Student ID
            2. Student registration no
            3. Due
        """
        col_map = {
            "student_id": None,
            "student_reg_no": None,
            "due": None,
        }

        alias_dict = {
            "student_id": [
                "studentid", "studentidstring", "studentidno", "id", "student"
            ],
            "student_reg_no": [
                "studentregistrationno", "studentregistartionno", "studentregno",
                "studentregistrationnumber", "registrationno", "registrationnumber",
                "regno", "registration", "studentreg"
            ],
            "due": [
                "due", "dueamount", "amount", "fee", "hallfee", "rent", "rentfee", "totaldue"
            ],
        }

        for idx, col in enumerate(header_row):
            norm = self._normalize_header(col)
            if not norm:
                continue
            for key, aliases in alias_dict.items():
                if col_map[key] is None and norm in aliases:
                    col_map[key] = idx
                    break

        return col_map

    # =========================================================================
    # Template Downloads
    # =========================================================================

    def action_download_template_excel(self):
        """Generate and download a sample Excel template (.xlsx)."""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_("openpyxl is not installed. Cannot generate Excel template."))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Hall Due Import"

        headers = ["Student ID", "Student registration no", "due"]
        header_fill = PatternFill("solid", fgColor="00E5FF")
        header_font = Font(bold=True, color="000000")
        thin_border = Border(
            left=Side(style='thin', color='D9D9D9'),
            right=Side(style='thin', color='D9D9D9'),
            top=Side(style='thin', color='D9D9D9'),
            bottom=Side(style='thin', color='D9D9D9')
        )

        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[get_column_letter(col_idx)].width = 28

        sample_rows = [
            ["2426205101903", "262-15-903", 16000.0],
            ["2426205101904", "262-15-904", 16000.0],
            ["2426205101905", "262-15-905", 14000.0],
        ]
        for row_idx, row_data in enumerate(sample_rows, start=2):
            for col_idx, value in enumerate(row_data, start=1):
                c = ws.cell(row=row_idx, column=col_idx, value=value)
                c.border = thin_border
                if col_idx == 3:
                    c.number_format = "#,##0.00"

        ws.freeze_panes = "A2"

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        file_data = base64.b64encode(buf.read()).decode()

        attachment = self.env["ir.attachment"].sudo().create({
            "name": "hall_student_due_template.xlsx",
            "type": "binary",
            "datas": file_data,
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "new",
        }

    def action_download_template_csv(self):
        """Generate and download a sample CSV template (.csv)."""
        csv_content = (
            "Student ID,Student registration no,due\r\n"
            "2426205101903,262-15-903,16000.00\r\n"
            "2426205101904,262-15-904,16000.00\r\n"
            "2426205101905,262-15-905,14000.00\r\n"
        )
        file_data = base64.b64encode(csv_content.encode("utf-8")).decode()
        attachment = self.env["ir.attachment"].sudo().create({
            "name": "hall_student_due_template.csv",
            "type": "binary",
            "datas": file_data,
            "mimetype": "text/csv",
        })
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "new",
        }

    # =========================================================================
    # Allocation & Partner Helpers
    # =========================================================================

    def _find_allocation(self, student_id_val, student_reg_val):
        """Search dsl.sl.allocation.request model by student_id_string or
        student_registration_no (if no student_id_string or not found).
        Prefers active/approved records over cancelled/deallocated records.
        """
        Alloc = self.env["dsl.sl.allocation.request"].sudo()
        alloc = False

        if student_id_val:
            alloc = Alloc.search([
                ("student_id_string", "=", student_id_val),
                ("state", "not in", ["cancelled", "deallocated"]),
            ], order="id desc", limit=1)
            if not alloc:
                alloc = Alloc.search([
                    ("student_id_string", "=", student_id_val),
                ], order="id desc", limit=1)

        if not alloc and student_reg_val:
            alloc = Alloc.search([
                ("student_registration_no", "=", student_reg_val),
                ("state", "not in", ["cancelled", "deallocated"]),
            ], order="id desc", limit=1)
            if not alloc:
                alloc = Alloc.search([
                    ("student_registration_no", "=", student_reg_val),
                ], order="id desc", limit=1)

        return alloc

    def _ensure_student_partner(self, student, fallback_name=""):
        """Ensures that the student has a valid res.partner for invoicing."""
        if not student:
            return False

        if student.partner_id:
            return student.partner_id

        if student.user_id and student.user_id.partner_id:
            student.sudo().write({"partner_id": student.user_id.partner_id.id})
            return student.user_id.partner_id

        partner_name = student.name or fallback_name or student.student_id_string or student.student_registration_no or "Student"
        partner = self.env["res.partner"].sudo().create({
            "name": partner_name,
            "email": student.email or False,
            "phone": student.phone or student.mobile or False,
            "street": student.street or False,
        })
        student.sudo().write({"partner_id": partner.id})
        return partner

    # =========================================================================
    # Main Import Action
    # =========================================================================

    def action_import(self):
        """Parse Excel/CSV file, create account.move records with product from
        res.config.settings (sl_rent_product_id), populate sl_allocation_id,
        semester_type_id, semester_id, semester_year, start_date, end_date from
        dsl.sl.allocation.request and update move_ids.
        """
        self.ensure_one()

        if not self.import_file:
            raise UserError(_("Please upload an Excel or CSV file first."))

        # ── 1. Fetch Hall Rent Product directly from res.config.settings ───────
        rent_product_id = int(
            self.env["ir.config_parameter"].sudo().get_param("dsl_hall_core.sl_rent_product_id", 0)
        )
        if not rent_product_id:
            raise UserError(_(
                "Hall Rent Product (sl_rent_product_id) is not configured in Settings.\n"
                "Please configure it in Smart Hall -> Configuration -> Settings."
            ))

        rent_product = self.env["product.product"].sudo().browse(rent_product_id)
        if not rent_product.exists():
            raise UserError(_(
                "Configured Hall Rent Product (ID: %s) does not exist in the database. "
                "Please update Smart Hall Settings."
            ) % rent_product_id)

        # ── 2. Read File Rows ──────────────────────────────────────────────────
        file_bytes = base64.b64decode(self.import_file)
        file_name = (self.file_name or "").lower()

        is_excel = False
        if file_name.endswith(".xlsx") or file_name.endswith(".xls"):
            is_excel = True
        elif file_name.endswith(".csv"):
            is_excel = False
        else:
            if OPENPYXL_AVAILABLE:
                try:
                    openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True)
                    is_excel = True
                except Exception:
                    is_excel = False

        if is_excel:
            rows = self._read_excel_rows(file_bytes)
        else:
            rows = self._read_csv_rows(file_bytes)

        if not rows or len(rows) < 2:
            raise UserError(_("The uploaded file is empty or missing headers."))

        header_row = rows[0]
        data_rows = rows[1:]

        # ── 3. Build Column Mapping ────────────────────────────────────────────
        col_map = self._build_col_map(header_row)

        if col_map["due"] is None:
            raise UserError(_(
                "Required column 'Due' (or Due Amount) not found in the file.\n\n"
                "Expected columns: Student ID, Student registration no, due"
            ))

        if col_map["student_id"] is None and col_map["student_reg_no"] is None:
            raise UserError(_(
                "Neither 'Student ID' nor 'Student registration no' column was found.\n\n"
                "Expected columns: Student ID, Student registration no, due"
            ))

        # ── 4. Process Rows ────────────────────────────────────────────────────
        created_move_ids = []
        created_invoices_count = 0
        already_invoiced_count = 0
        linked_allocations_count = 0
        error_lines = []
        skipped_count = 0
        zero_due_skipped_count = 0

        for idx, row in enumerate(data_rows, start=2):
            if not any(row):
                skipped_count += 1
                continue

            def _get_val(key):
                ci = col_map.get(key)
                return row[ci] if ci is not None and ci < len(row) else None

            student_id_val = self._clean_str(_get_val("student_id"))
            student_reg_val = self._clean_str(_get_val("student_reg_no"))
            due_raw = _get_val("due")

            identifier = student_id_val or student_reg_val or f"Row {idx}"

            if not student_id_val and not student_reg_val:
                error_lines.append({
                    "row_number": idx,
                    "student_identifier": identifier,
                    "message": "Both Student ID and Student Registration No are empty.",
                })
                skipped_count += 1
                continue

            due_amount = self._parse_float(due_raw, default=0.0)
            if due_amount <= 0.0:
                # Due is zero or less than zero: skip row without recording an error
                zero_due_skipped_count += 1
                skipped_count += 1
                continue

            try:
                with self.env.cr.savepoint():
                    # 4.1 Search allocation request by student_id_string or student_registration_no
                    alloc = self._find_allocation(student_id_val, student_reg_val)

                    if not alloc:
                        raise ValidationError(_(
                            "Hall Allocation Request not found for Student ID '%s' or Reg No '%s'."
                        ) % (student_id_val or "N/A", student_reg_val or "N/A"))

                    student = alloc.student_id
                    if not student:
                        raise ValidationError(_("No student is linked to allocation '%s'.") % alloc.name)

                    # 4.2 Ensure student partner
                    partner = self._ensure_student_partner(student, fallback_name=identifier)
                    if not partner:
                        raise ValidationError(_("Could not resolve or create contact/partner for student '%s'.") % student.name)

                    # 4.3 Check if invoice already created for this allocation
                    existing_invoices = self.env["account.move"].sudo().search([
                        ("sl_allocation_id", "=", alloc.id),
                        ("move_type", "=", "out_invoice"),
                        ("state", "!=", "cancel"),
                    ], order="id desc")

                    rent_invoices = existing_invoices.filtered(
                        lambda m: rent_product.id in m.invoice_line_ids.mapped("product_id").ids
                    )
                    existing_inv = rent_invoices[0] if rent_invoices else (existing_invoices[0] if existing_invoices else False)

                    if existing_inv:
                        rent_lines = existing_inv.invoice_line_ids.filtered(lambda l: l.product_id == rent_product)
                        existing_amount = rent_lines[0].price_unit if rent_lines else existing_inv.amount_total

                        is_match = (
                            abs(existing_amount - due_amount) < 0.01 or
                            abs(existing_inv.amount_total - due_amount) < 0.01
                        )

                        if is_match:
                            # Invoice already exists with matching amount: no need to create invoice again
                            if existing_inv.id not in created_move_ids:
                                created_move_ids.append(existing_inv.id)
                            already_invoiced_count += 1
                            linked_allocations_count += 1

                            if existing_inv.id not in alloc.move_ids.ids:
                                alloc.sudo().write({"move_ids": [(4, existing_inv.id)]})
                            if student and existing_inv.id not in student.move_ids.ids:
                                student.sudo().write({"move_ids": [(4, existing_inv.id)]})

                            continue
                        else:
                            # Amount does not match: raise error
                            inv_ref = existing_inv.name or f"Invoice #{existing_inv.id}"
                            raise ValidationError(_(
                                "Invoice %(inv)s already exists for student '%(student)s' "
                                "(Allocation: %(alloc)s) with amount %(exist_amt).2f, "
                                "but uploaded file has due amount %(file_amt).2f. "
                                "Amounts do not match!"
                            ) % {
                                "inv": inv_ref,
                                "student": student.name or identifier,
                                "alloc": alloc.name,
                                "exist_amt": existing_amount,
                                "file_amt": due_amount,
                            })

                    # 4.4 Take semester & dates directly from dsl.sl.allocation.request
                    sem_type_id = alloc.semester_type_id.id if alloc.semester_type_id else False
                    sem_id = alloc.semester_id.id if alloc.semester_id else False
                    sem_year = alloc.semester_year or False
                    start_d = alloc.start_date or False
                    end_d = alloc.end_date or False

                    # 4.5 Prepare invoice line with Hall Rent product
                    line_desc = f"Hall Rent - {alloc.name}"
                    invoice_lines = [(0, 0, {
                        "product_id": rent_product.id,
                        "name": line_desc,
                        "quantity": 1.0,
                        "tax_ids": [(5, 0, 0)],
                        "price_unit": due_amount,
                    })]

                    # 4.6 Create account.move
                    move_vals = {
                        "partner_id": partner.id,
                        "move_type": "out_invoice",
                        "invoice_date": self.invoice_date or fields.Date.context_today(self),
                        "sl_allocation_id": alloc.id,
                        "semester_type_id": sem_type_id,
                        "semester_id": sem_id,
                        "semester_year": sem_year,
                        "start_date": start_d,
                        "end_date": end_d,
                        "invoice_line_ids": invoice_lines,
                    }

                    invoice = self.env["account.move"].sudo().create(move_vals)

                    # 4.6 Post invoice if requested
                    if self.auto_post:
                        try:
                            invoice.action_post()
                        except Exception as post_err:
                            _logger.warning("Auto-post failed for invoice %s: %s", invoice.id, post_err)

                    # 4.7 Update move_ids on dsl.sl.allocation.request & dsl.student
                    alloc.sudo().write({"move_ids": [(4, invoice.id)]})
                    linked_allocations_count += 1

                    student.sudo().write({"move_ids": [(4, invoice.id)]})

                    created_move_ids.append(invoice.id)
                    created_invoices_count += 1

            except Exception as exc:
                err_msg = str(exc).strip()
                _logger.warning("Error processing row %s (%s): %s", idx, identifier, err_msg)
                error_lines.append({
                    "row_number": idx,
                    "student_identifier": identifier,
                    "message": err_msg,
                })
                skipped_count += 1

        # ── 5. Record Errors ───────────────────────────────────────────────────
        for err in error_lines:
            self.env["dsl.hall.due.import.error.line"].create({
                "wizard_id": self.id,
                "row_number": err["row_number"],
                "student_identifier": err["student_identifier"],
                "message": err["message"],
            })

        # ── 6. Build Summary HTML ──────────────────────────────────────────────
        color_ok = "#16a34a"
        color_info = "#2563eb"
        color_err = "#dc2626"

        summary_parts = []
        if created_invoices_count > 0:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>🧾 Invoices Created</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: {color_ok};'>{created_invoices_count}</td></tr>"
            )
        if already_invoiced_count > 0:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>ℹ️ Invoices Already Exist (Matching Amount)</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: {color_info};'>{already_invoiced_count}</td></tr>"
            )
        if linked_allocations_count > 0:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>🔗 Allocations Linked (move_ids updated)</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: {color_info};'>{linked_allocations_count}</td></tr>"
            )
        if zero_due_skipped_count > 0:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>⏭️ Skipped (Due ≤ 0)</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: #64748b;'>{zero_due_skipped_count}</td></tr>"
            )
        if error_lines:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>⚠️ Rows with Errors</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: {color_err};'>{len(error_lines)}</td></tr>"
            )
        other_skipped = skipped_count - zero_due_skipped_count - len(error_lines)
        if other_skipped > 0:
            summary_parts.append(
                f"<tr><td style='padding: 5px 12px 5px 0; color: #334155;'>⚠️ Empty / Skipped Rows</td>"
                f"<td style='padding: 5px 0; font-weight: 600; color: #f59e0b;'>{other_skipped}</td></tr>"
            )

        summary_html = f"""
<div style="font-family: sans-serif; font-size: 13px; line-height: 1.6;">
  <h5 style="margin-bottom: 10px; color: #0f172a;">📋 Student Due Import Result</h5>
  <table style="border-collapse: collapse; width: 100%; max-width: 520px;">
    <tr>
      <td style="padding: 5px 12px 5px 0; color: #334155;">📁 Total Rows Processed</td>
      <td style="padding: 5px 0; font-weight: 600; color: #0f172a;">{len(data_rows)}</td>
    </tr>
    {''.join(summary_parts)}
  </table>
  {"<p style='color:#dc2626; margin-top: 10px; font-weight: 500;'>⚠️ Some rows encountered errors — see the Errors tab below for details.</p>" if error_lines else ""}
</div>
"""

        self.write({
            "state": "done",
            "total_rows": len(data_rows),
            "created_invoices": created_invoices_count,
            "updated_allocations": linked_allocations_count,
            "skipped_count": skipped_count,
            "created_move_ids": [(6, 0, created_move_ids)],
            "result_summary": summary_html,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "dsl.hall.due.import.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    # =========================================================================
    # Action View Created Invoices
    # =========================================================================

    def action_view_invoices(self):
        """View all customer invoices created by this import session."""
        self.ensure_one()
        return {
            "name": _("Imported Hall Due Invoices"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.created_move_ids.ids)],
            "context": {
                "default_move_type": "out_invoice",
            },
        }


class DslHallDueImportErrorLine(models.TransientModel):
    _name = "dsl.hall.due.import.error.line"
    _description = "Hall Due Import Error Line"

    wizard_id = fields.Many2one(
        "dsl.hall.due.import.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    row_number = fields.Integer(string="Row #")
    student_identifier = fields.Char(string="Student ID / Reg No")
    message = fields.Char(string="Error Message")
