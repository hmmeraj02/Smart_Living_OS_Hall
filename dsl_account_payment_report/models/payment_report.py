# -*- coding: utf-8 -*-
from datetime import datetime, date
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslAccountPaymentReportWizard(models.TransientModel):
    _name = "dsl.account.payment.report.wizard"
    _description = "DSL Account Payment Report Wizard & Model"

    from_date = fields.Date(
        string="From Date",
        default=lambda self: date.today().replace(day=1),
        required=True,
    )
    to_date = fields.Date(
        string="To Date",
        default=fields.Date.context_today,
        required=True,
    )
    payment_report_type = fields.Selection(
        [
            ("customer", "Receive Amount"),
            ("supplier", "Payment Voucher"),
        ],
        string="Payment Report Type",
        default="customer",
        required=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )

    @api.model
    def get_report_data(self, from_date=None, to_date=None, payment_report_type="customer", company_id=None):
        """Fetch and compute head-wise payment statement data."""
        if not from_date:
            from_date = str(date.today().replace(day=1))
        if not to_date:
            to_date = str(date.today())

        if isinstance(from_date, (datetime, date)):
            from_date = str(from_date)
        if isinstance(to_date, (datetime, date)):
            to_date = str(to_date)

        if not company_id:
            company = self.env.company
        elif isinstance(company_id, int):
            company = self.env["res.company"].browse(company_id)
        else:
            company = company_id

        value_list = []
        grouped = {}
        move_type_field = "move_type" if "move_type" in self.env["account.move"]._fields else "type"
        target_move_type = "out_invoice" if payment_report_type == "customer" else "in_invoice"
        invoice_domain = [
            (move_type_field, "=", target_move_type),
            ("invoice_date", ">=", from_date),
            ("invoice_date", "<=", to_date),
            ("company_id", "=", company.id),
            ("state", "=", "posted"),
        ]
        invoices = self.env["account.move"].search(invoice_domain, order="invoice_date desc, id desc")
        for inv in invoices:
            cash_total, bank_total = self._get_invoice_payment_split(inv)
            product_lines = inv.invoice_line_ids.filtered(lambda l: not l.display_type or l.display_type == "product")
            base_amount = sum(abs(line.price_total) for line in product_lines) or abs(inv.amount_total) or 1.0

            for line in product_lines:
                line_amount = abs(line.price_total)
                share = line_amount / base_amount if base_amount else 0.0
                head_key, head_name, head_source = self._get_line_head(line)
                detail = {
                    "date": inv.invoice_date.strftime("%d/%m/%Y") if inv.invoice_date else "",
                    "raw_date": str(inv.invoice_date or ""),
                    "communication": inv.name or "",
                    "partner_name": inv.partner_id.name or "—",
                    "partner_id": inv.partner_id.id if inv.partner_id else False,
                    "head_key": head_key,
                    "head_name": head_name,
                    "head_source": head_source,
                    "cash": cash_total * share,
                    "bank": bank_total * share,
                    "inv_amount": line_amount,
                    "due": max(inv.amount_residual, 0.0) * share,
                    "partner_type": payment_report_type,
                }
                value_list.append(detail)

                if head_key not in grouped:
                    grouped[head_key] = {
                        "key": head_key,
                        "head_name": head_name,
                        "head_source": head_source,
                        "line_count": 0,
                        "cash": 0.0,
                        "bank": 0.0,
                        "inv_amount": 0.0,
                        "due": 0.0,
                        "details": [],
                    }
                grouped[head_key]["line_count"] += 1
                grouped[head_key]["cash"] += detail["cash"]
                grouped[head_key]["bank"] += detail["bank"]
                grouped[head_key]["inv_amount"] += detail["inv_amount"]
                grouped[head_key]["due"] += detail["due"]
                grouped[head_key]["details"].append(detail)

        orphan_payment_lines = self._get_orphan_payment_lines(from_date, to_date, payment_report_type, company)
        if orphan_payment_lines:
            grouped["unmatched_payments"] = {
                "key": "unmatched_payments",
                "head_name": _("Unmatched Payments"),
                "head_source": _("Payment journal"),
                "line_count": len(orphan_payment_lines),
                "cash": sum(r["cash"] for r in orphan_payment_lines),
                "bank": sum(r["bank"] for r in orphan_payment_lines),
                "inv_amount": 0.0,
                "due": 0.0,
                "details": orphan_payment_lines,
            }
            value_list.extend(orphan_payment_lines)

        value_list.sort(key=lambda x: x["raw_date"], reverse=True)
        grouped_lines = sorted(
            grouped.values(),
            key=lambda g: (-(g["cash"] + g["bank"]), -g["inv_amount"], g["head_name"]),
        )
        for group in grouped_lines:
            group["details"].sort(key=lambda x: x["raw_date"], reverse=True)

        total_cash = sum(r["cash"] for r in value_list)
        total_bank = sum(r["bank"] for r in value_list)
        total_inv = sum(r["inv_amount"] for r in value_list)
        total_due = sum(r["due"] for r in value_list)
        total_rec_paid = total_cash + total_bank

        # Format dates for presentation
        fmt_from = datetime.strptime(from_date, "%Y-%m-%d").strftime("%d/%m/%Y") if from_date else ""
        fmt_to = datetime.strptime(to_date, "%Y-%m-%d").strftime("%d/%m/%Y") if to_date else ""

        is_customer = payment_report_type == "customer"
        return {
            "lines": value_list,
            "grouped_lines": grouped_lines,
            "totals": {
                "cash": total_cash,
                "bank": total_bank,
                "inv_amount": total_inv,
                "due": total_due,
                "rec_amount": total_rec_paid,
            },
            "report_type": payment_report_type,
            "report_type_label": "Receive Amount" if is_customer else "Payment Voucher",
            "statement_title": "Sales Payment Statement" if is_customer else "Purchase Payment Statement",
            "inv_column_label": "INV / MR" if is_customer else "BILL",
            "inv_amount_label": "INV. AMOUNT" if is_customer else "BILL AMOUNT",
            "summary_inv_label": "Total Inv. Amount" if is_customer else "Total Bill Amount",
            "summary_rec_label": "Total Rec. Amount" if is_customer else "Total Paid Amount",
            "from_date": fmt_from,
            "to_date": fmt_to,
            "raw_from_date": from_date,
            "raw_to_date": to_date,
            "company_name": company.name,
            "currency_symbol": company.currency_id.symbol or "",
        }

    def _get_line_head(self, line):
        product = line.product_id
        if product:
            return f"product:{product.id}", product.display_name or line.name or _("Product"), _("Product head")

        account = line.account_id
        if account:
            code = account.code_store or ""
            if isinstance(code, dict):
                code = code.get(self.env.lang) or code.get("en_US") or ""
            label = f"{code or ''} {account.display_name or line.name or _('Account')}".strip()
            return f"account:{account.id}", label, _("Account head")

        label = line.name or _("Unassigned Head")
        return f"line:{label}", label, _("Invoice line")

    def _get_invoice_payment_split(self, invoice):
        cash_amount = 0.0
        bank_amount = 0.0
        receivable_types = ("asset_receivable", "liability_payable")
        receivable_lines = invoice.line_ids.filtered(lambda l: l.account_id.account_type in receivable_types)
        for line in receivable_lines:
            for partial in line.matched_credit_ids:
                payment_line = partial.credit_move_id
                if payment_line and payment_line.journal_id:
                    if payment_line.journal_id.type == "bank":
                        bank_amount += partial.amount
                    else:
                        cash_amount += partial.amount
            for partial in line.matched_debit_ids:
                payment_line = partial.debit_move_id
                if payment_line and payment_line.journal_id:
                    if payment_line.journal_id.type == "bank":
                        bank_amount -= partial.amount
                    else:
                        cash_amount -= partial.amount
        return cash_amount, bank_amount

    def _get_orphan_payment_lines(self, from_date, to_date, payment_report_type, company):
        date_field = "date" if "date" in self.env["account.payment"]._fields else "payment_date"
        payment_domain = [
            ("partner_type", "=", payment_report_type),
            (date_field, ">=", from_date),
            (date_field, "<=", to_date),
            ("company_id", "=", company.id),
            ("state", "!=", "cancel"),
        ]
        payments = self.env["account.payment"].search(payment_domain, order=f"{date_field} desc, id desc")
        orphan_lines = []
        for payment in payments:
            if getattr(payment, "reconciled_invoice_ids", False):
                continue
            comm = payment.memo or payment.ref or payment.name or ""
            if comm and self.env["account.move"].search_count([("name", "=", comm), ("company_id", "=", company.id)]):
                continue
            pay_date = getattr(payment, date_field)
            journal_type = payment.journal_id.type if payment.journal_id else "cash"
            orphan_lines.append({
                "date": pay_date.strftime("%d/%m/%Y") if pay_date else "",
                "raw_date": str(pay_date or ""),
                "communication": payment.name or comm or _("Payment"),
                "partner_name": payment.partner_id.name or "—",
                "partner_id": payment.partner_id.id if payment.partner_id else False,
                "head_key": "unmatched_payments",
                "head_name": _("Unmatched Payments"),
                "head_source": payment.journal_id.display_name or _("Payment journal"),
                "cash": 0.0 if journal_type == "bank" else payment.amount,
                "bank": payment.amount if journal_type == "bank" else 0.0,
                "inv_amount": 0.0,
                "due": 0.0,
                "partner_type": payment_report_type,
            })
        return orphan_lines

    def action_open_interactive_report(self):
        """Opens the full interactive OWL report view (matching Image 3)."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "dsl_account_payment_report.payment_report",
            "name": _("Payment Report"),
            "context": {
                "default_from_date": str(self.from_date),
                "default_to_date": str(self.to_date),
                "default_payment_report_type": self.payment_report_type,
            },
        }

    def action_print_pdf(self):
        """Generates and downloads the PDF report directly."""
        self.ensure_one()
        report_data = self.get_report_data(
            from_date=self.from_date,
            to_date=self.to_date,
            payment_report_type=self.payment_report_type,
            company_id=self.company_id.id,
        )
        return self.env.ref("dsl_account_payment_report.action_report_payment_statement").report_action(
            self,
            data={"report_data": report_data},
        )
