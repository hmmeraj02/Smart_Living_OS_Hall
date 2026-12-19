# -*- coding: utf-8 -*-
from datetime import datetime, date, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslSmartBillingReportWizard(models.TransientModel):
    _name = "dsl.smart.billing.report.wizard"
    _inherit = "dsl.smart.billing.report.wizard"
    _description = "Smart Billing Collection Report Wizard"

    report_mode = fields.Selection([
        ("daily", "Daily Collection Report"),
        ("monthly", "Monthly Collection Report"),
        ("due", "Due Report"),
    ], string="Report Mode", default="daily", required=True)

    start_date = fields.Date(
        string="Start Date",
        required=False,
    )
    end_date = fields.Date(
        string="End Date",
        required=False,
    )
    student_ids = fields.Many2many(
        "dsl.student",
        "dsl_billing_report_student_rel",
        "wizard_id",
        "student_id",
        string="Students",
        help="Select specific students or leave empty for all students.",
    )
    semester_id = fields.Many2one(
        "dsl.semester",
        string="Semester",
        domain="[('active', '=', True)]",
    )
    semester_year = fields.Char(
        string="Semester Year",
        help="Semester Year e.g. 2026",
    )
    due_report_type = fields.Selection([
        ("dues", "Dues"),
        ("advance", "Advance"),
        ("history", "All(with history)"),
        ("all", "All students(Inclue No History/0 balance)"),
    ], string="Report Type", default="dues", required=True)
    hall_ids = fields.Many2many(
        "dsl.sl",
        "dsl_billing_report_hall_rel",
        "wizard_id",
        "hall_id",
        string="Halls",
        help="Select specific halls or leave empty to include all halls.",
    )
    level_ids = fields.Many2many(
        "dsl.level",
        "dsl_billing_report_level_rel",
        "wizard_id",
        "level_id",
        string="Levels",
        domain=[],
        help="Select specific levels or leave empty to include all levels.",
    )
    journal_ids = fields.Many2many(
        "account.journal",
        "dsl_billing_report_journal_rel",
        "wizard_id",
        "journal_id",
        string="Payment Journals",
        domain="[('type', 'in', ('bank', 'cash'))]",
        help="Select specific Bank or Cash payment journals or leave empty for all journals.",
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Payment Journal (Single)",
        domain="[('type', 'in', ('bank', 'cash'))]",
        help="Deprecated single journal filter for backward compatibility.",
    )
    user_ids = fields.Many2many(
        "res.users",
        "dsl_billing_report_user_rel",
        "wizard_id",
        "user_id",
        string="Collected By (Accounts)",
        help="Users with Hall Accounts Officer permission.",
    )
    payment_type = fields.Selection([
        ("all", "All Payment Types"),
        ("invoice_payment", "Invoice Payment"),
        ("advance_payment", "Advance Payment"),
    ], string="Payment Type", default="all", required=True)

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        mode = self.env.context.get("default_report_mode") or self.env.context.get("report_mode") or "daily"
        res["report_mode"] = mode

        today = fields.Date.context_today(self)
        one_month_ago = today - timedelta(days=30)

        ctx_start = self.env.context.get("default_start_date")
        ctx_end = self.env.context.get("default_end_date")

        if mode == "daily":
            res["start_date"] = ctx_start if ctx_start and ctx_start != "False" else today
            res["end_date"] = ctx_end if ctx_end and ctx_end != "False" else today
        elif mode in ("monthly", "due"):
            res["start_date"] = ctx_start if ctx_start and ctx_start != "False" else one_month_ago
            res["end_date"] = ctx_end if ctx_end and ctx_end != "False" else today

        if mode == "due":
            res["due_report_type"] = self.env.context.get("default_due_report_type", "dues")
        return res

    @api.onchange("report_mode")
    def _onchange_report_mode(self):
        today = fields.Date.context_today(self)
        if self.report_mode == "daily":
            self.start_date = today
            self.end_date = today
        elif self.report_mode in ("monthly", "due"):
            self.start_date = today - timedelta(days=30)
            self.end_date = today

    @api.model
    def get_filter_options(self):
        """Returns filter options to populate dropdown selectors in the interactive UI."""
        # 1. Halls
        halls = self.env["dsl.sl"].sudo().search([("sl_type_id.search_code", "=", "SH")])
        if not halls:
            halls = self.env["dsl.sl"].sudo().search([])

        # 2. Levels
        levels = self.env["dsl.level"].sudo().search([])

        # 3. Journals
        journals = self.env["account.journal"].sudo().search([("type", "in", ("bank", "cash"))])
        if not journals:
            journals = self.env["account.journal"].sudo().search([])

        # 4. Users with accounts officer / billing officer permission or who collected payments
        accounts_group = self.env.ref("dsl_hall_core.group_accounts_officer", raise_if_not_found=False)
        billing_officer_group = self.env.ref("dsl_smart_billing.group_billing_officer", raise_if_not_found=False)
        users = self.env["res.users"].sudo()
        if accounts_group:
            users |= accounts_group.sudo().users
        if billing_officer_group:
            users |= billing_officer_group.sudo().users
        if not users:
            all_collections = self.env["dsl.smart.billing.collection"].sudo().search([])
            collectors = all_collections.mapped("collected_by_id") | all_collections.mapped("create_uid")
            users = collectors.filtered(lambda u: u.id and u.name)
        if not users:
            users = self.env["res.users"].sudo().search([("share", "=", False)])

        # 5. Students (all students without limit)
        students = self.env["dsl.student"].sudo().search([], order="name asc")

        # 6. Semesters & Years
        semesters = self.env["dsl.semester"].sudo().search([("active", "=", True)])
        if not semesters:
            semesters = self.env["dsl.semester"].sudo().search([])

        today = fields.Date.context_today(self)
        current_year = today.year
        sample_years = [str(current_year - 2), str(current_year - 1), str(current_year), str(current_year + 1), str(current_year + 2)]

        return {
            "halls": [{"id": h.id, "name": h.name} for h in halls],
            "levels": [{"id": l.id, "name": l.name} for l in levels],
            "journals": [{"id": j.id, "name": j.name} for j in journals],
            "users": [{"id": u.id, "name": u.name} for u in users],
            "students": [
                {
                    "id": s.id,
                    "name": s.name or "Student",
                    "student_id": s.student_id_string or "",
                    "reg_no": s.student_registration_no or "",
                    "display": (
                        f"{s.name} ({s.student_id_string or s.student_registration_no})"
                        if (s.student_id_string or s.student_registration_no)
                        else (s.name or "Student")
                    ),
                }
                for s in students
            ],
            "semesters": [
                {
                    "id": sm.id,
                    "name": sm.display_name or (f"{sm.name} ({sm.semester_type_id.name})" if sm.semester_type_id else sm.name),
                }
                for sm in semesters
            ],
            "semester_years": sample_years,
            "payment_types": [
                {"id": "all", "name": "All Payment Types"},
                {"id": "invoice_payment", "name": "Invoice Payment"},
                {"id": "advance_payment", "name": "Advance Payment"},
            ],
            "due_report_types": [
                {"id": "dues", "name": "Dues"},
                {"id": "advance", "name": "Advance"},
                {"id": "history", "name": "All(with history)"},
                {"id": "all", "name": "All students(Inclue No History/0 balance)"},
            ],
        }

    @staticmethod
    def _filter_rows_by_query(rows, search_query, keys):
        """Filter report rows using case-insensitive substring matching across given keys."""
        q = (search_query or "").strip().lower()
        if not q:
            return rows
        return [
            r for r in rows
            if any(q in str(r.get(k) or "").lower() for k in keys)
        ]

    @api.model
    def get_report_data(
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
        company_id=None,
        search_query=None,
    ):
        """Fetches collection data, computes invoice line breakdowns, and returns structured report rows and totals."""
        if start_date and isinstance(start_date, (datetime, date)):
            start_date = str(start_date)
        elif not start_date or start_date in ("False", "None"):
            start_date = None

        if end_date and isinstance(end_date, (datetime, date)):
            end_date = str(end_date)
        elif not end_date or end_date in ("False", "None"):
            end_date = None

        if not company_id:
            company = self.env.company
        elif isinstance(company_id, int):
            company = self.env["res.company"].sudo().browse(company_id)
        else:
            company = company_id

        # Normalize filter arrays
        def _to_id_list(val):
            if not val:
                return []
            if isinstance(val, (int, str)):
                try:
                    return [int(v) for v in str(val).split(",") if v.strip()]
                except Exception:
                    return []
            if isinstance(val, (list, tuple)):
                return [int(x) for x in val if x]
            return []

        filter_hall_ids = _to_id_list(hall_ids)
        filter_level_ids = _to_id_list(level_ids)
        filter_user_ids = _to_id_list(user_ids)
        filter_journal_ids = _to_id_list(journal_ids) or _to_id_list(journal_id)
        filter_payment_type = payment_type if payment_type in ("invoice_payment", "advance_payment") else "all"

        # Configured product IDs for hall billing
        sl_reg_prod_id = int(self.env["ir.config_parameter"].sudo().get_param("dsl_hall_core.sl_registration_product_id", 0))
        sl_rent_prod_id = int(self.env["ir.config_parameter"].sudo().get_param("dsl_hall_core.sl_rent_product_id", 0))

        # ----------------------------------------------------
        # 1. Search dsl.smart.billing.collection
        # ----------------------------------------------------
        col_domain = [("state", "=", "collected")]
        if start_date:
            col_domain.append(("collection_date", ">=", start_date))
        if end_date:
            col_domain.append(("collection_date", "<=", end_date))
        if filter_journal_ids:
            col_domain.append(("journal_id", "in", filter_journal_ids))
        if filter_payment_type != "all":
            col_domain.append(("collection_type", "=", filter_payment_type))
        if company:
            col_domain.append(("company_id", "=", company.id))

        collections = self.env["dsl.smart.billing.collection"].sudo().search(col_domain, order="collection_date asc, id asc")

        # ----------------------------------------------------
        # 2. Search standalone account.payment (not already captured by collection)
        # ----------------------------------------------------
        pay_domain = [
            ("state", "in", ("posted", "paid")),
            ("payment_type", "=", "inbound"),
        ]
        if start_date:
            pay_domain.append(("date", ">=", start_date))
        if end_date:
            pay_domain.append(("date", "<=", end_date))
        if filter_journal_ids:
            pay_domain.append(("journal_id", "in", filter_journal_ids))
        if company:
            pay_domain.append(("company_id", "=", company.id))

        payments = self.env["account.payment"].sudo().search(pay_domain, order="date asc, id asc")

        captured_payment_ids = set((collections.mapped("payment_id") | collections.filtered(lambda c: c.payment_id).mapped("payment_id")).ids)
        for col in collections:
            if col.payment_id:
                captured_payment_ids.add(col.payment_id.id)

        # ----------------------------------------------------
        # Helper: Extract Breakdown from Invoices
        # ----------------------------------------------------
        def _get_invoice_breakdown(invoices):
            reg = 0.0
            rent = 0.0
            other = 0.0
            for inv in invoices:
                for line in inv.invoice_line_ids:
                    if line.display_type not in (False, "product"):
                        continue
                    amt = float(line.price_total or line.price_subtotal or 0.0)
                    if amt == 0.0:
                        continue
                    prod_id = line.product_id.id if line.product_id else 0
                    line_name = (line.name or "").lower()
                    prod_name = (line.product_id.name or "").lower() if line.product_id else ""

                    if (prod_id and prod_id == sl_reg_prod_id) or "registration" in line_name or "registration" in prod_name or "admission" in line_name or "reg." in line_name:
                        reg += amt
                    elif (prod_id and prod_id == sl_rent_prod_id) or "rent" in line_name or "rent" in prod_name:
                        rent += amt
                    else:
                        other += amt
            return reg, rent, other

        # Pre-load all allocations for relevant invoices to accurately determine prior payments
        all_inv_ids = set()
        for col in collections:
            all_inv_ids.update(col.invoice_ids.ids)
            if hasattr(col, "allocation_ids"):
                all_inv_ids.update(col.allocation_ids.mapped("invoice_id").ids)
        for pay in payments:
            reconciled_invs = getattr(pay, "reconciled_invoice_ids", self.env["account.move"].sudo())
            all_inv_ids.update(reconciled_invs.ids)

        invoice_prior_allocs = {}
        if all_inv_ids:
            all_allocs = self.env["dsl.smart.billing.collection.allocation"].sudo().search([
                ("invoice_id", "in", list(all_inv_ids)),
                ("collection_id.state", "=", "collected"),
            ])
            for a in all_allocs:
                inv_id = a.invoice_id.id
                c_date = str(a.collection_id.collection_date or "")
                c_id = a.collection_id.id
                if inv_id not in invoice_prior_allocs:
                    invoice_prior_allocs[inv_id] = []
                invoice_prior_allocs[inv_id].append((c_date, c_id, float(a.amount or 0.0)))

        def _get_prior_paid_for_invoice(inv_id, cur_date, cur_col_id=0):
            records = invoice_prior_allocs.get(inv_id, [])
            return sum(
                amt for d, cid, amt in records
                if (d < cur_date) or (d == cur_date and cur_col_id and cid < cur_col_id)
            )

        def _allocate_priority(paid_amt, inv_reg, inv_rent, inv_other, prior_paid=0.0):
            """Allocate collected payment across Registration Fee, Rent, and Other Fee
            in priority order without proportional splitting, keeping all amounts
            in clean round figures matching the university hall billing rules."""
            paid = round(float(paid_amt or 0.0), 2)
            if paid <= 0.0:
                return 0.0, 0.0, 0.0

            inv_reg = round(float(inv_reg or 0.0), 2)
            inv_rent = round(float(inv_rent or 0.0), 2)
            inv_other = round(float(inv_other or 0.0), 2)
            prior = round(float(prior_paid or 0.0), 2)

            # Determine how much of each fee category was satisfied by prior payments
            prior_reg = min(prior, inv_reg)
            prior_rem = prior - prior_reg
            prior_rent = min(prior_rem, inv_rent)
            prior_rem2 = prior_rem - prior_rent
            prior_other = min(prior_rem2, inv_other)

            # Remaining amounts needed for this invoice
            rem_reg = max(0.0, inv_reg - prior_reg)
            rem_rent = max(0.0, inv_rent - prior_rent)
            rem_other = max(0.0, inv_other - prior_other)

            # Allocate current paid amount in priority order
            alloc_reg = min(paid, rem_reg)
            rem_paid = paid - alloc_reg

            alloc_rent = min(rem_paid, rem_rent)
            rem_paid = rem_paid - alloc_rent

            # Any remaining paid amount goes to other (or excess/advance)
            alloc_other = rem_paid

            return round(alloc_reg, 2), round(alloc_rent, 2), round(alloc_other, 2)

        def _get_collection_breakdown(col, invoices, total_amt, fallback_breakdown):
            """Compute reg, rent, other breakdown for a collection using its per-invoice
            allocations when available, applying priority order to preserve round figures."""
            col_date = str(col.collection_date or "")
            col_id = col.id
            allocs = getattr(col, "allocation_ids", False)
            valid_allocs = allocs.filtered(lambda a: a.invoice_id and float(a.amount or 0.0) > 0.0) if allocs else False
            if valid_allocs:
                alloc_total = round(sum(float(a.amount or 0.0) for a in valid_allocs), 2)
                if alloc_total > 0.0:
                    c_reg = 0.0
                    c_rent = 0.0
                    c_other = 0.0
                    for alloc in valid_allocs:
                        inv = alloc.invoice_id
                        prior_paid = _get_prior_paid_for_invoice(inv.id, col_date, col_id)
                        a_reg, a_rent, a_other = _get_invoice_breakdown(inv)
                        p_reg, p_rent, p_other = _allocate_priority(alloc.amount, a_reg, a_rent, a_other, prior_paid=prior_paid)
                        c_reg += p_reg
                        c_rent += p_rent
                        c_other += p_other
                    if total_amt > alloc_total:
                        c_other += (total_amt - alloc_total)
                    elif alloc_total > total_amt:
                        return _allocate_priority(total_amt, c_reg, c_rent, c_other)
                    return round(c_reg, 2), round(c_rent, 2), round(c_other, 2)

            prior_paid = sum(_get_prior_paid_for_invoice(inv.id, col_date, col_id) for inv in invoices)
            return _allocate_priority(total_amt, fallback_breakdown[0], fallback_breakdown[1], fallback_breakdown[2], prior_paid=prior_paid)

        # ----------------------------------------------------
        # Helper: Resolve Hall & Level
        # ----------------------------------------------------
        def _get_hall_and_level_for_student(student, invoices=None):
            hall_id = False
            level_id = False

            if invoices:
                for inv in invoices:
                    if hasattr(inv, "hall_billing_hall_id") and inv.hall_billing_hall_id:
                        hall_id = inv.hall_billing_hall_id.id
                    elif hasattr(inv, "sl_allocation_id") and inv.sl_allocation_id and inv.sl_allocation_id.sl_id:
                        hall_id = inv.sl_allocation_id.sl_id.id
                        if inv.sl_allocation_id.level_id:
                            level_id = inv.sl_allocation_id.level_id.id
                    elif hasattr(inv, "sl_allocation_renew_id") and inv.sl_allocation_renew_id and inv.sl_allocation_renew_id.sl_id:
                        hall_id = inv.sl_allocation_renew_id.sl_id.id
                    if hall_id and level_id:
                        break

            if student and (not hall_id or not level_id):
                alloc = student.hall_allocation_ids[:1]
                if alloc:
                    if not hall_id and alloc.sl_id:
                        hall_id = alloc.sl_id.id
                    if not level_id and alloc.level_id:
                        level_id = alloc.level_id.id

            return hall_id, level_id

        # ----------------------------------------------------
        # Build Raw Collection Rows
        # ----------------------------------------------------
        raw_rows = []

        # Process collections
        for col in collections:
            # Check user filter
            collector_id = col.collected_by_id.id or col.create_uid.id
            if filter_user_ids and collector_id not in filter_user_ids:
                continue

            student = col.student_id
            invoices = col.invoice_ids

            hall_id, level_id = _get_hall_and_level_for_student(student, invoices)
            if not hall_id and col.sl_id:
                hall_id = col.sl_id.id

            if filter_hall_ids and hall_id not in filter_hall_ids:
                continue
            if filter_level_ids and level_id not in filter_level_ids:
                continue

            student_no = ""
            student_id_str = ""
            reg_no = ""
            if student:
                student_id_str = student.student_id_string or ""
                reg_no = student.student_registration_no or ""
                student_no = student_id_str or reg_no or ""

            student_name = student.name if student else (col.student_id.display_name or "—")

            # Determine invoice no / reference
            is_advance = (col.collection_type == "advance_payment")
            if is_advance:
                inv_no = col.payment_id.name if col.payment_id else col.name
                reg_amt = 0.0
                rent_amt = 0.0
                total_amt = float(col.collection_amount or 0.0)
                other_amt = total_amt
            else:
                if invoices:
                    inv_no = ", ".join(inv.name for inv in invoices if inv.name) or col.name
                    inv_breakdown = _get_invoice_breakdown(invoices)
                    total_amt = float(col.collection_amount or sum(inv_breakdown))
                    reg_amt, rent_amt, other_amt = _get_collection_breakdown(col, invoices, total_amt, inv_breakdown)
                else:
                    inv_no = col.payment_id.name if col.payment_id else col.name
                    reg_amt = 0.0
                    rent_amt = 0.0
                    total_amt = float(col.collection_amount or 0.0)
                    other_amt = total_amt

            pay_mode = col.journal_id.name if col.journal_id else "—"
            c_date = str(col.collection_date or "")

            raw_rows.append({
                "date": c_date,
                "create_date": col.create_date or datetime.min,
                "record_id": col.id,
                "student_id": student_no,
                "student_id_string": student_id_str,
                "reg_no": reg_no,
                "name": student_name,
                "invoice_no": inv_no,
                "payment_mode": pay_mode,
                "reg_amount": reg_amt,
                "rent_amount": rent_amt,
                "other_amount": other_amt,
                "total": total_amt,
                "is_advance": is_advance,
            })

        # Process standalone payments
        for pay in payments:
            if pay.id in captured_payment_ids or pay.hall_billing_collection_id:
                continue

            # Check user filter
            if filter_user_ids and pay.create_uid.id not in filter_user_ids:
                continue

            # Check if this payment belongs to a student
            student = self.env["dsl.student"].sudo().search([("partner_id", "=", pay.partner_id.id)], limit=1)
            reconciled_invs = getattr(pay, "reconciled_invoice_ids", self.env["account.move"].sudo())
            hall_invoices = reconciled_invs.filtered(
                lambda m: m.move_type == "out_invoice" and (
                    hasattr(m, "hall_billing_hall_id") and m.hall_billing_hall_id
                    or hasattr(m, "sl_allocation_id") and m.sl_allocation_id
                    or hasattr(m, "sl_allocation_renew_id") and m.sl_allocation_renew_id
                )
            )

            if not student and not hall_invoices:
                continue

            hall_id, level_id = _get_hall_and_level_for_student(student, hall_invoices)
            if filter_hall_ids and hall_id not in filter_hall_ids:
                continue
            if filter_level_ids and level_id not in filter_level_ids:
                continue

            is_advance = not bool(hall_invoices)
            if filter_payment_type == "advance_payment" and not is_advance:
                continue
            if filter_payment_type == "invoice_payment" and is_advance:
                continue

            student_id_str = student.student_id_string or "" if student else ""
            reg_no = student.student_registration_no or "" if student else ""
            student_no = student_id_str or reg_no or ""

            student_name = student.name if student else (pay.partner_id.name or "—")
            pay_date = str(getattr(pay, "date", "") or getattr(pay, "payment_date", "") or "")

            if is_advance:
                inv_no = pay.name or "Advance Payment"
                reg_amt = 0.0
                rent_amt = 0.0
                total_amt = float(pay.amount or 0.0)
                other_amt = total_amt
            else:
                inv_no = ", ".join(inv.name for inv in hall_invoices if inv.name) or pay.name
                inv_breakdown = _get_invoice_breakdown(hall_invoices)
                total_amt = float(pay.amount or sum(inv_breakdown))
                prior_paid = sum(_get_prior_paid_for_invoice(inv.id, pay_date, 0) for inv in hall_invoices)
                reg_amt, rent_amt, other_amt = _allocate_priority(total_amt, inv_breakdown[0], inv_breakdown[1], inv_breakdown[2], prior_paid=prior_paid)

            pay_mode = pay.journal_id.name if pay.journal_id else "—"

            raw_rows.append({
                "date": pay_date,
                "create_date": pay.create_date or datetime.min,
                "record_id": pay.id,
                "student_id": student_no,
                "student_id_string": student_id_str,
                "reg_no": reg_no,
                "name": student_name,
                "invoice_no": inv_no,
                "payment_mode": pay_mode,
                "reg_amount": reg_amt,
                "rent_amount": rent_amt,
                "other_amount": other_amt,
                "total": total_amt,
                "is_advance": is_advance,
            })

        # Sort chronologically by collection date, then creation time (earliest first)
        raw_rows.sort(key=lambda r: (r["date"], r["create_date"], r["record_id"]))

        if report_mode != "monthly" and search_query:
            raw_rows = self._filter_rows_by_query(
                raw_rows,
                search_query,
                ("name", "student_id", "student_id_string", "reg_no", "invoice_no", "payment_mode", "date"),
            )

        # ----------------------------------------------------
        # Prepare Rows according to Report Mode
        # ----------------------------------------------------
        final_rows = []
        if report_mode == "monthly":
            # Group by Date
            date_groups = {}
            for r in raw_rows:
                d_key = r["date"]
                if d_key not in date_groups:
                    date_groups[d_key] = {
                        "date": d_key,
                        "reg_amount": 0.0,
                        "rent_amount": 0.0,
                        "other_amount": 0.0,
                        "total": 0.0,
                    }
                date_groups[d_key]["reg_amount"] += r["reg_amount"]
                date_groups[d_key]["rent_amount"] += r["rent_amount"]
                date_groups[d_key]["other_amount"] += r["other_amount"]
                date_groups[d_key]["total"] += r["total"]

            sorted_dates = sorted(date_groups.keys())
            for idx, d_key in enumerate(sorted_dates, start=1):
                grp = date_groups[d_key]
                final_rows.append({
                    "sl_no": idx,
                    "date": grp["date"],
                    "reg_amount": grp["reg_amount"],
                    "rent_amount": grp["rent_amount"],
                    "other_amount": grp["other_amount"],
                    "total": grp["total"],
                })
        else:
            # Daily Mode: detailed rows
            for idx, r in enumerate(raw_rows, start=1):
                final_rows.append({
                    "sl_no": idx,
                    "date": r.get("date", ""),
                    "student_id": r.get("student_id", ""),
                    "student_id_string": r.get("student_id_string", ""),
                    "reg_no": r.get("reg_no", ""),
                    "name": r.get("name", ""),
                    "invoice_no": r.get("invoice_no", ""),
                    "payment_mode": r.get("payment_mode", ""),
                    "reg_amount": r.get("reg_amount", 0.0),
                    "rent_amount": r.get("rent_amount", 0.0),
                    "other_amount": r.get("other_amount", 0.0),
                    "total": r.get("total", 0.0),
                })

        # Totals computation
        total_reg = sum(row.get("reg_amount", 0.0) for row in final_rows)
        total_rent = sum(row.get("rent_amount", 0.0) for row in final_rows)
        total_other = sum(row.get("other_amount", 0.0) for row in final_rows)
        grand_total = sum(row.get("total", 0.0) for row in final_rows)

        # ----------------------------------------------------
        # Filter Summary Labels
        # ----------------------------------------------------
        hall_names = "All Halls"
        if filter_hall_ids:
            h_objs = self.env["dsl.sl"].sudo().browse(filter_hall_ids)
            hall_names = ", ".join(h_objs.mapped("name"))

        level_names = "All Levels"
        if filter_level_ids:
            l_objs = self.env["dsl.level"].sudo().browse(filter_level_ids)
            level_names = ", ".join(l_objs.mapped("name"))

        journal_names = "All Journals"
        if filter_journal_ids:
            j_objs = self.env["account.journal"].sudo().browse(filter_journal_ids)
            journal_names = ", ".join(j_objs.mapped("name"))

        user_names = "All Users"
        if filter_user_ids:
            u_objs = self.env["res.users"].sudo().browse(filter_user_ids)
            user_names = ", ".join(u_objs.mapped("name"))

        pay_type_name = "All Payment Types"
        if filter_payment_type == "invoice_payment":
            pay_type_name = "Invoice Payment"
        elif filter_payment_type == "advance_payment":
            pay_type_name = "Advance Payment"

        title = "Daily Collection Report" if report_mode == "daily" else "Monthly Collection Report"

        return {
            "report_mode": report_mode,
            "title": title,
            "company_name": company.name if company else "",
            "start_date": start_date,
            "end_date": end_date,
            "lines": final_rows,
            "totals": {
                "total_reg": total_reg,
                "total_rent": total_rent,
                "total_other": total_other,
                "grand_total": grand_total,
            },
            "filters": {
                "halls": hall_names,
                "levels": level_names,
                "journal": journal_names,
                "users": user_names,
                "payment_type": pay_type_name,
            },
        }

    def action_open_interactive_report(self):
        """Action invoked from wizard to launch client action with selected filters."""
        self.ensure_one()
        if self.report_mode == "due":
            return self.action_open_due_interactive_report()

        today = fields.Date.context_today(self)
        if self.report_mode == "daily":
            start_d = self.start_date or today
            end_d = self.end_date or today
        else:
            start_d = self.start_date or (today - timedelta(days=30))
            end_d = self.end_date or today

        action_name = "dsl_smart_billing_report.daily_collection_report" if self.report_mode == "daily" else "dsl_smart_billing_report.monthly_collection_report"
        selected_journals = self.journal_ids.ids or ([self.journal_id.id] if self.journal_id else [])
        return {
            "type": "ir.actions.client",
            "tag": action_name,
            "name": "Daily Collection Report" if self.report_mode == "daily" else "Monthly Collection Report",
            "context": {
                "default_report_mode": self.report_mode,
                "default_start_date": str(start_d),
                "default_end_date": str(end_d),
                "default_hall_ids": self.hall_ids.ids,
                "default_level_ids": self.level_ids.ids,
                "default_journal_ids": selected_journals,
                "default_user_ids": self.user_ids.ids,
                "default_payment_type": self.payment_type or "all",
            },
        }

    def action_print_pdf(self):
        self.ensure_one()
        if self.report_mode == "due":
            return self.action_print_due_pdf()

        selected_journals = self.journal_ids.ids or ([self.journal_id.id] if self.journal_id else [])
        s_date = self.start_date or ""
        e_date = self.end_date or ""
        url = (
            f"/dsl_smart_billing_report/export_pdf?report_mode={self.report_mode}&start_date={s_date}&end_date={e_date}"
            f"&hall_ids={','.join(map(str, self.hall_ids.ids))}"
            f"&level_ids={','.join(map(str, self.level_ids.ids))}"
            f"&journal_ids={','.join(map(str, selected_journals))}"
            f"&user_ids={','.join(map(str, self.user_ids.ids))}"
            f"&payment_type={self.payment_type}"
        )
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "new",
        }

    def action_print_xlsx(self):
        self.ensure_one()
        if self.report_mode == "due":
            return self.action_print_due_xlsx()

        selected_journals = self.journal_ids.ids or ([self.journal_id.id] if self.journal_id else [])
        s_date = self.start_date or ""
        e_date = self.end_date or ""
        url = (
            f"/dsl_smart_billing_report/export_xlsx?report_mode={self.report_mode}&start_date={s_date}&end_date={e_date}"
            f"&hall_ids={','.join(map(str, self.hall_ids.ids))}"
            f"&level_ids={','.join(map(str, self.level_ids.ids))}"
            f"&journal_ids={','.join(map(str, selected_journals))}"
            f"&user_ids={','.join(map(str, self.user_ids.ids))}"
            f"&payment_type={self.payment_type}"
        )
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "new",
        }

    # =========================================================================
    # DUE REPORT / STUDENT LEDGER (Matches Picture 1 & Picture 2)
    # =========================================================================

    @api.model
    def get_due_report_data(
        self,
        start_date=None,
        end_date=None,
        hall_ids=None,
        student_ids=None,
        semester_id=None,
        semester_year=None,
        due_report_type="dues",
        company_id=None,
        search_query=None,
    ):
        """Computes student ledger lines (debit, credit, balance, dr/cr), totals, and note counts matching Picture 1 & 2."""
        if start_date and isinstance(start_date, (datetime, date)):
            start_date = str(start_date)
        elif not start_date or start_date in ("False", "None"):
            start_date = None

        if end_date and isinstance(end_date, (datetime, date)):
            end_date = str(end_date)
        elif not end_date or end_date in ("False", "None"):
            end_date = None

        if not company_id:
            company = self.env.company
        elif isinstance(company_id, int):
            company = self.env["res.company"].sudo().browse(company_id)
        else:
            company = company_id

        def _to_id_list(val):
            if not val:
                return []
            if isinstance(val, (int, str)):
                try:
                    return [int(v) for v in str(val).split(",") if v.strip()]
                except Exception:
                    return []
            if isinstance(val, (list, tuple)):
                return [int(x) for x in val if x]
            return []

        filter_hall_ids = _to_id_list(hall_ids)
        filter_student_ids = _to_id_list(student_ids)
        filter_semester_id = int(semester_id) if semester_id and str(semester_id).isdigit() else False
        filter_semester_year = str(semester_year).strip() if semester_year else False
        filter_due_type = due_report_type if due_report_type in ("dues", "advance", "history", "all") else "dues"

        # 1. Base Students Scope
        student_domain = []
        if filter_student_ids:
            student_domain.append(("id", "in", filter_student_ids))

        students = self.env["dsl.student"].sudo().search(student_domain)

        # Hall filter: students allocated to or billed in selected halls
        if filter_hall_ids:
            alloc_requests = self.env["dsl.sl.allocation.request"].sudo().search([
                ("sl_id", "in", filter_hall_ids),
            ])
            allocated_student_ids = set(alloc_requests.mapped("student_id").ids)

            # Invoices in selected halls
            inv_partner_ids = self.env["account.move"].sudo().search([
                ("hall_billing_hall_id", "in", filter_hall_ids),
                ("move_type", "=", "out_invoice"),
            ]).mapped("partner_id").ids
            inv_student_ids = set(self.env["dsl.student"].sudo().search([("partner_id", "in", inv_partner_ids)]).ids)

            allowed_student_ids = allocated_student_ids | inv_student_ids
            students = students.filtered(lambda s: s.id in allowed_student_ids)

        # Build partner to student mapping
        partner_to_student = {}
        for st in students:
            if st.partner_id:
                partner_to_student[st.partner_id.id] = st
                if st.partner_id.commercial_partner_id:
                    partner_to_student[st.partner_id.commercial_partner_id.id] = st

        all_partner_ids = list(partner_to_student.keys())

        # 2. Invoices & Credit Notes (Net Debit)
        inv_domain = [
            ("move_type", "in", ("out_invoice", "out_refund")),
            ("state", "=", "posted"),
        ]
        if all_partner_ids:
            inv_domain.append(("partner_id", "in", all_partner_ids))
        if start_date:
            inv_domain.append(("invoice_date", ">=", start_date))
        if end_date:
            inv_domain.append(("invoice_date", "<=", end_date))
        if filter_hall_ids:
            inv_domain.append(("hall_billing_hall_id", "in", filter_hall_ids))
        if filter_semester_id:
            inv_domain.append(("semester_id", "=", filter_semester_id))
        if filter_semester_year:
            inv_domain.append(("semester_year", "=", filter_semester_year))
        if company:
            inv_domain.append(("company_id", "=", company.id))

        # Fast dictionary aggregation for Invoices & Credit Notes
        inv_data_by_partner = {}
        for inv in self.env["account.move"].sudo().search_read(inv_domain, ["partner_id", "amount_total", "move_type"]):
            p_tuple = inv.get("partner_id")
            pid = p_tuple[0] if p_tuple else False
            if pid:
                d = inv_data_by_partner.setdefault(pid, {"total": 0.0, "count": 0})
                amt = float(inv.get("amount_total") or 0.0)
                if inv.get("move_type") == "out_refund":
                    d["total"] -= amt
                else:
                    d["total"] += amt
                d["count"] += 1

        # 3. Payments & Refunds (Net Credit)
        pay_domain = [
            ("partner_type", "=", "customer"),
            ("payment_type", "in", ("inbound", "outbound")),
            ("state", "in", ("posted", "paid")),
        ]
        if all_partner_ids:
            pay_domain.append(("partner_id", "in", all_partner_ids))
        if start_date:
            pay_domain.append(("date", ">=", start_date))
        if end_date:
            pay_domain.append(("date", "<=", end_date))
        if company:
            pay_domain.append(("company_id", "=", company.id))

        # Fast dictionary aggregation for Payments & Refunds
        pay_data_by_partner = {}
        for pay in self.env["account.payment"].sudo().search_read(pay_domain, ["partner_id", "amount", "payment_type"]):
            p_tuple = pay.get("partner_id")
            pid = p_tuple[0] if p_tuple else False
            if pid:
                d = pay_data_by_partner.setdefault(pid, {"total": 0.0, "count": 0})
                amt = float(pay.get("amount") or 0.0)
                if pay.get("payment_type") == "outbound":
                    d["total"] -= amt
                else:
                    d["total"] += amt
                d["count"] += 1

        # 4. Build Student Rows
        # Prefetch latest/approved Hall, Level, Room allocation for all students
        allocations = self.env["dsl.sl.allocation.request"].sudo().search([
            ("student_id", "in", students.ids)
        ], order="id desc")
        student_alloc_map = {}
        for alloc in allocations:
            sid = alloc.student_id.id
            if sid not in student_alloc_map:
                student_alloc_map[sid] = alloc
            elif alloc.state == "provost_approved" and student_alloc_map[sid].state != "provost_approved":
                student_alloc_map[sid] = alloc

        raw_rows = []
        for st in students:
            pid = st.partner_id.id if st.partner_id else False
            c_pid = st.partner_id.commercial_partner_id.id if (st.partner_id and st.partner_id.commercial_partner_id) else pid

            inv_info = inv_data_by_partner.get(pid) or (inv_data_by_partner.get(c_pid) if c_pid else None) or {"total": 0.0, "count": 0}
            pay_info = pay_data_by_partner.get(pid) or (pay_data_by_partner.get(c_pid) if c_pid else None) or {"total": 0.0, "count": 0}

            debit = inv_info["total"]
            credit = pay_info["total"]
            balance = round(debit - credit, 2)
            dr_cr = "Dr" if balance >= 0 else "Cr"

            inv_count = inv_info["count"]
            pay_count = pay_info["count"]
            has_history = (inv_count > 0 or pay_count > 0 or debit > 0.0 or credit > 0.0)
            has_due = (balance > 0.001)
            has_advance = (balance < -0.001)

            # Filter according to due_report_type:
            # - 'dues': only students who have positive due (balance > 0)
            # - 'advance': only students who have advance/negative balance (balance < 0)
            # - 'history': students with any transaction history (invoice or payment)
            # - 'all': all students including 0 balance / no history
            if filter_due_type == "dues" and not has_due:
                continue
            if filter_due_type == "advance" and not has_advance:
                continue
            if filter_due_type == "history" and not has_history:
                continue

            student_id_str = st.student_id_string or ""
            reg_no = st.student_registration_no or ""
            student_no = student_id_str or reg_no or ""

            alloc = student_alloc_map.get(st.id)
            hall_name = alloc.sl_id.name if alloc and alloc.sl_id else ""
            level_name = alloc.level_id.name if alloc and alloc.level_id else ""
            room_name = alloc.room_id.name if alloc and alloc.room_id else ""
            if not hall_name and pid:
                inv_with_hall = self.env["account.move"].sudo().search([
                    ("partner_id", "in", [pid, c_pid] if c_pid else [pid]),
                    ("hall_billing_hall_id", "!=", False)
                ], order="id desc", limit=1)
                if inv_with_hall and inv_with_hall.hall_billing_hall_id:
                    hall_name = inv_with_hall.hall_billing_hall_id.name or ""

            parts = []
            if hall_name:
                parts.append(hall_name)
            sub_parts = [p for p in [level_name, room_name] if p]
            if sub_parts:
                parts.append(" - ".join(sub_parts))
            hall_info = " / ".join(parts) if parts else "—"

            raw_rows.append({
                "student_id": student_no,
                "student_id_string": student_id_str,
                "reg_no": reg_no,
                "student_name": st.name or "—",
                "hall_name": hall_name,
                "level_name": level_name,
                "room_name": room_name,
                "hall_info": hall_info,
                "debit": debit,
                "credit": credit,
                "balance": balance,
                "dr_cr": dr_cr,
                "inv_count": inv_count,
                "pay_count": pay_count,
            })

        # Sort alphabetically by student name
        raw_rows.sort(key=lambda r: (r["student_name"].lower()))

        if search_query:
            raw_rows = self._filter_rows_by_query(
                raw_rows,
                search_query,
                ("student_name", "student_id", "student_id_string", "reg_no", "hall_name", "level_name", "room_name", "hall_info", "dr_cr"),
            )

        # Assign serial numbers
        final_rows = []
        for idx, r in enumerate(raw_rows, start=1):
            final_rows.append({
                "sl_no": idx,
                "student_id": r.get("student_id", ""),
                "student_id_string": r.get("student_id_string", ""),
                "reg_no": r.get("reg_no", ""),
                "student_name": r.get("student_name", ""),
                "hall_name": r.get("hall_name", ""),
                "level_name": r.get("level_name", ""),
                "room_name": r.get("room_name", ""),
                "hall_info": r.get("hall_info", "—"),
                "debit": r.get("debit", 0.0),
                "credit": r.get("credit", 0.0),
                "balance": r.get("balance", 0.0),
                "dr_cr": r.get("dr_cr", ""),
                "inv_count": r.get("inv_count", 0),
                "pay_count": r.get("pay_count", 0),
            })

        # Totals
        total_debit = sum(r["debit"] for r in final_rows)
        total_credit = sum(r["credit"] for r in final_rows)
        total_balance = total_debit - total_credit
        total_balance_dr_cr = "Dr" if total_balance >= 0 else "Cr"
        total_active_dues = sum(r["balance"] for r in final_rows if r["balance"] > 0)
        total_advance = sum(r["balance"] for r in final_rows if r["balance"] < 0)

        # Notes statistics (matches Picture 2)
        multi_inv_rows = [r for r in final_rows if r["inv_count"] > 1]
        multi_pay_rows = [r for r in final_rows if r["pay_count"] > 1]
        no_pay_rows = [r for r in final_rows if r["inv_count"] > 0 and r["pay_count"] == 0]

        notes = {
            "multi_inv_students": len(multi_inv_rows),
            "total_multi_invoices": sum(r["inv_count"] for r in multi_inv_rows),
            "multi_pay_students": len(multi_pay_rows),
            "total_multi_payments": sum(r["pay_count"] for r in multi_pay_rows),
            "no_pay_students": len(no_pay_rows),
        }

        # Subtitle type text (Picture 1 & 2)
        type_labels = {
            "all": "All Students",
            "dues": "Dues",
            "advance": "Advance",
            "history": "All (with history)",
        }
        subtitle = type_labels.get(filter_due_type, "Dues")

        # Filter summary strings
        hall_names = "All Halls"
        if filter_hall_ids:
            h_objs = self.env["dsl.sl"].sudo().browse(filter_hall_ids)
            hall_names = ", ".join(h_objs.mapped("name"))

        student_names = "All Students"
        if filter_student_ids:
            s_objs = self.env["dsl.student"].sudo().browse(filter_student_ids)
            student_names = ", ".join(s_objs.mapped("name"))

        semester_name = "All Semesters"
        if filter_semester_id:
            sm_obj = self.env["dsl.semester"].sudo().browse(filter_semester_id)
            if sm_obj.exists():
                semester_name = sm_obj.display_name or (f"{sm_obj.name} ({sm_obj.semester_type_id.name})" if sm_obj.semester_type_id else sm_obj.name)

        return {
            "title": "Student Ledger",
            "subtitle": subtitle,
            "report_name": "Due Report",
            "company_name": company.name if company else "",
            "start_date": start_date,
            "end_date": end_date,
            "due_report_type": filter_due_type,
            "lines": final_rows,
            "totals": {
                "total_debit": total_debit,
                "total_credit": total_credit,
                "total_balance": total_balance,
                "total_balance_dr_cr": total_balance_dr_cr,
                "total_active_dues": total_active_dues,
                "total_advance": total_advance,
                "total_transactional_students": len(final_rows),
            },
            "notes": notes,
            "filters": {
                "halls": hall_names,
                "students": student_names,
                "semester": semester_name,
                "semester_year": filter_semester_year or "All Years",
                "type": subtitle,
            },
        }

    def action_open_due_interactive_report(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        start_d = self.start_date or (today - timedelta(days=30))
        end_d = self.end_date or today
        return {
            "type": "ir.actions.client",
            "tag": "dsl_smart_billing_report.due_report",
            "name": "Due Report",
            "context": {
                "default_report_mode": "due",
                "default_start_date": str(start_d),
                "default_end_date": str(end_d),
                "default_hall_ids": self.hall_ids.ids,
                "default_student_ids": self.student_ids.ids,
                "default_semester_id": self.semester_id.id if self.semester_id else False,
                "default_semester_year": self.semester_year or "",
                "default_due_report_type": self.due_report_type or "dues",
            },
        }

    def action_print_due_pdf(self):
        self.ensure_one()
        s_date = self.start_date or ""
        e_date = self.end_date or ""
        url = (
            f"/dsl_smart_billing_report/export_due_pdf?start_date={s_date}&end_date={e_date}"
            f"&hall_ids={','.join(map(str, self.hall_ids.ids))}"
            f"&student_ids={','.join(map(str, self.student_ids.ids))}"
            f"&semester_id={self.semester_id.id if self.semester_id else ''}"
            f"&semester_year={self.semester_year or ''}"
            f"&due_report_type={self.due_report_type or 'dues'}"
        )
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "new",
        }

    def action_print_due_xlsx(self):
        self.ensure_one()
        s_date = self.start_date or ""
        e_date = self.end_date or ""
        url = (
            f"/dsl_smart_billing_report/export_due_xlsx?start_date={s_date}&end_date={e_date}"
            f"&hall_ids={','.join(map(str, self.hall_ids.ids))}"
            f"&student_ids={','.join(map(str, self.student_ids.ids))}"
            f"&semester_id={self.semester_id.id if self.semester_id else ''}"
            f"&semester_year={self.semester_year or ''}"
            f"&due_report_type={self.due_report_type or 'dues'}"
        )
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "new",
        }
