# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AccountPaymentRefundInherit(models.Model):
    _inherit = "account.payment"

    hall_billing_refund_id = fields.Many2one(
        "dsl.smart.billing.refund", string="Hall Billing Refund", copy=False,
    )


class AccountMoveRefundInherit(models.Model):
    _inherit = "account.move"

    hall_billing_refund_id = fields.Many2one(
        "dsl.smart.billing.refund", string="Hall Billing Refund", index=True, copy=False,
    )
    hall_paid_amount = fields.Monetary(
        string="Paid Amount",
        currency_field="currency_id",
        compute="_compute_hall_refund_amounts",
    )
    hall_refunded_amount = fields.Monetary(
        string="Already Refunded",
        currency_field="currency_id",
        compute="_compute_hall_refund_amounts",
    )
    hall_refundable_amount = fields.Monetary(
        string="Refundable Balance",
        currency_field="currency_id",
        compute="_compute_hall_refund_amounts",
    )

    @api.depends("state", "amount_total", "amount_residual", "payment_state", "reversal_move_ids", "reversal_move_ids.state")
    def _compute_hall_refund_amounts(self):
        RefundAlloc = self.env["dsl.smart.billing.refund.allocation"].sudo()
        for move in self:
            if move.move_type != "out_invoice" or move.state != "posted":
                move.hall_paid_amount = 0.0
                move.hall_refunded_amount = 0.0
                move.hall_refundable_amount = 0.0
                continue

            paid = max(0.0, float(move.amount_total or 0.0) - float(move.amount_residual or 0.0))
            allocs = RefundAlloc.search([
                ("invoice_id", "=", move.id),
                ("refund_id.state", "=", "refunded"),
            ])
            refunded = sum(allocs.mapped("amount"))

            # Include any standalone posted credit notes linked via reversed_entry_id not created by smart billing refund
            standalone_cn = move.sudo().reversal_move_ids.filtered(
                lambda m: m.move_type == "out_refund" and m.state == "posted" and not m.hall_billing_refund_id
            )
            if standalone_cn:
                refunded += sum(standalone_cn.mapped("amount_total"))

            move.hall_paid_amount = paid
            move.hall_refunded_amount = refunded
            move.hall_refundable_amount = max(0.0, paid - refunded)


class DslSmartBillingRefundAllocation(models.Model):
    _name = "dsl.smart.billing.refund.allocation"
    _description = "Hall Refund Invoice Allocation"

    refund_id = fields.Many2one(
        "dsl.smart.billing.refund", required=True, ondelete="cascade", index=True,
    )
    fee_id = fields.Many2one("dsl.smart.billing.fee", required=False, readonly=True)
    invoice_id = fields.Many2one("account.move", string="Original Invoice", required=False, readonly=True)
    credit_note_id = fields.Many2one("account.move", string="Credit Note", required=False, readonly=True)
    sl_id = fields.Many2one("dsl.sl", string="Hall", compute="_compute_sl_and_semester", store=True, index=True)
    semester_id = fields.Many2one("dsl.semester", string="Semester", compute="_compute_sl_and_semester", store=True)
    currency_id = fields.Many2one(related="refund_id.currency_id")
    amount = fields.Monetary(string="Refunded Amount", required=True, readonly=True)

    @api.depends("fee_id.sl_id", "invoice_id", "refund_id.sl_id", "refund_id.semester_id")
    def _compute_sl_and_semester(self):
        for rec in self:
            hall = rec.fee_id.sl_id if rec.fee_id else False
            if not hall and rec.invoice_id and hasattr(rec.refund_id, "_resolve_hall_for_invoice"):
                hall = rec.refund_id._resolve_hall_for_invoice(rec.invoice_id)
            if not hall and rec.refund_id.sl_id:
                hall = rec.refund_id.sl_id
            rec.sl_id = hall

            sem = rec.fee_id.semester_id if rec.fee_id else False
            if not sem and rec.invoice_id and rec.invoice_id.semester_id:
                sem = rec.invoice_id.semester_id
            if not sem and rec.refund_id.semester_id:
                sem = rec.refund_id.semester_id
            rec.semester_id = sem


