# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslSmartBillingReportWizard(models.TransientModel):
    _name = "dsl.smart.billing.report.wizard"
    _description = "Smart Billing Report Wizard"

    def _get_report_type_selection(self):
        selection = [
            ("collection_user", "Collector Sales Report"),
            ("student_wise", "Student Wise"),
        ]
        if (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            selection.insert(0, ("hall_wise", "Hall Wise"))
        return selection

    report_type = fields.Selection(
        selection=_get_report_type_selection,
        string="Report Type",
        required=True,
        default="collection_user",
    )
    date_from = fields.Date(string="From")
    date_to = fields.Date(string="To", default=fields.Date.context_today)
    sl_id = fields.Many2one("dsl.sl", string="Hall", domain="[('sl_type_id.search_code', '=', 'SH')]")
    level_ids = fields.Many2many("dsl.level", string="Levels", domain="[('sl_id', '=', sl_id)] if sl_id else []")
    user_id = fields.Many2one(
        "res.users", string="Collected By",
        default=lambda self: False if (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ) else self.env.user,
    )
    student_ids = fields.Many2many("dsl.student", string="Students")
    student_id = fields.Many2one(
        "dsl.student",
        string="Student",
        compute="_compute_legacy_student",
        inverse="_inverse_legacy_student",
        store=False,
    )
    state = fields.Selection(
        [
            ("all", "All"),
            ("draft", "Draft"),
            ("unpaid", "Unpaid"),
            ("partial", "Partially Paid"),
            ("paid", "Paid"),
            ("cancel", "Cancelled"),
        ],
        default="all",
        required=True,
        string="Fee Status",
    )

    @api.depends("student_ids")
    def _compute_legacy_student(self):
        for rec in self:
            rec.student_id = rec.student_ids[:1]

    def _inverse_legacy_student(self):
        for rec in self:
            if rec.student_id:
                rec.student_ids = [(4, rec.student_id.id)]

    @api.onchange("sl_id")
    def _onchange_sl_id(self):
        if self.sl_id and self.level_ids:
            self.level_ids = self.level_ids.filtered(lambda l: l.sl_id == self.sl_id)

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from and wizard.date_to and wizard.date_from > wizard.date_to:
                raise UserError(_("From date cannot be later than To date."))

    def action_print_report(self):
        self.ensure_one()
        if self.report_type == "hall_wise" and not (
            self.env.user.has_group("dsl_smart_billing.group_billing_admin")
            or self.env.user.has_group("dsl_smart_billing.group_billing_officer")
            or self.env.user.has_group("dsl_hall_core.group_accounts_officer")
        ):
            raise UserError(_("Only Hall Admin or Accounts Officer can print Hall Wise reports."))
        return self.env.ref("dsl_smart_billing.action_report_smart_billing_analysis").report_action(self)

    def _date_domain(self, field_name):
        domain = []
        if self.date_from:
            domain.append((field_name, ">=", self.date_from))
        if self.date_to:
            domain.append((field_name, "<=", self.date_to))
        return domain

    def _fee_domain(self):
        domain = []
        if self.sl_id:
            domain.append(("sl_id", "=", self.sl_id.id))
        if self.level_ids:
            domain.append(("level_id", "in", self.level_ids.ids))
        students = self.student_ids or (self.student_id if self.student_id else self.env["dsl.student"])
        if students:
            domain.append(("line_ids.student_id", "in", students.ids))
        if self.state != "all":
            domain.append(("state", "=", self.state))
        return domain

    def _collection_domain(self):
        domain = [("state", "=", "collected")] + self._date_domain("collection_date")
        if self.sl_id:
            domain.extend(["|", ("sl_id", "=", self.sl_id.id), ("allocation_ids.sl_id", "=", self.sl_id.id)])
        if self.level_ids:
            lines = self.env["dsl.smart.billing.fee.line"].search([("fee_id.level_id", "in", self.level_ids.ids)])
            domain.append(("student_id", "in", lines.mapped("student_id").ids))
        students = self.student_ids or (self.student_id if self.student_id else self.env["dsl.student"])
        if students:
            domain.append(("student_id", "in", students.ids))
        if self.user_id:
            domain.append(("collected_by_id", "=", self.user_id.id))
        return domain

    def _report_title(self):
        return dict(self._get_report_type_selection()).get(self.report_type, "")

    def _get_report_payload(self):
        self.ensure_one()
        Fee = self.env["dsl.smart.billing.fee"]
        Collection = self.env["dsl.smart.billing.collection"]
        students = self.student_ids or (self.student_id if self.student_id else self.env["dsl.student"])

        if self.report_type == "student_wise":
            if not students:
                raise UserError(_("Please select at least one student for Student Wise report."))
            fees = Fee.search(self._fee_domain(), order="due_date desc, id desc")
            collections = Collection.search(self._collection_domain(), order="collection_date desc, id desc")
        elif self.report_type == "collection_user":
            collections = Collection.search(self._collection_domain(), order="collected_by_id, collection_date desc, id desc")
            fees = collections.mapped("fee_ids") | collections.mapped("fee_id")
        else:
            fees = Fee.search(self._fee_domain(), order="sl_id, id")
            collections = Collection.search(self._collection_domain(), order="sl_id, collection_date desc, id desc")

        summary = {
            "fee_count": len(fees),
            "collection_count": len(collections),
            "total_billed": sum(fees.mapped("total_amount")),
            "total_paid": sum(fees.mapped("amount_paid")),
            "total_due": sum(fees.mapped("amount_due")),
            "total_collected": sum(collections.mapped("collection_amount")),
        }

        if self.report_type == "hall_wise":
            grouped = []
            halls = fees.mapped("sl_id") | collections.mapped("sl_id") | collections.mapped("allocation_ids.sl_id")
            for hall in halls:
                hall_fees = fees.filtered(lambda f: f.sl_id == hall)
                hall_allocations = collections.mapped("allocation_ids").filtered(lambda line: line.sl_id == hall)
                grouped.append({
                    "name": hall.display_name,
                    "fee_count": len(hall_fees),
                    "billed": sum(hall_fees.mapped("total_amount")),
                    "paid": sum(hall_fees.mapped("amount_paid")),
                    "due": sum(hall_fees.mapped("amount_due")),
                    "collected": sum(hall_allocations.mapped("amount")),
                })
        elif self.report_type == "collection_user":
            grouped = []
            users = collections.mapped("collected_by_id")
            for user in users:
                user_collections = collections.filtered(lambda c: c.collected_by_id == user)
                grouped.append({
                    "name": user.display_name,
                    "collection_count": len(user_collections),
                    "collected": sum(user_collections.mapped("collection_amount")),
                })
        else:
            grouped = []
            for student in students:
                student_fees = fees.filtered(lambda f: student.id in f.line_ids.mapped("student_id").ids)
                student_lines = student_fees.mapped("line_ids").filtered(lambda l: l.student_id == student)
                student_collections = collections.filtered(lambda c: c.student_id == student)
                billed = sum(student_lines.mapped("total_amount"))
                paid = sum(student_lines.mapped("amount_paid"))
                due = sum(student_lines.mapped("amount_due"))
                collected = sum(student_collections.mapped("collection_amount"))
                grouped.append({
                    "name": student.display_name,
                    "student_id": student.student_id_string or "-",
                    "reg_no": student.student_registration_no or "-",
                    "fee_count": len(student_fees),
                    "billed": billed,
                    "paid": paid,
                    "due": due,
                    "collected": collected,
                })

        return {
            "title": self._report_title(),
            "wizard": self,
            "summary": summary,
            "grouped": grouped,
            "fees": fees,
            "collections": collections,
        }
