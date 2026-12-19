# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DslHallFeeStructure(models.Model):
    _name = "dsl.hall.fee.structure"
    _description = "Hall Fee Structure"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name"

    name = fields.Char(string="Title", required=True, tracking=True)
    sl_id = fields.Many2one(
        "dsl.sl",
        string="Hall",
        required=True,
        tracking=True,
        domain="[('sl_type_id.search_code', '=', 'SH')]",
    )
    semester_type_id = fields.Many2one(
        "dsl.semester.type",
        string="Semester Type",
        tracking=True,
    )
    semester_id = fields.Many2one(
        "dsl.semester",
        string="Semester",
        tracking=True,
        domain="[('semester_type_id', '=', semester_type_id)]",
    )
    semester_year = fields.Char(string="Semester Year", tracking=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    late_fee_enable = fields.Boolean(string="Enable Late Fee", tracking=True)
    late_fee_amount = fields.Float(string="Late Fee Amount", tracking=True)
    late_fee_mode = fields.Selection(
        [("fixed", "Fixed"), ("per_day", "Per Day")],
        string="Late Fee Mode",
        default="fixed",
        required=True,
    )
    invoice_date = fields.Date(
        string="Invoice Date",
        tracking=True,
        help="Invoice date applied to rent invoices generated using this fee structure. Defaults to generation date if left blank.",
    )
    due_date = fields.Date(string="Payment Deadline", required=True, tracking=True)
    batch_size = fields.Integer(
        string="Batch Size",
        default=50,
        required=True,
        tracking=True,
        help="Number of student invoices/renewals to generate in first batch and subsequent cron batches.",
    )
    cron_interval_hours = fields.Integer(
        string="Cron Interval (Hours)",
        default=1,
        required=True,
        tracking=True,
        help="Interval in hours for the cron job to process pending fee records.",
    )
    description = fields.Html(string="Terms and Conditions")
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            "unique_hall_semester_year_name",
            "unique(sl_id, semester_id, semester_year, name)",
            "A fee structure with this title already exists for this hall and semester.",
        )
    ]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.cron_interval_hours > 0:
                rec._sync_cron_interval()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "cron_interval_hours" in vals:
            for rec in self:
                if rec.cron_interval_hours > 0:
                    rec._sync_cron_interval()
        return res

    def _sync_cron_interval(self):
        self.ensure_one()
        cron = self.env.ref("dsl_smart_billing.ir_cron_smart_billing_process_pending_fees", raise_if_not_found=False)
        if cron and self.cron_interval_hours > 0:
            cron.sudo().write({
                "interval_number": self.cron_interval_hours,
                "interval_type": "hours",
            })

    @api.onchange("semester_type_id")
    def _onchange_semester_type_id(self):
        if self.semester_id and self.semester_type_id and self.semester_id.semester_type_id != self.semester_type_id:
            self.semester_id = False

    @api.constrains("invoice_date", "due_date")
    def _check_due_date(self):
        for rec in self:
            if rec.due_date and rec.due_date < fields.Date.context_today(self):
                raise ValidationError(_("Payment Deadline cannot be set to a past date."))
            if rec.invoice_date and rec.due_date and rec.due_date < rec.invoice_date:
                raise ValidationError(_("Payment Deadline cannot be earlier than Invoice Date."))

    @api.constrains("late_fee_amount")
    def _check_late_fee_amount(self):
        for rec in self:
            if rec.late_fee_enable and rec.late_fee_amount < 0:
                raise ValidationError(_("Late fee amount cannot be negative."))

    @api.constrains("batch_size")
    def _check_batch_size(self):
        for rec in self:
            if rec.batch_size <= 0:
                raise ValidationError(_("Batch size must be greater than zero."))

    @api.constrains("cron_interval_hours")
    def _check_cron_interval_hours(self):
        for rec in self:
            if rec.cron_interval_hours <= 0:
                raise ValidationError(_("Cron interval must be greater than zero."))
