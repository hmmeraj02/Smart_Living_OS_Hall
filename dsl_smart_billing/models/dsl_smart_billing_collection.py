# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AccountPayment(models.Model):
    _inherit = "account.payment"

    hall_billing_collection_id = fields.Many2one(
        "dsl.smart.billing.collection", string="Hall Billing Collection", copy=False,
    )


class AccountMove(models.Model):
    _inherit = "account.move"

    hall_billing_hall_id = fields.Many2one("dsl.sl", string="Hall Billing Hall", index=True, copy=False)
    hall_billing_other_fee_collection_id = fields.Many2one(
        "dsl.smart.billing.collection", string="Other Fee Collection", index=True, copy=False,
    )
    partner_advance_amount = fields.Monetary(
        string="Advance Amount",
        currency_field="currency_id",
        compute="_compute_partner_advance_amount",
    )

    @api.depends("partner_id", "state", "amount_residual", "payment_state")
    def _compute_partner_advance_amount(self):
        for move in self:
            advance = 0.0
            if move.partner_id:
                lines = self.env["account.move.line"].sudo().search([
                    ("partner_id", "=", move.partner_id.commercial_partner_id.id),
                    ("account_id.account_type", "=", "asset_receivable"),
                    ("parent_state", "=", "posted"),
                    ("reconciled", "=", False),
                    ("amount_residual", "<", 0),
                    ("company_id", "=", move.company_id.id),
                ])
                advance = sum(abs(l.amount_residual) for l in lines)
            move.partner_advance_amount = advance

    def action_pay_with_advance(self):
        """Reconciles this invoice against available unallocated advance credits for this partner."""
        self.ensure_one()
        move_sudo = self.sudo()
        if move_sudo.state != "posted" or move_sudo.amount_residual <= 0:
            raise UserError(_("This invoice must be posted and have an outstanding balance."))

        advance_lines = self.env["account.move.line"].sudo().search([
            ("partner_id", "=", move_sudo.partner_id.commercial_partner_id.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("amount_residual", "<", 0),
            ("company_id", "=", move_sudo.company_id.id),
        ], order="date asc, id asc")

        if not advance_lines:
            raise UserError(_("No advance payment or credit found for this student/partner."))

        for adv_line in advance_lines:
            move_sudo.invalidate_recordset(["amount_residual", "payment_state"])
            if move_sudo.amount_residual <= 0:
                break
            if hasattr(move_sudo, "js_assign_outstanding_line"):
                move_sudo.js_assign_outstanding_line(adv_line.id)
            else:
                inv_lines = move_sudo.line_ids.filtered(
                    lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
                )
                (inv_lines | adv_line).reconcile()

        self.invalidate_recordset()

        # Sync any draft collection records referencing this invoice so their due/collection amounts update immediately
        draft_collections = self.env["dsl.smart.billing.collection"].sudo().search([
            ("state", "=", "draft"),
            ("invoice_ids", "in", [self.id]),
        ])
        for col in draft_collections:
            open_invs = col._open_invoices_for_student(col.student_id)
            new_due = sum(open_invs.mapped("amount_residual"))
            update_vals = {"invoice_ids": [(6, 0, open_invs.ids)]}
            if new_due > 0:
                update_vals["collection_amount"] = new_due
            col.write(update_vals)

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }


class DslSmartBillingCollection(models.Model):
    _name = "dsl.smart.billing.collection"
    _description = "Hall Payment Collection"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default="New")
    collection_type = fields.Selection([
        ("invoice_payment", "Invoice Payment"),
        ("advance_payment", "Advance Payment"),
    ], string="Payment Type", default="invoice_payment", required=True, tracking=True)
    is_other_fee = fields.Boolean(
        string="Other Fee", default=False, tracking=True, copy=False,
        help="Enable this to generate an instant fee invoice for a selected product and collect payment immediately.",
    )
    other_fee_product_id = fields.Many2one(
        "product.product", string="Fee Product",
        domain="[('sale_ok', '=', True)]", tracking=True, copy=False,
    )
    other_fee_invoice_id = fields.Many2one(
        "account.move", string="Generated Fee Invoice", readonly=True, copy=False,
    )
    # Kept for existing collections and for the hall/semester summary fields.
    fee_id = fields.Many2one("dsl.smart.billing.fee", string="Primary Fee Record", copy=False)
    fee_ids = fields.Many2many(
        "dsl.smart.billing.fee", "dsl_smart_billing_collection_fee_rel",
        "collection_id", "fee_id", string="Student Fee Records", copy=False,
    )
    company_id = fields.Many2one(
        related="journal_id.company_id", string="Company", store=True, readonly=True,
    )
    student_id = fields.Many2one("dsl.student", string="Student", required=True, tracking=True)
    student_number = fields.Char(related="student_id.student_id_string", string="Student ID")
    registration_no = fields.Char(related="student_id.student_registration_no", string="Registration No.")
    student_mobile = fields.Char(related="student_id.mobile", string="Mobile")
    student_email = fields.Char(related="student_id.email", string="Email")
    sl_id = fields.Many2one(
        "dsl.sl", string="Hall", compute="_compute_collection_hall", store=True, readonly=False,
    )
    semester_id = fields.Many2one(
        "dsl.semester", string="Semester", compute="_compute_collection_semester", store=True, readonly=False,
    )
    semester_type_id = fields.Many2one("dsl.semester.type", compute="_compute_collection_semester_details", store=True, string="Semester Type")
    semester_year = fields.Char(compute="_compute_collection_semester_details", store=True, string="Semester Year")
    start_date = fields.Date(compute="_compute_collection_semester_details", store=True, string="Start Date")
    end_date = fields.Date(compute="_compute_collection_semester_details", store=True, string="End Date")
    duration = fields.Char(compute="_compute_collection_duration", string="Duration")
    hall_ids = fields.Many2many("dsl.sl", compute="_compute_fee_context", string="Halls")
    semester_ids = fields.Many2many("dsl.semester", compute="_compute_fee_context", string="Semesters")
    currency_id = fields.Many2one("res.currency", compute="_compute_fee_totals", string="Currency")
    total_amount = fields.Monetary(compute="_compute_fee_totals", string="Total Billed")
    due_amount = fields.Monetary(compute="_compute_fee_totals", string="Total Due")
    collection_amount = fields.Monetary(string="Collection Amount", required=True, tracking=True)
    collection_date = fields.Date(string="Collection Date", default=fields.Date.context_today, required=True)
    journal_id = fields.Many2one(
        "account.journal", string="Payment Method", required=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
    )
    payment_id = fields.Many2one("account.payment", string="Payment", readonly=True, copy=False)
    invoice_ids = fields.Many2many(
        "account.move", "dsl_smart_billing_collection_invoice_rel",
        "collection_id", "invoice_id", string="Invoices", copy=False,
    )
    allocation_ids = fields.One2many(
        "dsl.smart.billing.collection.allocation", "collection_id", string="Invoice Allocations", readonly=True,
    )
    state = fields.Selection(
        [("draft", "Draft"), ("collected", "Collected"), ("cancelled", "Cancelled")],
        string="Status", default="draft", tracking=True,
    )
    notes = fields.Text(string="Remarks", tracking=True)
    collected_by_id = fields.Many2one("res.users", string="Collected By", readonly=True, copy=False, tracking=True)
    amount_in_words = fields.Char(compute="_compute_amount_in_words")

    history_collection_ids = fields.Many2many(
        "dsl.smart.billing.collection",
        compute="_compute_payment_history",
        string="Previous Collections",
        readonly=True,
    )
    history_payment_ids = fields.Many2many(
        "account.payment",
        compute="_compute_payment_history",
        string="Other Payments",
        readonly=True,
    )
    history_payment_count = fields.Integer(
        compute="_compute_payment_history",
        string="Previous Payments Count",
    )
    refund_ids = fields.One2many(
        "dsl.smart.billing.refund", "collection_id", string="Refunds", readonly=True,
    )
    refund_count = fields.Integer(
        compute="_compute_refund_count", string="Refund Count",
    )

    @api.depends("refund_ids")
    def _compute_refund_count(self):
        for rec in self:
            rec.refund_count = len(rec.refund_ids)

    @api.model
    def _resolve_hall_for_invoice(self, inv):
        """Helper to get hall record from any invoice type"""
        if not inv:
            return self.env["dsl.sl"]
        if inv.hall_billing_hall_id:
            return inv.hall_billing_hall_id
        if hasattr(inv, "sl_allocation_id") and inv.sl_allocation_id and inv.sl_allocation_id.sl_id:
            return inv.sl_allocation_id.sl_id
        if hasattr(inv, "sl_allocation_renew_id") and inv.sl_allocation_renew_id and inv.sl_allocation_renew_id.sl_id:
            return inv.sl_allocation_renew_id.sl_id
        if hasattr(inv, "sl_transfer_id") and inv.sl_transfer_id and inv.sl_transfer_id.new_sl_id:
            return inv.sl_transfer_id.new_sl_id
        return self.env["dsl.sl"]

    @api.model
    def _open_lines_for_student(self, student):
        return self.env["dsl.smart.billing.fee.line"].search([
            ("student_id", "=", student.id),
            ("amount_due", ">", 0),
        ], order="fee_id,id")

    @api.model
    def _open_fees_for_student(self, student):
        return self._open_lines_for_student(student).mapped("fee_id")

    @api.model
    def _open_invoices_for_student(self, student):
        """Finds open invoices either from Smart Billing fee lines or directly from student's hall invoices."""
        if not student:
            return self.env["account.move"]

        # 1. Invoices from Smart Billing fee lines
        lines = self._open_lines_for_student(student)
        fee_invoices = (lines.mapped("invoice_id") | lines.mapped("late_fee_invoice_id")).filtered(
            lambda inv: inv.state == "posted" and inv.amount_residual > 0
        )

        # 2. Invoices directly linked to student
        student_moves = student.move_ids.filtered(
            lambda inv: inv.move_type == "out_invoice" and inv.state == "posted" and inv.amount_residual > 0
        )

        # 3. Direct Hall Invoices on student's partner
        partner_invoices = self.env["account.move"]
        if student.partner_id:
            partner_invoices = self.env["account.move"].search([
                ("partner_id", "=", student.partner_id.id),
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("amount_residual", ">", 0),
                "|", "|", "|",
                ("sl_allocation_id", "!=", False),
                ("sl_allocation_renew_id", "!=", False),
                ("hall_billing_hall_id", "!=", False),
                ("id", "in", student.move_ids.ids),
            ])

        all_invoices = (fee_invoices | student_moves | partner_invoices).sorted(
            key=lambda inv: (inv.invoice_date_due or inv.invoice_date or fields.Date.context_today(self), inv.id)
        )
        return all_invoices

    @api.depends("fee_id.sl_id", "fee_ids.sl_id", "invoice_ids", "student_id")
    def _compute_collection_hall(self):
        for rec in self:
            hall = rec.fee_id.sl_id or rec.fee_ids.mapped("sl_id")[:1]
            if not hall and rec.invoice_ids:
                for inv in rec.invoice_ids:
                    hall = rec._resolve_hall_for_invoice(inv)
                    if hall:
                        break
            if not hall and rec.student_id and rec.student_id.hall_allocation_ids:
                hall = rec.student_id.hall_allocation_ids[:1].sl_id
            rec.sl_id = hall

    @api.depends("fee_id.semester_id", "fee_ids.semester_id", "invoice_ids", "student_id")
    def _compute_collection_semester(self):
        for rec in self:
            sem = rec.fee_id.semester_id or rec.fee_ids.mapped("semester_id")[:1]
            if not sem and rec.invoice_ids:
                sem = rec.invoice_ids.filtered(lambda i: i.semester_id)[:1].semester_id
            if not sem and rec.student_id:
                sem = rec.student_id.semester_id or (rec.student_id.hall_allocation_ids[:1].semester_id if rec.student_id.hall_allocation_ids else False)
            rec.semester_id = sem

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("dsl.smart.billing.collection") or "New"
            if vals.get("collection_type") == "advance_payment":
                vals["is_other_fee"] = False
                vals["other_fee_product_id"] = False
            if (
                vals.get("collection_type") != "advance_payment"
                and not vals.get("is_other_fee")
                and vals.get("student_id")
                and not vals.get("invoice_ids")
            ):
                student = self.env["dsl.student"].browse(vals["student_id"])
                invoices = self._open_invoices_for_student(student)
                if invoices:
                    vals["invoice_ids"] = [(6, 0, invoices.ids)]
                lines = self._open_lines_for_student(student)
                fees = lines.mapped("fee_id")
                if fees:
                    vals["fee_ids"] = [(6, 0, fees.ids)]
                    vals["fee_id"] = fees[0].id
        return super().create(vals_list)

    def write(self, vals):
        protected = {
            "fee_id", "fee_ids", "student_id", "invoice_ids",
            "collection_amount", "collection_date", "journal_id",
            "is_other_fee", "other_fee_product_id",
        }
        if vals.get("state") != "draft" and protected.intersection(vals) and any(rec.state != "draft" for rec in self):
            raise UserError(_("A collected payment cannot be edited. Reset to draft or ask a Hall Admin to cancel."))
        if vals.get("collection_type") == "advance_payment":
            vals = dict(vals, is_other_fee=False, other_fee_product_id=False)
        return super().write(vals)

    @api.onchange("student_id", "collection_type", "is_other_fee")
    def _onchange_student_id(self):
        for rec in self:
            if rec.collection_type == "advance_payment":
                rec.is_other_fee = False
                rec.other_fee_product_id = False
                rec.fee_ids = self.env["dsl.smart.billing.fee"]
                rec.fee_id = False
                rec.invoice_ids = self.env["account.move"]
                rec.currency_id = self.env.company.currency_id
                rec.total_amount = 0.0
                rec.due_amount = 0.0
                if not rec.student_id:
                    rec.collection_amount = 0.0
                    rec.hall_ids = self.env["dsl.sl"]
                    rec.semester_ids = self.env["dsl.semester"]
                    rec.sl_id = False
                    rec.semester_id = False
                else:
                    allocs = rec.student_id.hall_allocation_ids
                    pref_alloc = allocs.filtered(lambda a: a.state == "provost_approved")[:1] or allocs[:1]
                    halls = allocs.mapped("sl_id") if allocs else self.env["dsl.sl"]
                    semesters = allocs.mapped("semester_id") if allocs else self.env["dsl.semester"]
                    if not semesters and rec.student_id.semester_id:
                        semesters = rec.student_id.semester_id
                    rec.hall_ids = halls
                    rec.sl_id = pref_alloc.sl_id if pref_alloc else halls[:1]
                    rec.semester_ids = semesters
                    rec.semester_id = (pref_alloc.semester_id if pref_alloc and pref_alloc.semester_id else False) or rec.student_id.semester_id or semesters[:1]
                rec._compute_payment_history()
                continue

            if rec.is_other_fee:
                rec.fee_ids = self.env["dsl.smart.billing.fee"]
                rec.fee_id = False
                rec.invoice_ids = self.env["account.move"]
                rec.currency_id = self.env.company.currency_id
                rec.total_amount = 0.0
                rec.due_amount = 0.0
                if not rec.student_id:
                    rec.collection_amount = 0.0
                    rec.hall_ids = self.env["dsl.sl"]
                    rec.semester_ids = self.env["dsl.semester"]
                    rec.sl_id = False
                    rec.semester_id = False
                else:
                    allocs = rec.student_id.hall_allocation_ids
                    pref_alloc = allocs.filtered(lambda a: a.state == "provost_approved")[:1] or allocs[:1]
                    halls = allocs.mapped("sl_id") if allocs else self.env["dsl.sl"]
                    semesters = allocs.mapped("semester_id") if allocs else self.env["dsl.semester"]
                    if not semesters and rec.student_id.semester_id:
                        semesters = rec.student_id.semester_id
                    rec.hall_ids = halls
                    if not rec.sl_id or (halls and rec.sl_id not in halls):
                        rec.sl_id = pref_alloc.sl_id if pref_alloc else halls[:1]
                    rec.semester_ids = semesters
                    if not rec.semester_id or (semesters and rec.semester_id not in semesters):
                        rec.semester_id = (pref_alloc.semester_id if pref_alloc and pref_alloc.semester_id else False) or rec.student_id.semester_id or semesters[:1]
                    if rec.other_fee_product_id and rec.other_fee_product_id.lst_price > 0:
                        rec.collection_amount = rec.other_fee_product_id.lst_price
                    elif not rec.other_fee_product_id:
                        rec.collection_amount = 0.0
                rec._compute_payment_history()
                continue

            rec.other_fee_product_id = False
            if not rec.student_id:
                rec.fee_ids = self.env["dsl.smart.billing.fee"]
                rec.fee_id = False
                rec.invoice_ids = self.env["account.move"]
                rec.currency_id = self.env.company.currency_id
                rec.total_amount = 0.0
                rec.due_amount = 0.0
                rec.collection_amount = 0.0
                rec.hall_ids = self.env["dsl.sl"]
                rec.semester_ids = self.env["dsl.semester"]
                rec.sl_id = False
                rec.semester_id = False
                continue

            lines = rec._open_lines_for_student(rec.student_id)
            fees = lines.mapped("fee_id")
            rec.fee_ids = fees
            rec.fee_id = fees[:1]
            invoices = rec._open_invoices_for_student(rec.student_id)
            rec.invoice_ids = invoices

            currency = fees[:1].currency_id or invoices[:1].currency_id or self.env.company.currency_id
            rec.currency_id = currency

            if lines and set(invoices.ids).issubset(set((lines.mapped("invoice_id") | lines.mapped("late_fee_invoice_id")).ids)):
                rec.total_amount = sum(lines.mapped("total_amount"))
                rec.due_amount = sum(lines.mapped("amount_due"))
            else:
                rec.total_amount = sum(invoices.mapped("amount_total"))
                rec.due_amount = sum(invoices.mapped("amount_residual"))

            rec.collection_amount = rec.due_amount

            halls = fees.mapped("sl_id")
            if not halls:
                inv_halls = [rec._resolve_hall_for_invoice(inv) for inv in invoices]
                halls = self.env["dsl.sl"].concat(*[h for h in inv_halls if h])
            if not halls and rec.student_id.hall_allocation_ids:
                halls = rec.student_id.hall_allocation_ids.mapped("sl_id")
            rec.hall_ids = halls
            rec.sl_id = halls[:1]

            semesters = fees.mapped("semester_id") or invoices.mapped("semester_id")
            if not semesters and rec.student_id.hall_allocation_ids:
                semesters = rec.student_id.hall_allocation_ids.mapped("semester_id")
            rec.semester_ids = semesters
            rec.semester_id = semesters[:1]
            rec._compute_payment_history()

    @api.onchange("other_fee_product_id")
    def _onchange_other_fee_product_id(self):
        for rec in self:
            if rec.is_other_fee and rec.other_fee_product_id and rec.other_fee_product_id.lst_price > 0:
                rec.collection_amount = rec.other_fee_product_id.lst_price

    @api.depends("student_id")
    def _compute_payment_history(self):
        for rec in self:
            if not rec.student_id:
                rec.history_collection_ids = self.env["dsl.smart.billing.collection"]
                rec.history_payment_ids = self.env["account.payment"]
                rec.history_payment_count = 0
                continue

            # 1. Previous collections made via Smart Billing
            domain = [
                ("student_id", "=", rec.student_id.id),
                ("state", "=", "collected"),
            ]
            if rec.id and not isinstance(rec.id, models.NewId):
                domain.append(("id", "!=", rec.id))
            collections = self.env["dsl.smart.billing.collection"].search(
                domain, order="collection_date desc, id desc"
            )
            rec.history_collection_ids = collections

            # 2. Previous payments made directly in Accounting / Bank API for this student
            other_payments = self.env["account.payment"]
            if rec.student_id.partner_id:
                all_payments = self.env["account.payment"].sudo().search([
                    ("partner_id", "=", rec.student_id.partner_id.id),
                    ("payment_type", "=", "inbound"),
                    ("state", "in", ("posted", "paid")),
                ], order="date desc, id desc")
                excluded_payment_ids = (collections.mapped("payment_id") | rec.payment_id).ids
                other_payments = all_payments.filtered(lambda p: p.id not in excluded_payment_ids)

            rec.history_payment_ids = other_payments
            rec.history_payment_count = len(collections) + len(other_payments)

    @api.depends("student_id", "state", "fee_ids", "fee_id", "invoice_ids", "collection_type", "is_other_fee")
    def _compute_fee_totals(self):
        for rec in self:
            if rec.collection_type == "advance_payment" or (rec.is_other_fee and rec.state != "collected"):
                rec.currency_id = self.env.company.currency_id
                rec.total_amount = 0.0
                rec.due_amount = 0.0
            elif rec.is_other_fee and rec.state == "collected":
                invoices = rec.invoice_ids
                rec.currency_id = invoices[:1].currency_id or self.env.company.currency_id
                rec.total_amount = sum(invoices.mapped("amount_total"))
                rec.due_amount = sum(invoices.mapped("amount_residual"))
            elif rec.student_id:
                lines = rec._open_lines_for_student(rec.student_id) if rec.state == "draft" else self.env["dsl.smart.billing.fee.line"]
                fees = rec.fee_ids or rec.fee_id or lines.mapped("fee_id")
                invoices = rec.invoice_ids or (rec._open_invoices_for_student(rec.student_id) if rec.state == "draft" else self.env["account.move"])
                rec.currency_id = fees[:1].currency_id or invoices[:1].currency_id or self.env.company.currency_id
                if lines and set(invoices.ids).issubset(set((lines.mapped("invoice_id") | lines.mapped("late_fee_invoice_id")).ids)):
                    rec.total_amount = sum(lines.mapped("total_amount"))
                    rec.due_amount = sum(lines.mapped("amount_due"))
                else:
                    rec.total_amount = sum(invoices.mapped("amount_total"))
                    rec.due_amount = sum(invoices.mapped("amount_residual"))
            else:
                rec.currency_id = self.env.company.currency_id
                rec.total_amount = 0.0
                rec.due_amount = 0.0

    @api.depends("student_id", "state", "fee_ids", "fee_id", "invoice_ids", "sl_id", "semester_id", "collection_type", "is_other_fee")
    def _compute_fee_context(self):
        for rec in self:
            if rec.collection_type == "advance_payment" or rec.is_other_fee:
                halls = rec.sl_id or (rec.student_id.hall_allocation_ids.mapped("sl_id") if rec.student_id and rec.student_id.hall_allocation_ids else self.env["dsl.sl"])
                semesters = rec.semester_id or (rec.student_id.hall_allocation_ids.mapped("semester_id") if rec.student_id and rec.student_id.hall_allocation_ids else self.env["dsl.semester"])
                if not semesters and rec.student_id and rec.student_id.semester_id:
                    semesters = rec.student_id.semester_id
                rec.hall_ids = halls
                rec.semester_ids = semesters
                continue
            fees = rec._open_fees_for_student(rec.student_id) if rec.state == "draft" and rec.student_id else (rec.fee_ids or rec.fee_id)
            halls = fees.mapped("sl_id")
            semesters = fees.mapped("semester_id")
            if not halls and rec.invoice_ids:
                inv_halls = [rec._resolve_hall_for_invoice(inv) for inv in rec.invoice_ids]
                halls = self.env["dsl.sl"].concat(*[h for h in inv_halls if h])
            if not halls and rec.sl_id:
                halls = rec.sl_id
            if not semesters and rec.invoice_ids:
                semesters = rec.invoice_ids.mapped("semester_id")
            if not semesters and rec.semester_id:
                semesters = rec.semester_id
            rec.hall_ids = halls
            rec.semester_ids = semesters

    @api.depends("fee_id", "fee_ids", "invoice_ids", "invoice_ids.semester_type_id", "invoice_ids.semester_year", "invoice_ids.start_date", "invoice_ids.end_date", "student_id")
    def _compute_collection_semester_details(self):
        for rec in self:
            sem_type = False
            sem_year = False
            start_d = False
            end_d = False

            for inv in rec.invoice_ids:
                if inv.semester_type_id and not sem_type:
                    sem_type = inv.semester_type_id
                if inv.semester_year and not sem_year:
                    sem_year = inv.semester_year
                if inv.start_date and not start_d:
                    start_d = inv.start_date
                if inv.end_date and not end_d:
                    end_d = inv.end_date

            if not sem_type or not sem_year or not start_d or not end_d:
                fees = rec.fee_id or rec.fee_ids
                for fee in fees:
                    if not sem_type and fee.semester_type_id:
                        sem_type = fee.semester_type_id
                    if not sem_year and fee.semester_year:
                        sem_year = fee.semester_year
                    line = fee.line_ids.filtered(lambda l: l.student_id == rec.student_id)[:1]
                    if line and line.renew_id:
                        if not start_d and line.renew_id.start_date:
                            start_d = line.renew_id.start_date
                        if not end_d and line.renew_id.end_date:
                            end_d = line.renew_id.end_date

            if not sem_type or not sem_year or not start_d or not end_d:
                if rec.student_id and rec.student_id.hall_allocation_ids:
                    alloc = rec.student_id.hall_allocation_ids[:1]
                    if not sem_type and alloc.semester_type_id:
                        sem_type = alloc.semester_type_id
                    if not sem_year and alloc.semester_year:
                        sem_year = alloc.semester_year
                    if not start_d and alloc.start_date:
                        start_d = alloc.start_date
                    if not end_d and alloc.end_date:
                        end_d = alloc.end_date

            rec.semester_type_id = sem_type
            rec.semester_year = sem_year
            rec.start_date = start_d
            rec.end_date = end_d

    @api.depends("start_date", "end_date")
    def _compute_collection_duration(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                rec.duration = f"{rec.start_date.strftime('%d %B %Y')} - {rec.end_date.strftime('%d %B %Y')}"
            elif rec.start_date:
                rec.duration = f"From {rec.start_date.strftime('%d %B %Y')}"
            elif rec.end_date:
                rec.duration = f"Until {rec.end_date.strftime('%d %B %Y')}"
            else:
                rec.duration = ""

    @api.depends("collection_amount", "currency_id")
    def _compute_amount_in_words(self):
        for rec in self:
            rec.amount_in_words = rec.currency_id.amount_to_text(rec.collection_amount) if rec.currency_id and rec.collection_amount else ""

    @api.constrains("collection_amount", "student_id", "collection_type", "is_other_fee")
    def _check_collection_amount(self):
        for rec in self:
            if rec.collection_amount <= 0:
                raise ValidationError(_("Collection amount must be greater than zero."))
            if (
                rec.collection_type != "advance_payment"
                and not rec.is_other_fee
                and rec.state == "draft"
                and rec.collection_amount > rec.due_amount
            ):
                raise ValidationError(_("Collection amount cannot exceed the student's total due."))

    def _create_other_fee_invoice(self):
        """Creates and posts an instant Customer Invoice for Other Fee collection."""
        self.ensure_one()
        if not self.other_fee_product_id:
            raise ValidationError(_("Please select a Fee Product for Other Fee collection."))
        if self.collection_amount <= 0:
            raise ValidationError(_("Collection amount must be greater than zero."))
        if not self.journal_id:
            raise ValidationError(_("Please select a Payment Method (Journal)."))

        comp = self.journal_id.company_id or self.env.company
        allocs = self.student_id.hall_allocation_ids
        alloc = self.env["dsl.sl.allocation.request"]
        if self.sl_id and allocs:
            alloc = allocs.filtered(lambda a: a.sl_id == self.sl_id and a.state == "provost_approved")[:1] or allocs.filtered(lambda a: a.sl_id == self.sl_id)[:1]
        if not alloc and allocs:
            alloc = allocs.filtered(lambda a: a.state == "provost_approved")[:1] or allocs[:1]

        hall = self.sl_id or (alloc.sl_id if alloc else False)
        sem = self.semester_id or (alloc.semester_id if alloc else False) or self.student_id.semester_id
        sem_type = (
            self.semester_type_id
            or (sem.semester_type_id if sem and sem.semester_type_id else False)
            or (alloc.semester_type_id if alloc else False)
            or self.student_id.semester_type_id
        )
        sem_year = (
            self.semester_year
            or (alloc.semester_year if alloc and alloc.semester_year else False)
            or self.student_id.semester_year
            or str((self.collection_date or fields.Date.context_today(self)).year)
        )
        start_d = self.start_date or (alloc.start_date if alloc else False)
        end_d = self.end_date or (alloc.end_date if alloc else False)

        product = self.other_fee_product_id.sudo()
        account = (
            product.property_account_income_id
            or product.categ_id.property_account_income_categ_id
        )
        line_label = product.name
        if sem:
            line_label = f"{product.name} - {sem.display_name or sem.name}"
            if sem_year:
                line_label = f"{line_label} ({sem_year})"

        line_vals = {
            "product_id": product.id,
            "name": line_label,
            "quantity": 1.0,
            "price_unit": self.collection_amount,
            "tax_ids": [(5, 0, 0)],
        }
        if account:
            line_vals["account_id"] = account.id

        inv_vals = {
            "partner_id": self.student_id.partner_id.id,
            "move_type": "out_invoice",
            "company_id": comp.id,
            "invoice_date": self.collection_date,
            "invoice_date_due": self.collection_date,
            "hall_billing_hall_id": hall.id if hall else False,
            "hall_billing_other_fee_collection_id": self.id,
            "sl_allocation_id": alloc.id if alloc else False,
            "semester_type_id": sem_type.id if sem_type else False,
            "semester_id": sem.id if sem else False,
            "semester_year": str(sem_year) if sem_year else False,
            "start_date": start_d,
            "end_date": end_d,
            "invoice_origin": self.name,
            "invoice_line_ids": [(0, 0, line_vals)],
        }
        inv = self.env["account.move"].sudo().create(inv_vals)
        inv.action_post()
        if "move_ids" in self.student_id._fields:
            self.student_id.sudo().write({"move_ids": [(4, inv.id)]})
        return inv, hall, sem

    def action_collect(self):
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.student_id.partner_id:
                raise ValidationError(_("Student does not have a linked partner/contact."))

            if rec.collection_type == "advance_payment":
                if rec.collection_amount <= 0:
                    raise ValidationError(_("Collection amount must be greater than zero."))
                if not rec.journal_id:
                    raise ValidationError(_("Please select a Payment Method (Journal)."))

                payment_vals = {
                    "partner_id": rec.student_id.partner_id.id,
                    "amount": rec.collection_amount,
                    "date": rec.collection_date,
                    "journal_id": rec.journal_id.id,
                    "payment_type": "inbound",
                    "partner_type": "customer",
                    "hall_billing_collection_id": rec.id,
                }
                if "memo" in self.env["account.payment"]._fields:
                    payment_vals["memo"] = rec.name
                elif "ref" in self.env["account.payment"]._fields:
                    payment_vals["ref"] = rec.name

                payment = self.env["account.payment"].sudo().create(payment_vals)
                payment.action_post()
                rec.payment_id = payment.id
                rec.write({"state": "collected", "collected_by_id": self.env.user.id})
                rec.message_post(body=_("Advance payment %(amount).2f collected via %(method)s for %(student)s.") % {
                    "amount": rec.collection_amount,
                    "method": rec.journal_id.display_name,
                    "student": rec.student_id.display_name,
                })
                continue

            if rec.is_other_fee:
                inv, hall, sem = rec._create_other_fee_invoice()
                invoices = inv
                fees = self.env["dsl.smart.billing.fee"]
                write_vals = {
                    "other_fee_invoice_id": inv.id,
                    "invoice_ids": [(6, 0, [inv.id])],
                    "fee_ids": [(5, 0, 0)],
                    "fee_id": False,
                }
                if hall and not rec.sl_id:
                    write_vals["sl_id"] = hall.id
                if sem and not rec.semester_id:
                    write_vals["semester_id"] = sem.id
                rec.write(write_vals)
            else:
                invoices = rec.invoice_ids.filtered(
                    lambda inv: inv.state == "posted" and inv.amount_residual > 0
                ).sorted(key=lambda inv: (inv.invoice_date_due or inv.invoice_date or fields.Date.context_today(self), inv.id))
                if not invoices:
                    invoices = rec._open_invoices_for_student(rec.student_id)
                if not invoices:
                    raise ValidationError(_("This student has no outstanding Hall fee invoices."))

                lines = rec._open_lines_for_student(rec.student_id)
                fees = lines.mapped("fee_id") or rec.fee_ids or (rec.fee_id if rec.fee_id else self.env["dsl.smart.billing.fee"])

                if rec.collection_amount > sum(invoices.mapped("amount_residual")):
                    raise ValidationError(_("Collection amount cannot exceed the student's total due."))
                if any(inv.partner_id != rec.student_id.partner_id for inv in invoices):
                    raise ValidationError(_("A fee invoice customer does not match the student contact."))
                if any(inv.company_id != rec.journal_id.company_id for inv in invoices):
                    raise ValidationError(_("Payment journal and invoices must belong to the same company."))
                payment_currency = rec.journal_id.currency_id or rec.journal_id.company_id.currency_id
                if any(inv.currency_id != payment_currency for inv in invoices):
                    raise ValidationError(_("All due invoices must use the payment journal's currency."))
                if payment_currency != rec.journal_id.company_id.currency_id:
                    raise ValidationError(_("Hall collections currently require a journal in the company currency."))

                write_vals = {
                    "invoice_ids": [(6, 0, invoices.ids)],
                }
                if fees:
                    write_vals["fee_ids"] = [(6, 0, fees.ids)]
                    write_vals["fee_id"] = fees[0].id
                rec.write(write_vals)

            payment = False
            if rec.payment_id:
                if rec.payment_id.state == "draft":
                    payment = rec.payment_id.sudo()
                    try:
                        update_vals = {
                            "partner_id": rec.student_id.partner_id.id,
                            "amount": rec.collection_amount,
                            "date": rec.collection_date,
                            "journal_id": rec.journal_id.id,
                        }
                        if "memo" in self.env["account.payment"]._fields:
                            update_vals["memo"] = rec.name
                        elif "ref" in self.env["account.payment"]._fields:
                            update_vals["ref"] = rec.name
                        payment.write(update_vals)
                        payment.action_post()
                    except Exception:
                        try:
                            payment.action_cancel()
                        except Exception:
                            pass
                        payment = False
                elif rec.payment_id.state in ("paid", "in_process") or (rec.payment_id.move_id and rec.payment_id.move_id.state == "posted"):
                    try:
                        old_p = rec.payment_id.sudo()
                        if old_p.move_id:
                            old_p.move_id.line_ids.remove_move_reconcile()
                            if old_p.move_id.state != "cancel":
                                old_p.move_id.button_cancel()
                        if old_p.state != "canceled":
                            old_p.with_context(force_delete=True).action_cancel()
                    except Exception:
                        pass
                    rec.payment_id = False

            if not payment:
                payment_vals = {
                    "partner_id": rec.student_id.partner_id.id,
                    "amount": rec.collection_amount,
                    "date": rec.collection_date,
                    "journal_id": rec.journal_id.id,
                    "payment_type": "inbound",
                    "partner_type": "customer",
                    "hall_billing_collection_id": rec.id,
                }
                if "memo" in self.env["account.payment"]._fields:
                    payment_vals["memo"] = rec.name
                elif "ref" in self.env["account.payment"]._fields:
                    payment_vals["ref"] = rec.name
                payment = self.env["account.payment"].sudo().create(payment_vals)
                payment.action_post()
                rec.payment_id = payment.id

            rec._reconcile_payment(payment, invoices)
            rec.write({"state": "collected", "collected_by_id": self.env.user.id})
            rec.message_post(body=_("Payment %(amount).2f collected via %(method)s for %(student)s across %(count)s invoice(s).") % {
                "amount": rec.collection_amount,
                "method": rec.journal_id.display_name,
                "student": rec.student_id.display_name,
                "count": len(invoices),
            })

    def _reconcile_payment(self, payment, invoices):
        self.ensure_one()
        self.allocation_ids.sudo().unlink()
        payment_lines = payment.sudo().move_id.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable" and not line.reconciled
        )
        invoice_lines = invoices.sudo().line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable" and not line.reconciled
        )
        if payment_lines and invoice_lines:
            (payment_lines + invoice_lines).sudo().reconcile()
            allocations = []
            partials = payment_lines.matched_debit_ids | payment_lines.matched_credit_ids
            for partial in partials:
                invoice_line = partial.debit_move_id if partial.debit_move_id in invoice_lines else partial.credit_move_id
                if invoice_line not in invoice_lines:
                    continue
                invoice = invoice_line.move_id
                fee = self.fee_ids.filtered(lambda record: invoice in (record.invoice_ids | record.late_fee_invoice_ids))[:1]
                allocations.append({
                    "collection_id": self.id,
                    "fee_id": fee.id if fee else False,
                    "invoice_id": invoice.id,
                    "amount": partial.amount,
                })
            allocated = sum(line["amount"] for line in allocations)
            if not self.currency_id.is_zero(self.collection_amount - allocated):
                raise ValidationError(_("Payment could not be fully matched to this student's invoices."))
            self.env["dsl.smart.billing.collection.allocation"].sudo().create(allocations)

    def _cancel_other_fee_invoice(self):
        """Cancels any instant invoice auto-generated by this Other Fee collection."""
        self.ensure_one()
        other_invs = self.other_fee_invoice_id.sudo() | self.env["account.move"].sudo().search([
            ("hall_billing_other_fee_collection_id", "=", self.id),
        ])
        for inv in other_invs:
            if inv.state != "cancel":
                rec_lines = inv.line_ids.filtered(
                    lambda l: l.account_id.account_type == "asset_receivable"
                )
                rec_lines.remove_move_reconcile()
                if inv.state == "posted":
                    inv.button_draft()
                inv.button_cancel()

    def _check_no_active_refunds(self):
        for rec in self:
            active_refunds = rec.refund_ids.filtered(lambda r: r.state == "refunded")
            if not active_refunds and rec.allocation_ids:
                inv_ids = rec.allocation_ids.mapped("invoice_id").ids
                refund_allocs = self.env["dsl.smart.billing.refund.allocation"].sudo().search([
                    ("invoice_id", "in", inv_ids),
                    ("refund_id.state", "=", "refunded"),
                ])
                for alloc in rec.allocation_ids:
                    inv = alloc.invoice_id
                    inv_refunds = refund_allocs.filtered(lambda ra: ra.invoice_id == inv)
                    inv_refunded_amt = sum(inv_refunds.mapped("amount"))
                    if inv_refunded_amt > 0 and (inv.hall_paid_amount - alloc.amount) < inv_refunded_amt - 0.001:
                        active_refunds |= inv_refunds.mapped("refund_id")
            if active_refunds:
                raise UserError(_(
                    "Cannot reset or cancel collection %(col)s because it already has processed refund(s): %(refs)s. "
                    "Please cancel or reset the refund(s) first."
                ) % {
                    "col": rec.name,
                    "refs": ", ".join(active_refunds.mapped("name")),
                })

    def action_reset_to_draft(self):
        if not (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            raise UserError(_("Only a Hall Admin or Accounts Officer can reset a collection to draft."))
        self._check_no_active_refunds()
        for rec in self:
            if rec.state == "draft":
                continue
            if rec.payment_id:
                payment = rec.payment_id.sudo()
                if payment.move_id:
                    rec_lines = payment.move_id.line_ids.filtered(
                        lambda l: l.account_id.account_type == "asset_receivable"
                    )
                    rec_lines.remove_move_reconcile()
                    if payment.move_id.state != "cancel":
                        payment.move_id.button_cancel()
                if payment.state != "canceled":
                    payment.with_context(force_delete=True).action_cancel()
                rec.payment_id = False
            rec._cancel_other_fee_invoice()
            rec.allocation_ids.sudo().unlink()
            rec.write({
                "other_fee_invoice_id": False,
                "invoice_ids": [(5, 0, 0)],
                "state": "draft",
            })
            if rec.student_id and rec.collection_type != "advance_payment" and not rec.is_other_fee:
                invoices = rec._open_invoices_for_student(rec.student_id)
                lines = rec._open_lines_for_student(rec.student_id)
                fees = lines.mapped("fee_id")
                update_vals = {
                    "invoice_ids": [(6, 0, invoices.ids)],
                    "fee_ids": [(6, 0, fees.ids)],
                    "fee_id": fees[0].id if fees else False,
                }
                total_due = sum(invoices.mapped("amount_residual"))
                if total_due > 0 and rec.collection_amount > total_due:
                    update_vals["collection_amount"] = total_due
                rec.write(update_vals)
            rec.message_post(body=_("Collection reset to draft by %s. Previous payment cancelled. Amount and payment details can now be adjusted.") % self.env.user.display_name)

    def action_cancel(self):
        if not (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            raise UserError(_("Only a Hall Admin or Accounts Officer can cancel a collection."))
        self._check_no_active_refunds()
        for rec in self:
            if rec.payment_id:
                payment = rec.payment_id.sudo()
                if payment.move_id:
                    rec_lines = payment.move_id.line_ids.filtered(
                        lambda l: l.account_id.account_type == "asset_receivable"
                    )
                    rec_lines.remove_move_reconcile()
                    if payment.move_id.state != "cancel":
                        payment.move_id.button_cancel()
                if payment.state != "canceled":
                    payment.with_context(force_delete=True).action_cancel()
            rec._cancel_other_fee_invoice()
            rec.allocation_ids.sudo().unlink()
            rec.state = "cancelled"
            rec.message_post(body=_("Collection cancelled by %s.") % self.env.user.display_name)

    def unlink(self):
        for rec in self:
            if rec.state == "collected":
                raise UserError(_("You cannot delete a collected payment directly. Please reset it to draft or cancel it first."))
        return super().unlink()

    def action_view_payment(self):
        self.ensure_one()
        if not self.payment_id:
            raise UserError(_("No payment has been created yet."))
        return {
            "name": _("Payment"),
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "form",
            "res_id": self.payment_id.id,
        }

    def action_create_refund(self):
        self.ensure_one()
        if self.state != "collected":
            raise UserError(_("Only a collected payment can be refunded."))
        refund_type = "advance_refund" if self.collection_type == "advance_payment" else "invoice_refund"
        ctx = {
            "default_student_id": self.student_id.id,
            "default_refund_type": refund_type,
            "default_collection_id": self.id,
            "default_journal_id": self.journal_id.id,
            "default_sl_id": self.sl_id.id if self.sl_id else False,
            "default_semester_id": self.semester_id.id if self.semester_id else False,
        }
        if refund_type == "invoice_refund":
            refundable_invs = (self.allocation_ids.mapped("invoice_id") | self.invoice_ids).filtered(
                lambda inv: inv.hall_refundable_amount > 0.001
            )
            if refundable_invs:
                ctx["default_invoice_ids"] = [(6, 0, refundable_invs.ids)]
                ctx["default_refund_amount"] = min(self.collection_amount, sum(refundable_invs.mapped("hall_refundable_amount")))
        else:
            adv_amt = self.env["dsl.smart.billing.refund"]._get_student_advance_amount(self.student_id, company=self.company_id or self.env.company)
            ctx["default_refund_amount"] = min(self.collection_amount, adv_amt) if adv_amt > 0 else self.collection_amount

        return {
            "name": _("Refund Payment"),
            "type": "ir.actions.act_window",
            "res_model": "dsl.smart.billing.refund",
            "view_mode": "form",
            "target": "current",
            "context": ctx,
        }

    def action_view_refunds(self):
        self.ensure_one()
        if len(self.refund_ids) == 1:
            return {
                "name": _("Refund"),
                "type": "ir.actions.act_window",
                "res_model": "dsl.smart.billing.refund",
                "view_mode": "form",
                "res_id": self.refund_ids.id,
            }
        return {
            "name": _("Refunds"),
            "type": "ir.actions.act_window",
            "res_model": "dsl.smart.billing.refund",
            "view_mode": "list,form",
            "domain": [("id", "in", self.refund_ids.ids)],
        }

