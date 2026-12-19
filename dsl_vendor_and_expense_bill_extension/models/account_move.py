# -*- coding: utf-8 -*-
from odoo import models, api
from odoo.tools import html2plaintext
try:
    from num2words import num2words
except ImportError:
    num2words = None


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_payment_voucher_bill_lines(self):
        """Returns journal items of this bill for the Bill table."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.debit != 0 or l.credit != 0)
        return lines.sorted(key=lambda l: (-l.debit, l.credit, l.id))

    def _get_payment_voucher_payment_lines(self):
        """Returns journal items of all payments reconciled with this bill for the Payment table."""
        self.ensure_one()
        payable_lines = self.line_ids.filtered(
            lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable')
        )
        if not payable_lines:
            return self.env['account.move.line']

        # Get matched counterpart AMLs
        counterparts = (
            payable_lines.matched_debit_ids.debit_move_id +
            payable_lines.matched_credit_ids.credit_move_id
        ).filtered(lambda aml: aml.move_id != self)

        payment_moves = counterparts.move_id
        if not payment_moves and hasattr(self, '_get_reconciled_amls'):
            reconciled_amls = self._get_reconciled_amls()
            payment_moves = reconciled_amls.move_id.filtered(lambda m: m != self)

        if not payment_moves:
            return self.env['account.move.line']

        pay_lines = payment_moves.line_ids.filtered(lambda l: l.debit != 0 or l.credit != 0)
        return pay_lines.sorted(key=lambda l: (l.move_id.id, -l.debit, l.credit, l.id))

    def _get_line_cheque_no(self, line):
        """Returns the cheque number for a payment line."""
        self.ensure_one()
        # 1. Check if the payment move itself has a cheque field
        if getattr(line.move_id, 'cheque', False) and line.move_id.cheque:
            return line.move_id.cheque
        # 2. Check if the associated payment record has a cheque/check_number field
        payment = getattr(line.move_id, 'origin_payment_id', False) or getattr(line, 'payment_id', False)
        if payment:
            if getattr(payment, 'cheque', False) and payment.cheque:
                return payment.cheque
            if getattr(payment, 'check_number', False) and payment.check_number:
                return payment.check_number
        # 3. Check if the bill itself has a cheque field
        if getattr(self, 'cheque', False) and self.cheque:
            return self.cheque
        return ''

    @api.depends("amount_total")
    def _compute_amount_in_words(self):
        for record in self:
            if num2words:
                try:
                    amt = record.amount_total or 0.0
                    val = int(amt) if amt == int(amt) else round(amt, 2)
                    record.amount_in_words = (
                        num2words(val, lang="en_IN").replace(",", "").capitalize() + " Taka only."
                    )
                    continue
                except Exception:
                    pass
            record.amount_in_words = record.currency_id.amount_to_text(record.amount_total)

    def _get_voucher_amount_in_words(self):
        """Returns the total bill amount converted into words (in Bangladeshi/Indian Lakh-Crore Taka format)."""
        self.ensure_one()
        if num2words:
            try:
                amt = self.amount_total or 0.0
                val = int(amt) if amt == int(amt) else round(amt, 2)
                return num2words(val, lang="en_IN").replace(",", "").capitalize() + " Taka only."
            except Exception:
                pass
        if getattr(self, 'amount_in_words', False) and self.amount_in_words:
            return self.amount_in_words
        return self.currency_id.amount_to_text(self.amount_total)

    def _get_voucher_narration(self):
        """Returns narration string from ref (which is renamed to Narration) or fallback narration HTML."""
        self.ensure_one()
        if self.ref:
            return self.ref
        if self.narration:
            return html2plaintext(self.narration).strip()
        return ''

    def format_amount(self, amount):
        """Helper to format numeric amounts with thousand commas and 2 decimals."""
        if not amount:
            return "0.00"
        return f"{amount:,.2f}"
