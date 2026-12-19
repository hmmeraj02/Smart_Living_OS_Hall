# -*- coding: utf-8 -*-

import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "eduerp_payment_sync"


class AccountPayment(models.Model):
    _inherit = "account.payment"

    is_sync_eduerp = fields.Boolean(string="Sync EduERP", default=False, copy=False)
    is_sync_eduerp_note = fields.Char(string="Sync EduERP Note", copy=False)
    is_hall_payment = fields.Boolean(string="Is Hall Payment", default=False, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        hall_payments = payments.filtered(lambda payment: payment._get_hall_invoices())
        if hall_payments:
            hall_payments.write({'is_hall_payment': True})
        return payments

    def action_post(self):
        res = super().action_post()
        for payment in self:
            invoices = payment._get_hall_invoices()
            if invoices:
                payment.is_hall_payment = True
                payment.sync_hall_payment_to_eduerp()
        return res

    def sync_pending_payment(self, limit=50):
        payments = self.search(
            [('is_hall_payment', '=', True), ('is_sync_eduerp', '=', False), ('state', '=', 'posted')],
            limit=limit,
            order='write_date asc, id asc',
        )
        payments.sync_hall_payment_to_eduerp()

    def _get_hall_invoices(self):
        self.ensure_one()
        invoices = self.reconciled_invoice_ids | self.invoice_ids
        return invoices.filtered(
            lambda move: move.move_type == 'out_invoice'
            and (move.sl_allocation_id or move.sl_allocation_renew_id or move.sl_transfer_id)
        )

    def sync_hall_payment_to_eduerp(self):
        for payment in self:
            if payment.is_sync_eduerp:
                continue
            invoice = payment._get_hall_invoices()[:1]
            if not invoice:
                continue
            payment.action_sync_hall_payment_to_eduerp(invoice)

    def action_sync_hall_payment_to_eduerp(self, invoice):
        self.ensure_one()
        connector = self.env['dsl.api.connector'].sudo().get_connector(CONNECTOR_CODE)
        if not connector.active:
            self.is_sync_eduerp_note = f"Integration '{connector.name}' is disabled."
            return False

        allocation = invoice.sl_allocation_id or invoice.sl_allocation_renew_id
        student = allocation.student_id if allocation else False
        if not student:
            self.is_sync_eduerp_note = 'No Hall student found for linked invoice.'
            return False

        config = connector.get_config()
        semester = allocation.semester_id if allocation else False
        payload = {
            "tracerId": str(self.id),
            "semesterName": str(semester.name).capitalize() if semester else "",
            "semesterYear": str(allocation.semester_year or "") if allocation else "",
            "studentId": student.student_registration_no or student.student_id_string,
            "paymentMode": self.journal_id.name if self.journal_id else None,
            "paymentAmount": str(int(round(self.amount))),
            "paymentDate": f"{self.date:%Y-%m-%d}T00:00:00.000" if self.date else None,
            "createdTime": f"{self.create_date:%Y-%m-%d}T00:00:00.000" if self.create_date else None,
            "createdBy": config.get('created_by', '710002592'),
        }
        try:
            response = connector.request('POST', '/hall/v1/payment-collection', json_body=payload)
            response.raise_for_status()
            response_payload = response.json()
        except Exception as exc:
            _logger.exception("EduERP payment sync failed for payment %s", self.id)
            self.is_sync_eduerp_note = str(exc)[:255]
            return False

        if response_payload.get('status'):
            self.write({
                'is_sync_eduerp': True,
                'is_sync_eduerp_note': str(response_payload)[:255],
            })
            return True

        self.is_sync_eduerp_note = str(response_payload)[:255]
        return False