class DslSmartBillingRefund(models.Model):
    _name = "dsl.smart.billing.refund"
    _description = "Hall Payment Refund"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "refund_date desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default="New")
    refund_type = fields.Selection([
        ("invoice_refund", "Invoice / Fee Refund"),
        ("advance_refund", "Advance Payment Refund"),
    ], string="Refund Type", default="invoice_refund", required=True, tracking=True)

    collection_id = fields.Many2one(
        "dsl.smart.billing.collection", string="Source Receipt", copy=False, tracking=True,
    )
    fee_id = fields.Many2one("dsl.smart.billing.fee", string="Primary Fee Record", copy=False)
    fee_ids = fields.Many2many(
        "dsl.smart.billing.fee", "dsl_smart_billing_refund_fee_rel",
        "refund_id", "fee_id", string="Student Fee Records", copy=False,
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
        "dsl.sl", string="Hall", compute="_compute_refund_hall", store=True, readonly=False,
    )
    semester_id = fields.Many2one(
        "dsl.semester", string="Semester", compute="_compute_refund_semester", store=True, readonly=False,
    )
    semester_type_id = fields.Many2one(
        "dsl.semester.type", compute="_compute_refund_semester_details", store=True, string="Semester Type",
    )
    semester_year = fields.Char(
        compute="_compute_refund_semester_details", store=True, string="Semester Year",
    )
    start_date = fields.Date(
        compute="_compute_refund_semester_details", store=True, string="Start Date",
    )
    end_date = fields.Date(
        compute="_compute_refund_semester_details", store=True, string="End Date",
    )
    duration = fields.Char(compute="_compute_refund_duration", string="Duration")
    hall_ids = fields.Many2many("dsl.sl", compute="_compute_refund_context", string="Halls")
    semester_ids = fields.Many2many("dsl.semester", compute="_compute_refund_context", string="Semesters")

    currency_id = fields.Many2one("res.currency", compute="_compute_refund_totals", string="Currency")
    total_billed_amount = fields.Monetary(compute="_compute_refund_totals", string="Total Billed")
    total_paid_amount = fields.Monetary(compute="_compute_refund_totals", string="Total Paid")
    already_refunded_amount = fields.Monetary(compute="_compute_refund_totals", string="Already Refunded")
    available_advance_amount = fields.Monetary(compute="_compute_refund_totals", string="Available Advance")
    refundable_amount = fields.Monetary(compute="_compute_refund_totals", string="Max Refundable")

    refund_amount = fields.Monetary(string="Refund Amount", required=True, tracking=True)
    refund_date = fields.Date(string="Refund Date", default=fields.Date.context_today, required=True, tracking=True)
    journal_id = fields.Many2one(
        "account.journal", string="Payment Method", required=True,
        domain="[('type', 'in', ('bank', 'cash'))]", tracking=True,
    )
    payment_id = fields.Many2one("account.payment", string="Refund Payment", readonly=True, copy=False)
    invoice_ids = fields.Many2many(
        "account.move", "dsl_smart_billing_refund_invoice_rel",
        "refund_id", "invoice_id", string="Paid Invoices", copy=False,
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]",
    )
    credit_note_ids = fields.Many2many(
        "account.move", "dsl_smart_billing_refund_cn_rel",
        "refund_id", "move_id", string="Credit Notes", readonly=True, copy=False,
    )
    credit_note_count = fields.Integer(compute="_compute_credit_note_count", string="Credit Notes")
    allocation_ids = fields.One2many(
        "dsl.smart.billing.refund.allocation", "refund_id", string="Refund Allocations", readonly=True,
    )
    state = fields.Selection(
        [("draft", "Draft"), ("refunded", "Refunded"), ("cancelled", "Cancelled")],
        string="Status", default="draft", tracking=True,
    )
    notes = fields.Text(string="Refund Reason / Remarks", tracking=True)
    refunded_by_id = fields.Many2one("res.users", string="Refunded By", readonly=True, copy=False, tracking=True)
    amount_in_words = fields.Char(compute="_compute_amount_in_words")

    history_refund_ids = fields.Many2many(
        "dsl.smart.billing.refund",
        compute="_compute_refund_history",
        string="Previous Refunds",
        readonly=True,
    )
    history_collection_ids = fields.Many2many(
        "dsl.smart.billing.collection",
        compute="_compute_refund_history",
        string="Previous Collections",
        readonly=True,
    )
    history_count = fields.Integer(
        compute="_compute_refund_history",
        string="History Count",
    )

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    @api.model
    def _resolve_hall_for_invoice(self, inv):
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
    def _get_student_advance_lines(self, student, company=None):
        if not student or not student.partner_id:
            return self.env["account.move.line"].sudo()
        comp = company or self.env.company
        return self.env["account.move.line"].sudo().search([
            ("partner_id", "=", student.partner_id.commercial_partner_id.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("amount_residual", "<", 0),
            ("company_id", "=", comp.id),
        ], order="date asc, id asc")

    @api.model
    def _get_student_advance_amount(self, student, company=None):
        lines = self._get_student_advance_lines(student, company=company)
        return sum(abs(l.amount_residual) for l in lines)

    @api.model
    def _refundable_invoices_for_student(self, student):
        """Finds posted Hall invoices for the student that have a positive refundable balance (paid > already refunded)."""
        if not student:
            return self.env["account.move"]

        fee_lines = self.env["dsl.smart.billing.fee.line"].sudo().search([
            ("student_id", "=", student.id),
        ])
        fee_invoices = (fee_lines.mapped("invoice_id") | fee_lines.mapped("late_fee_invoice_id")).filtered(
            lambda inv: inv.move_type == "out_invoice" and inv.state == "posted"
        )

        student_moves = student.move_ids.filtered(
            lambda inv: inv.move_type == "out_invoice" and inv.state == "posted"
        )

        partner_invoices = self.env["account.move"]
        if student.partner_id:
            partner_invoices = self.env["account.move"].sudo().search([
                ("partner_id", "=", student.partner_id.id),
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                "|", "|", "|", "|",
                ("sl_allocation_id", "!=", False),
                ("sl_allocation_renew_id", "!=", False),
                ("sl_transfer_id", "!=", False),
                ("hall_billing_hall_id", "!=", False),
                ("id", "in", student.move_ids.ids),
            ])

        all_invoices = (fee_invoices | student_moves | partner_invoices).filtered(
            lambda inv: inv.hall_refundable_amount > 0.001
        ).sorted(
            key=lambda inv: (inv.invoice_date or inv.invoice_date_due or fields.Date.context_today(self), inv.id)
        )
        return all_invoices

    @api.model
    def _fees_for_invoices(self, student, invoices):
        if not student or not invoices:
            return self.env["dsl.smart.billing.fee"]
        lines = self.env["dsl.smart.billing.fee.line"].sudo().search([
            ("student_id", "=", student.id),
            "|",
            ("invoice_id", "in", invoices.ids),
            ("late_fee_invoice_id", "in", invoices.ids),
        ])
        return lines.mapped("fee_id")

    @api.model
    def _resolve_refund_product_and_account(self, invoice):
        """Resolves product and income account for the refund credit note with safe fallbacks."""
        Param = self.env["ir.config_parameter"].sudo()
        product = self.env["product.product"].sudo()

        refund_prod_id = int(Param.get_param("dsl_hall_core.sl_refund_product_id", 0) or 0)
        if refund_prod_id:
            product = self.env["product.product"].sudo().browse(refund_prod_id).exists()

        orig_prod_lines = invoice.sudo().invoice_line_ids.filtered(
            lambda l: l.display_type in (False, "product")
        ) if invoice else self.env["account.move.line"].sudo()

        if not product and orig_prod_lines:
            product = orig_prod_lines.filtered(lambda l: l.product_id)[:1].product_id

        if not product:
            ref_prod = self.env.ref("dsl_smart_billing.product_hall_fee_refund", raise_if_not_found=False)
            if ref_prod:
                product = ref_prod.sudo().exists()

        if not product:
            rent_prod_id = int(Param.get_param("dsl_hall_core.sl_rent_product_id", 0) or 0)
            if rent_prod_id:
                product = self.env["product.product"].sudo().browse(rent_prod_id).exists()

        if not product:
            reg_prod_id = int(Param.get_param("dsl_hall_core.sl_registration_product_id", 0) or 0)
            if reg_prod_id:
                product = self.env["product.product"].sudo().browse(reg_prod_id).exists()

        account = self.env["account.account"].sudo()
        if orig_prod_lines and orig_prod_lines[:1].account_id:
            account = orig_prod_lines[:1].account_id
        elif product:
            account = (
                product.property_account_income_id
                or product.categ_id.property_account_income_categ_id
            )
        return product, account

    # -------------------------------------------------------------------------
    # Computed Fields
    # -------------------------------------------------------------------------
    @api.depends("credit_note_ids")
    def _compute_credit_note_count(self):
        for rec in self:
            rec.credit_note_count = len(rec.credit_note_ids)

    @api.depends("fee_id.sl_id", "fee_ids.sl_id", "invoice_ids", "student_id")
    def _compute_refund_hall(self):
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
    def _compute_refund_semester(self):
        for rec in self:
            sem = rec.fee_id.semester_id or rec.fee_ids.mapped("semester_id")[:1]
            if not sem and rec.invoice_ids:
                sem = rec.invoice_ids.filtered(lambda i: i.semester_id)[:1].semester_id
            if not sem and rec.student_id:
                sem = rec.student_id.semester_id or (
                    rec.student_id.hall_allocation_ids[:1].semester_id
                    if rec.student_id.hall_allocation_ids
                    else False
                )
            rec.semester_id = sem

    @api.depends(
        "fee_id", "fee_ids", "invoice_ids",
        "invoice_ids.semester_type_id", "invoice_ids.semester_year",
        "invoice_ids.start_date", "invoice_ids.end_date", "student_id"
    )
    def _compute_refund_semester_details(self):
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
    def _compute_refund_duration(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                rec.duration = f"{rec.start_date.strftime('%d %B %Y')} - {rec.end_date.strftime('%d %B %Y')}"
            elif rec.start_date:
                rec.duration = f"From {rec.start_date.strftime('%d %B %Y')}"
            elif rec.end_date:
                rec.duration = f"Until {rec.end_date.strftime('%d %B %Y')}"
            else:
                rec.duration = ""

    @api.depends("student_id", "state", "fee_ids", "fee_id", "invoice_ids", "sl_id", "semester_id", "refund_type")
    def _compute_refund_context(self):
        for rec in self:
            if rec.refund_type == "advance_refund":
                halls = rec.sl_id or (
                    rec.student_id.hall_allocation_ids.mapped("sl_id")
                    if rec.student_id and rec.student_id.hall_allocation_ids
                    else self.env["dsl.sl"]
                )
                semesters = rec.semester_id or (
                    rec.student_id.hall_allocation_ids.mapped("semester_id")
                    if rec.student_id and rec.student_id.hall_allocation_ids
                    else self.env["dsl.semester"]
                )
                if not semesters and rec.student_id and rec.student_id.semester_id:
                    semesters = rec.student_id.semester_id
                rec.hall_ids = halls
                rec.semester_ids = semesters
                continue

            inv_halls = [rec._resolve_hall_for_invoice(inv) for inv in rec.invoice_ids]
            halls = self.env["dsl.sl"].concat(*[h for h in inv_halls if h])
            if not halls and rec.sl_id:
                halls = rec.sl_id
            if not halls and rec.student_id and rec.student_id.hall_allocation_ids:
                halls = rec.student_id.hall_allocation_ids.mapped("sl_id")

            semesters = rec.invoice_ids.mapped("semester_id")
            if not semesters and rec.semester_id:
                semesters = rec.semester_id
            if not semesters and rec.student_id and rec.student_id.hall_allocation_ids:
                semesters = rec.student_id.hall_allocation_ids.mapped("semester_id")

            rec.hall_ids = halls
            rec.semester_ids = semesters

    @api.depends(
        "student_id", "state", "refund_type", "invoice_ids",
        "invoice_ids.amount_total", "invoice_ids.amount_residual",
        "invoice_ids.hall_paid_amount", "invoice_ids.hall_refunded_amount",
        "invoice_ids.hall_refundable_amount",
    )
    def _compute_refund_totals(self):
        for rec in self:
            comp = rec.company_id or self.env.company
            rec.currency_id = (
                rec.invoice_ids[:1].currency_id
                or comp.currency_id
                or self.env.company.currency_id
            )
            adv_amt = rec._get_student_advance_amount(rec.student_id, company=comp) if rec.student_id else 0.0
            rec.available_advance_amount = adv_amt

            if rec.refund_type == "advance_refund":
                rec.total_billed_amount = 0.0
                rec.total_paid_amount = adv_amt
                rec.already_refunded_amount = 0.0
                rec.refundable_amount = adv_amt
            elif rec.student_id:
                invoices = rec.invoice_ids
                rec.total_billed_amount = sum(invoices.mapped("amount_total"))
                rec.total_paid_amount = sum(invoices.mapped("hall_paid_amount"))
                rec.already_refunded_amount = sum(invoices.mapped("hall_refunded_amount"))
                rec.refundable_amount = sum(invoices.mapped("hall_refundable_amount"))
            else:
                rec.total_billed_amount = 0.0
                rec.total_paid_amount = 0.0
                rec.already_refunded_amount = 0.0
                rec.refundable_amount = 0.0

    @api.depends("refund_amount", "currency_id")
    def _compute_amount_in_words(self):
        for rec in self:
            rec.amount_in_words = (
                rec.currency_id.amount_to_text(rec.refund_amount)
                if rec.currency_id and rec.refund_amount
                else ""
            )

    @api.depends("student_id")
    def _compute_refund_history(self):
        for rec in self:
            if not rec.student_id:
                rec.history_refund_ids = self.env["dsl.smart.billing.refund"]
                rec.history_collection_ids = self.env["dsl.smart.billing.collection"]
                rec.history_count = 0
                continue

            ref_domain = [
                ("student_id", "=", rec.student_id.id),
                ("state", "=", "refunded"),
            ]
            if rec.id and not isinstance(rec.id, models.NewId):
                ref_domain.append(("id", "!=", rec.id))
            refunds = self.env["dsl.smart.billing.refund"].sudo().search(
                ref_domain, order="refund_date desc, id desc"
            )
            collections = self.env["dsl.smart.billing.collection"].sudo().search([
                ("student_id", "=", rec.student_id.id),
                ("state", "=", "collected"),
            ], order="collection_date desc, id desc")

            rec.history_refund_ids = refunds
            rec.history_collection_ids = collections
            rec.history_count = len(refunds) + len(collections)

    # -------------------------------------------------------------------------
    # CRUD & Onchange
    # -------------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("dsl.smart.billing.refund") or "New"
            if vals.get("refund_type", "invoice_refund") == "invoice_refund" and vals.get("student_id") and not vals.get("invoice_ids"):
                student = self.env["dsl.student"].browse(vals["student_id"])
                invoices = self._refundable_invoices_for_student(student)
                if invoices:
                    vals["invoice_ids"] = [(6, 0, invoices.ids)]
                fees = self._fees_for_invoices(student, invoices)
                if fees:
                    vals["fee_ids"] = [(6, 0, fees.ids)]
                    vals["fee_id"] = fees[0].id
        return super().create(vals_list)

    def write(self, vals):
        protected = {"fee_id", "fee_ids", "student_id", "invoice_ids", "refund_amount", "refund_date", "journal_id", "refund_type"}
        if vals.get("state") != "draft" and protected.intersection(vals) and any(rec.state != "draft" for rec in self):
            raise UserError(_("A processed refund cannot be edited. Reset to draft or cancel it first."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.state == "refunded":
                raise UserError(_("You cannot delete a confirmed refund directly. Please reset it to draft or cancel it first."))
        return super().unlink()

    @api.onchange("student_id", "refund_type")
    def _onchange_student_or_type(self):
        for rec in self:
            if not rec.student_id:
                rec.invoice_ids = self.env["account.move"]
                rec.fee_ids = self.env["dsl.smart.billing.fee"]
                rec.fee_id = False
                rec.refund_amount = 0.0
                rec.sl_id = False
                rec.semester_id = False
                rec.hall_ids = self.env["dsl.sl"]
                rec.semester_ids = self.env["dsl.semester"]
                continue

            if rec.refund_type == "advance_refund":
                rec.invoice_ids = self.env["account.move"]
                rec.fee_ids = self.env["dsl.smart.billing.fee"]
                rec.fee_id = False
                adv = rec._get_student_advance_amount(rec.student_id, company=rec.company_id or self.env.company)
                rec.available_advance_amount = adv
                rec.refundable_amount = adv
                rec.refund_amount = adv

                halls = rec.student_id.hall_allocation_ids.mapped("sl_id") if rec.student_id.hall_allocation_ids else self.env["dsl.sl"]
                semesters = rec.student_id.hall_allocation_ids.mapped("semester_id") if rec.student_id.hall_allocation_ids else self.env["dsl.semester"]
                if not semesters and rec.student_id.semester_id:
                    semesters = rec.student_id.semester_id
                rec.hall_ids = halls
                rec.sl_id = halls[:1]
                rec.semester_ids = semesters
                rec.semester_id = rec.student_id.semester_id or semesters[:1]
                rec._compute_refund_history()
                continue

            # Invoice / Fee Refund
            if rec.collection_id and rec.collection_id.student_id == rec.student_id and rec.collection_id.invoice_ids:
                invoices = rec.collection_id.invoice_ids.filtered(lambda inv: inv.hall_refundable_amount > 0.001)
            else:
                invoices = rec._refundable_invoices_for_student(rec.student_id)

            rec.invoice_ids = invoices
            fees = rec._fees_for_invoices(rec.student_id, invoices)
            rec.fee_ids = fees
            rec.fee_id = fees[:1]

            rec._compute_refund_totals()
            rec.refund_amount = rec.refundable_amount

            inv_halls = [rec._resolve_hall_for_invoice(inv) for inv in invoices]
            halls = self.env["dsl.sl"].concat(*[h for h in inv_halls if h])
            if not halls and rec.student_id.hall_allocation_ids:
                halls = rec.student_id.hall_allocation_ids.mapped("sl_id")
            rec.hall_ids = halls
            rec.sl_id = halls[:1]

            semesters = invoices.mapped("semester_id")
            if not semesters and rec.student_id.hall_allocation_ids:
                semesters = rec.student_id.hall_allocation_ids.mapped("semester_id")
            rec.semester_ids = semesters
            rec.semester_id = semesters[:1]
            rec._compute_refund_history()

    @api.onchange("invoice_ids")
    def _onchange_invoice_ids(self):
        for rec in self:
            if rec.refund_type == "invoice_refund":
                rec._compute_refund_totals()
                if rec.refund_amount <= 0 or rec.refund_amount > rec.refundable_amount:
                    rec.refund_amount = rec.refundable_amount

    @api.constrains("refund_amount", "student_id", "refund_type")
    def _check_refund_amount(self):
        for rec in self:
            if rec.refund_amount <= 0:
                raise ValidationError(_("Refund amount must be greater than zero."))
            if rec.state == "draft" and rec.refundable_amount > 0 and rec.refund_amount > rec.refundable_amount + 0.001:
                raise ValidationError(_("Refund amount cannot exceed the maximum refundable balance (%(max).2f).") % {
                    "max": rec.refundable_amount,
                })

    # -------------------------------------------------------------------------
    # Business Actions
    # -------------------------------------------------------------------------
    def action_refund(self):
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.student_id.partner_id:
                raise ValidationError(_("Student does not have a linked partner/contact."))
            if rec.refund_amount <= 0:
                raise ValidationError(_("Refund amount must be greater than zero."))
            if not rec.journal_id:
                raise ValidationError(_("Please select a Payment Method (Journal)."))

            comp = rec.journal_id.company_id or self.env.company

            # -----------------------------------------------------------------
            # Mode 1: Advance Payment Refund
            # -----------------------------------------------------------------
            if rec.refund_type == "advance_refund":
                advance_lines = rec._get_student_advance_lines(rec.student_id, company=comp)
                avail_adv = sum(abs(l.amount_residual) for l in advance_lines)
                if avail_adv <= 0.001:
                    raise ValidationError(_("This student has no available Advance / Credit balance to refund."))
                if rec.refund_amount > avail_adv + 0.001:
                    raise ValidationError(_("Refund amount (%(req).2f) cannot exceed available advance balance (%(avail).2f).") % {
                        "req": rec.refund_amount,
                        "avail": avail_adv,
                    })

                payment_vals = {
                    "partner_id": rec.student_id.partner_id.id,
                    "amount": rec.refund_amount,
                    "date": rec.refund_date,
                    "journal_id": rec.journal_id.id,
                    "payment_type": "outbound",
                    "partner_type": "customer",
                    "hall_billing_refund_id": rec.id,
                }
                memo_label = f"{rec.name} - Advance Refund"
                if "memo" in self.env["account.payment"]._fields:
                    payment_vals["memo"] = memo_label
                elif "ref" in self.env["account.payment"]._fields:
                    payment_vals["ref"] = memo_label

                payment = self.env["account.payment"].sudo().create(payment_vals)
                payment.action_post()

                # Reconcile outbound payment debit line with unallocated advance credit lines
                pay_lines = payment.move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
                )
                lines_to_reconcile = self.env["account.move.line"].sudo()
                needed = rec.refund_amount
                for adv_line in advance_lines:
                    if needed <= 0.001:
                        break
                    lines_to_reconcile |= adv_line
                    needed -= abs(adv_line.amount_residual)

                if pay_lines and lines_to_reconcile:
                    (pay_lines | lines_to_reconcile).sudo().reconcile()

                rec.allocation_ids.sudo().unlink()
                self.env["dsl.smart.billing.refund.allocation"].sudo().create([{
                    "refund_id": rec.id,
                    "amount": rec.refund_amount,
                }])
                rec.write({
                    "payment_id": payment.id,
                    "state": "refunded",
                    "refunded_by_id": self.env.user.id,
                })
                rec.message_post(body=_("Advance refund of %(amount).2f processed via %(method)s for %(student)s.") % {
                    "amount": rec.refund_amount,
                    "method": rec.journal_id.display_name,
                    "student": rec.student_id.display_name,
                })
                continue

            # -----------------------------------------------------------------
            # Mode 2: Invoice / Fee Refund (Credit Note + Outbound Payment)
            # -----------------------------------------------------------------
            invoices = rec.invoice_ids.filtered(
                lambda inv: inv.move_type == "out_invoice" and inv.state == "posted" and inv.hall_refundable_amount > 0.001
            ).sorted(key=lambda inv: (inv.invoice_date or inv.invoice_date_due or fields.Date.context_today(self), inv.id))

            if not invoices:
                invoices = rec._refundable_invoices_for_student(rec.student_id)
            if not invoices:
                raise ValidationError(_("This student has no paid/refundable Hall invoices."))

            max_refundable = sum(invoices.mapped("hall_refundable_amount"))
            if rec.refund_amount > max_refundable + 0.001:
                raise ValidationError(_("Refund amount (%(req).2f) cannot exceed the maximum refundable balance (%(max).2f).") % {
                    "req": rec.refund_amount,
                    "max": max_refundable,
                })

            if any(inv.company_id != comp for inv in invoices):
                raise ValidationError(_("Payment journal and invoices must belong to the same company."))

            fees = rec._fees_for_invoices(rec.student_id, invoices)
            write_vals = {"invoice_ids": [(6, 0, invoices.ids)]}
            if fees:
                write_vals["fee_ids"] = [(6, 0, fees.ids)]
                write_vals["fee_id"] = fees[0].id
            rec.write(write_vals)

            rec.allocation_ids.sudo().unlink()
            created_cns = self.env["account.move"].sudo()
            allocations_vals = []
            remaining = float(rec.refund_amount)

            for inv in invoices:
                if remaining <= 0.001:
                    break
                avail = float(inv.hall_refundable_amount)
                alloc_amt = min(remaining, avail)
                if alloc_amt <= 0.001:
                    continue

                product, account = rec._resolve_refund_product_and_account(inv)
                inv_hall = rec._resolve_hall_for_invoice(inv) or rec.sl_id
                fee = fees.filtered(lambda f: inv in (f.invoice_ids | f.late_fee_invoice_ids))[:1]

                line_vals = {
                    "name": _("Hall Fee Refund (%s) against %s") % (rec.name, inv.name),
                    "quantity": 1.0,
                    "price_unit": alloc_amt,
                    "tax_ids": [(5, 0, 0)],
                }
                if product:
                    line_vals["product_id"] = product.id
                if account:
                    line_vals["account_id"] = account.id

                cn_vals = {
                    "partner_id": inv.partner_id.id,
                    "move_type": "out_refund",
                    "company_id": inv.company_id.id,
                    "invoice_date": rec.refund_date,
                    "invoice_date_due": rec.refund_date,
                    "reversed_entry_id": inv.id,
                    "invoice_origin": inv.name,
                    "ref": _("Refund %s against %s") % (rec.name, inv.name),
                    "hall_billing_refund_id": rec.id,
                    "hall_billing_hall_id": inv_hall.id if inv_hall else False,
                    "semester_type_id": inv.semester_type_id.id if inv.semester_type_id else False,
                    "semester_id": inv.semester_id.id if inv.semester_id else False,
                    "semester_year": inv.semester_year or False,
                    "start_date": inv.start_date,
                    "end_date": inv.end_date,
                    "invoice_line_ids": [(0, 0, line_vals)],
                }
                if hasattr(inv, "sl_allocation_id") and inv.sl_allocation_id:
                    cn_vals["sl_allocation_id"] = inv.sl_allocation_id.id
                if hasattr(inv, "sl_allocation_renew_id") and inv.sl_allocation_renew_id:
                    cn_vals["sl_allocation_renew_id"] = inv.sl_allocation_renew_id.id
                if hasattr(inv, "sl_transfer_id") and inv.sl_transfer_id:
                    cn_vals["sl_transfer_id"] = inv.sl_transfer_id.id

                cn = self.env["account.move"].sudo().create(cn_vals)
                cn.action_post()
                created_cns |= cn

                allocations_vals.append({
                    "refund_id": rec.id,
                    "fee_id": fee.id if fee else False,
                    "invoice_id": inv.id,
                    "credit_note_id": cn.id,
                    "amount": alloc_amt,
                })
                remaining -= alloc_amt

            # Create single Outbound Payment and reconcile with created Credit Notes
            payment_vals = {
                "partner_id": rec.student_id.partner_id.id,
                "amount": rec.refund_amount,
                "date": rec.refund_date,
                "journal_id": rec.journal_id.id,
                "payment_type": "outbound",
                "partner_type": "customer",
                "hall_billing_refund_id": rec.id,
            }
            if "memo" in self.env["account.payment"]._fields:
                payment_vals["memo"] = rec.name
            elif "ref" in self.env["account.payment"]._fields:
                payment_vals["ref"] = rec.name

            payment = self.env["account.payment"].sudo().create(payment_vals)
            payment.action_post()

            pay_lines = payment.move_id.line_ids.filtered(
                lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
            )
            cn_lines = created_cns.line_ids.filtered(
                lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
            )
            if pay_lines and cn_lines:
                (pay_lines | cn_lines).sudo().reconcile()

            if allocations_vals:
                self.env["dsl.smart.billing.refund.allocation"].sudo().create(allocations_vals)

            rec.write({
                "payment_id": payment.id,
                "credit_note_ids": [(6, 0, created_cns.ids)],
                "state": "refunded",
                "refunded_by_id": self.env.user.id,
            })
            rec.invoice_ids.invalidate_recordset(["hall_paid_amount", "hall_refunded_amount", "hall_refundable_amount"])
            rec.message_post(body=_("Refund of %(amount).2f processed via %(method)s for %(student)s across %(count)s invoice(s).") % {
                "amount": rec.refund_amount,
                "method": rec.journal_id.display_name,
                "student": rec.student_id.display_name,
                "count": len(allocations_vals),
            })

    def _cancel_accounting_entries(self):
        """Unreconciles and cancels the refund payment and credit notes linked to this refund."""
        self.ensure_one()
        if self.payment_id:
            payment = self.payment_id.sudo()
            if payment.move_id:
                rec_lines = payment.move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type == "asset_receivable"
                )
                rec_lines.remove_move_reconcile()
                if payment.move_id.state != "cancel":
                    payment.move_id.button_cancel()
            if payment.state != "canceled":
                payment.with_context(force_delete=True).action_cancel()

        for cn in self.credit_note_ids.sudo():
            if cn.state != "cancel":
                rec_lines = cn.line_ids.filtered(
                    lambda l: l.account_id.account_type == "asset_receivable"
                )
                rec_lines.remove_move_reconcile()
                if cn.state == "posted":
                    cn.button_draft()
                cn.button_cancel()

    def action_reset_to_draft(self):
        if not (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            raise UserError(_("Only a Hall Admin or Accounts Officer can reset a refund to draft."))
        for rec in self:
            if rec.state == "draft":
                continue
            rec._cancel_accounting_entries()
            rec.allocation_ids.sudo().unlink()
            rec.write({
                "payment_id": False,
                "credit_note_ids": [(5, 0, 0)],
                "state": "draft",
            })
            if rec.student_id and rec.refund_type == "invoice_refund":
                rec.invoice_ids.invalidate_recordset(["hall_paid_amount", "hall_refunded_amount", "hall_refundable_amount"])
                invoices = rec._refundable_invoices_for_student(rec.student_id)
                if invoices:
                    rec.write({"invoice_ids": [(6, 0, invoices.ids)]})
            rec.message_post(body=_("Refund reset to draft by %s. Previous refund payment and credit notes were cancelled.") % self.env.user.display_name)

    def action_cancel(self):
        if not (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            raise UserError(_("Only a Hall Admin or Accounts Officer can cancel a refund."))
        for rec in self:
            rec._cancel_accounting_entries()
            rec.allocation_ids.sudo().unlink()
            rec.state = "cancelled"
            if rec.invoice_ids:
                rec.invoice_ids.invalidate_recordset(["hall_paid_amount", "hall_refunded_amount", "hall_refundable_amount"])
            rec.message_post(body=_("Refund cancelled by %s.") % self.env.user.display_name)

    def action_view_payment(self):
        self.ensure_one()
        if not self.payment_id:
            raise UserError(_("No refund payment has been created yet."))
        return {
            "name": _("Refund Payment"),
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "form",
            "res_id": self.payment_id.id,
        }

    def action_view_credit_notes(self):
        self.ensure_one()
        if not self.credit_note_ids:
            raise UserError(_("No credit notes are linked to this refund."))
        if len(self.credit_note_ids) == 1:
            return {
                "name": _("Credit Note"),
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "view_mode": "form",
                "res_id": self.credit_note_ids.id,
            }
        return {
            "name": _("Credit Notes"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.credit_note_ids.ids)],
        }
