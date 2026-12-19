# -*- coding: utf-8 -*-

import logging
from num2words import num2words
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AccountAmount(models.Model):
    _inherit = "account.move"

    cost_advance_id = fields.Many2one(
        'cost.advance',
        string='Advance Request',
        copy=False,
    )
    type_id = fields.Many2one(
        string="Bill / Adjustment",
        comodel_name="bill.adjustment",
    )
    advance_id = fields.Many2one(
        string="Advance Id",
        comodel_name="approve.advance.summary",
    )
    approve_amount = fields.Float(string="Approved Budget Amount")
    total_advance_approve = fields.Float(string="Advance Approve")
    total_advance_taken = fields.Float(string="Total Advance Paid")
    account_select = fields.Many2one("account.account", string="Account")
    receive_amount = fields.Float(
        string="Payable Amount",
        compute="_compute_receive",
        store=True,
    )
    cheque = fields.Char(string="Cheque Number")
    bank = fields.Char(string="Bank")
    amount_in_words = fields.Char(
        string="Amount in Words",
        compute="_compute_amount_in_words",
        readonly=True,
    )

    @api.depends("amount_total")
    def _compute_amount_in_words(self):
        for record in self:
            try:
                record.amount_in_words = (
                    num2words(record.amount_total, lang="en").capitalize() + " Taka only."
                )
            except Exception:
                record.amount_in_words = "Error converting amount to words"

    @api.depends("type_id", "type_id.approved_amount", "type_id.payable_amount")
    def _compute_receive(self):
        for record in self:
            if record.type_id and record.type_id.exists():
                record.receive_amount = record.type_id.approved_amount or record.type_id.payable_amount
            else:
                record.receive_amount = 0.0

    @api.onchange("advance_id")
    def onchange_advance_id(self):
        if self.advance_id:
            self.total_advance_approve = self.advance_id.total_advance_approve or 0.0
            self.total_advance_taken = self.advance_id.advance_amount or 0.0

    @api.onchange("type_id")
    def onchange_type_id(self):
        if self.type_id:
            self.approve_amount = self.type_id.app_amount or 0.0
            self.receive_amount = self.type_id.approved_amount or self.type_id.payable_amount or 0.0
            self.partner_id = self.type_id.vendor_name or False

    def create_move_lines(self):
        for record in self:
            if record.type_id:
                bill_adjustment = record.type_id
                record.approve_amount = bill_adjustment.app_amount or 0.0

                new_lines = []
                for item in bill_adjustment.products:
                    new_lines.append((0, 0, {
                        "name": item.item_name or "/",
                        "quantity": item.quantity,
                        "price_unit": item.unit_price,
                        "account_id": record.account_select.id,
                    }))

                record.invoice_line_ids = [(5, 0, 0)] + new_lines

    def create_advance_lines(self):
        for record in self:
            if record.advance_id:
                advance_summary = record.advance_id
                items = getattr(advance_summary, "products", [])
                new_lines = []
                for item in items:
                    new_lines.append((0, 0, {
                        "account_id": record.account_select.id,
                    }))
                if new_lines:
                    record.invoice_line_ids = [(5, 0, 0)] + new_lines

    @api.constrains("amount_total", "receive_amount", "type_id")
    def _check_receive_amount(self):
        for record in self:
            if record.type_id and record.receive_amount and record.receive_amount > 0 and record.amount_total > 0:
                if (record.amount_total - record.receive_amount) > 0.01:
                    raise ValidationError(_("Total amount cannot be greater than the payable amount."))

    @api.model
    def amount_to_text(self, amount):
        return num2words(amount, lang="en").capitalize() + " Taka only"

    def _get_total_debit_amount_words(self):
        self.ensure_one()
        total_debit = sum(self.invoice_line_ids.mapped("price_subtotal"))
        return self.amount_to_text(total_debit)

    @api.model
    def _bb_tag_hall(self, invoice, job_center):
        """Carry the cost center's hall to the bill so hall-wise statements pick it up."""
        if job_center and job_center.hall_id and 'dsl_hall_id' in invoice._fields:
            invoice.dsl_hall_id = job_center.hall_id


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"


class ResCompany(models.Model):
    _inherit = "res.company"

    concern_type = fields.Selection([
        ("specific_concern_1", "Bill And Budget"),
        ("specific_concern_2", "Amar Security"),
        ("specific_concern_3", "BVCL"),
        ("specific_concern_4", "DCL"),
        ("specific_concern_5", "DIC"),
        ("specific_concern_6", "DJIT"),
        ("specific_concern_7", "DNC"),
        ("specific_concern_8", "KNOWLEDGE"),
        ("specific_concern_9", "Eminence"),
        ("specific_concern_10", "DIPTI"),
    ], string="Concern Type")
