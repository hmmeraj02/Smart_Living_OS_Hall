from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PaymentReportWizard(models.Model):
    _name = 'payment.report.wizard.meta'

    from_date = fields.Date(
        'From Date',
        default=lambda self: fields.Date.today()
    )

    to_date = fields.Date(
        'To Date',
        default=lambda self: fields.Date.today()
    )

    payment_report_type = fields.Selection([
        ('combined', 'Receive & Payment Report'),
        ('inbound', 'Receive Amount'),
        ('outbound', 'Payment Voucher'),
    ], 'Payment Report Type')


    # =========================================================
    # GROUP JOURNAL WISE
    # =========================================================

    def _prepare_grouped_journal_data(self, value_list):

        grouped_data = {}

        for vals in value_list:

            key = (
                vals.get('partner_type'),
                vals.get('journal_id')
            )

            if key not in grouped_data:

                grouped_data[key] = {
                    'communication': '',
                    'date': vals.get('date'),
                    'customer_id': False,
                    'journal_id': vals.get('journal_id'),
                    'cash': vals.get('cash', 0.0),
                    'bank': vals.get('bank', 0.0),
                    'inv_amount': vals.get('inv_amount', 0.0),
                    'due': vals.get('due', 0.0),
                    'partner_type': vals.get('partner_type'),
                    'start_date': vals.get('start_date'),
                    'end_date': vals.get('end_date'),
                }

            else:

                grouped_data[key]['inv_amount'] += vals.get('inv_amount', 0.0)
                grouped_data[key]['due'] += vals.get('due', 0.0)
                grouped_data[key]['cash'] += vals.get('cash', 0.0)
                grouped_data[key]['bank'] += vals.get('bank', 0.0)

        return list(grouped_data.values())

    # =========================================================
    # PREPARE VALUES FROM INVOICE
    # =========================================================

    def _prepare_invoice_values(self, invoice, partner_type):
        cash_amount = 0.0
        bank_amount = 0.0

        for line in invoice.line_ids:
            if line.account_id.account_type in ('asset_receivable', 'liability_payable'):
                for partial in line.matched_credit_ids:
                    payment_line = partial.credit_move_id
                    if payment_line and payment_line.journal_id:
                        amount = partial.amount
                        if payment_line.journal_id.type == 'bank':
                            bank_amount += amount
                        else:
                            cash_amount += amount

                for partial in line.matched_debit_ids:
                    payment_line = partial.debit_move_id
                    if payment_line and payment_line.journal_id:
                        amount = partial.amount
                        if payment_line.journal_id.type == 'bank':
                            bank_amount -= amount
                        else:
                            cash_amount -= amount

        values = {
            'communication': invoice.name,
            'date': invoice.invoice_date,
            'customer_id': invoice.partner_id.id,
            'journal_id': invoice.journal_id.id,
            'cash': cash_amount,
            'bank': bank_amount,
            'inv_amount': invoice.amount_total,
            'due': invoice.amount_residual,
            'partner_type': partner_type,
            'start_date': self.from_date,
            'end_date': self.to_date,
        }

        return values

    # =========================================================
    # MAIN METHOD
    # =========================================================

    def done(self):

        if self.payment_report_type == 'combined':
            return self.combine_payment_report()

        company_id = self.env.user.company_id

        value_list = []

        # =====================================================
        # RECEIVE REPORT
        # =====================================================

        if self.payment_report_type == 'inbound':

            domain = [
                ('move_type', '=', 'out_invoice'),
                ('invoice_date', '>=', self.from_date),
                ('invoice_date', '<=', self.to_date),
                ('company_id', '=', company_id.id),
                ('state', '=', 'posted')
            ]

            invoices = self.env['account.move'].search(domain)

            for invoice in invoices:

                values = self._prepare_invoice_values(
                    invoice,
                    'inbound'
                )

                value_list.append(values)

        # =====================================================
        # PAYMENT REPORT
        # =====================================================

        if self.payment_report_type == 'outbound':

            domain = [
                ('move_type', '=', 'in_invoice'),
                ('invoice_date', '>=', self.from_date),
                ('invoice_date', '<=', self.to_date),
                ('company_id', '=', company_id.id),
                ('state', '=', 'posted')
            ]

            bills = self.env['account.move'].search(domain)

            for bill in bills:

                values = self._prepare_invoice_values(
                    bill,
                    'outbound'
                )

                value_list.append(values)

        created_records = self.env['payment.report.data.meta']
        for values in value_list:
            created_records |= self.env['payment.report.data.meta'].create(values)

        if created_records:
            return self.env.ref(
                'dsl_payment_report_newtec.report_customer_vendor_payment_report'
            ).report_action(created_records.ids)

        raise UserError("No Record Found")

    # =========================================================
    # COMBINED REPORT
    # =========================================================

    def combine_payment_report(self):

        company_id = self.env.user.company_id

        value_list = []

        # =====================================================
        # RECEIVE INVOICES
        # =====================================================

        domain = [
            ('move_type', '=', 'out_invoice'),
            ('invoice_date', '>=', self.from_date),
            ('invoice_date', '<=', self.to_date),
            ('company_id', '=', company_id.id),
            ('state', '=', 'posted')
        ]

        inbound_invoices = self.env['account.move'].search(domain)

        for invoice in inbound_invoices:

            values = self._prepare_invoice_values(
                invoice,
                'inbound'
            )

            value_list.append(values)

        # =====================================================
        # PAYMENT BILLS
        # =====================================================

        domain = [
            ('move_type', '=', 'in_invoice'),
            ('invoice_date', '>=', self.from_date),
            ('invoice_date', '<=', self.to_date),
            ('company_id', '=', company_id.id),
            ('state', '=', 'posted')
        ]

        outbound_bills = self.env['account.move'].search(domain)

        for bill in outbound_bills:

            values = self._prepare_invoice_values(
                bill,
                'outbound'
            )

            value_list.append(values)

        # =====================================================
        # GROUP JOURNAL WISE
        # =====================================================

        grouped_values = self._prepare_grouped_journal_data(value_list)

        created_records = self.env['payment.report.data.meta']
        for values in grouped_values:
            created_records |= self.env['payment.report.data.meta'].create(values)

        if created_records:
            return self.env.ref(
                'dsl_payment_report_newtec.report_combined_receive_payment_report'
            ).report_action(created_records.ids)

        raise UserError("No Record Found")

    def close(self):
        return {'type': 'ir.actions.act_window_close'}