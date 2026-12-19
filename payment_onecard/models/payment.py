# -*- coding: utf-8 -*-

import math
import time
from urllib.parse import urlsplit

import requests
from psycopg2.errors import UniqueViolation

from werkzeug import urls

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

RETURN_URL = "/payment/onecard/return"
WEBHOOK_URL = "/payment/onecard/webhook"


class OnecardUnavailable(Exception):
    """Temporary configuration or gateway verification failure."""



class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('onecard', '1Card')],
        ondelete={'onecard': 'set default'},
    )
    onecard_domain_url = fields.Char(
        string='Domain URL',
        groups='base.group_system',
    )
    onecard_pay_url = fields.Char(
        string='Payment URL',
        groups='base.group_system',
    )
    onecard_validation_url = fields.Char(
        string='Validation URL',
        groups='base.group_system',
    )
    onecard_validation_token = fields.Char(
        string='Validation Token',
        groups='base.group_system',
    )

    @api.constrains('code', 'state', 'onecard_domain_url', 'onecard_pay_url',
                    'onecard_validation_url', 'onecard_validation_token')
    def _check_onecard_configuration(self):
        for provider in self.filtered(lambda p: p.code == 'onecard' and p.state != 'disabled'):
            provider._onecard_check_configuration()

    def _onecard_check_configuration(self):
        self.ensure_one()
        for name in ('onecard_domain_url', 'onecard_pay_url', 'onecard_validation_url'):
            value = (self[name] or '').strip()
            try:
                parsed = urlsplit(value)
            except ValueError as exc:
                raise ValidationError(_('1Card: invalid URL.')) from exc
            if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ValidationError(_('1Card: configure valid URLs without embedded credentials or query strings.'))
            local = parsed.hostname in ('localhost', '127.0.0.1', '::1')
            if parsed.scheme != 'https' and not (name == 'onecard_domain_url' and local and parsed.scheme == 'http'):
                raise ValidationError(_('1Card: gateway URLs must use HTTPS.'))
        if not (self.onecard_validation_token or '').strip():
            raise ValidationError(_('1Card: Validation Token is required.'))

    def _onecard_connector(self):
        self.ensure_one()
        connector = self.env['dsl.api.connector'].sudo().with_context(active_test=False).search(
            [('code', '=', 'onecard_payment')], limit=1)
        if not connector or not connector.active or self.state == 'disabled':
            raise OnecardUnavailable('1Card is disabled or its connector is unavailable.')
        try:
            self._onecard_check_configuration()
        except ValidationError as exc:
            raise OnecardUnavailable('1Card configuration is incomplete.') from exc
        return connector

    def _compute_feature_support_fields(self):
        super()._compute_feature_support_fields()
        self.filtered(lambda provider: provider.code == 'onecard').update({
            'support_tokenization': False,
            'support_manual_capture': False,
            'support_refund': 'none',
        })

    def _get_default_payment_method_codes(self):
        default_codes = super()._get_default_payment_method_codes()
        if self.code != 'onecard':
            return default_codes
        return ['onecard']


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    onecard_txn_type = fields.Char(string='1Card Transaction Type')
    onecard_gateway_reference = fields.Char(copy=False, readonly=True)
    _sql_constraints = [
        ('onecard_gateway_reference_unique', 'unique(onecard_gateway_reference)',
         '1Card gateway transaction has already been used.'),
    ]

    def _get_specific_rendering_values(self, processing_values):
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'onecard':
            return res

        self.ensure_one()
        try:
            self.provider_id._onecard_connector()
        except OnecardUnavailable as exc:
            raise ValidationError(str(exc)) from exc
        base_url = self.provider_id.onecard_domain_url
        return {
            'api_url': self.provider_id.onecard_pay_url,
            'reff_id': self.reference,
            'amount': self.amount,
            'currency_code': self.currency_id.name,
            'user_id': self.partner_id.id,
            'cus_address': self.partner_id.street or '',
            'cus_city': self.partner_id.city or '',
            'cus_state': self.partner_id.state_id.name or '',
            'cus_country': self.partner_id.country_id.code or '',
            'cus_email': self.partner_email or self.partner_id.email or '',
            'cus_name': self.partner_name or self.partner_id.name or '',
            'cus_phone': self.partner_phone or self.partner_id.phone or self.partner_id.mobile or '',
            'cus_postcode': self.partner_zip or self.partner_id.zip or '',
            'redirect': urls.url_join(base_url, RETURN_URL),
            'success': urls.url_join(base_url, WEBHOOK_URL),
        }

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        tx = super()._get_tx_from_notification_data(provider_code, notification_data)
        if provider_code != 'onecard' or len(tx) == 1:
            return tx

        reference = (
            notification_data.get('reff_id')
            or notification_data.get('reffId')
            or notification_data.get('reference')
        )
        if not reference:
            raise ValidationError("1Card: " + _("Received notification without reference."))

        tx = self.search([('reference', '=', reference), ('provider_code', '=', 'onecard')])
        if not tx:
            raise ValidationError("1Card: " + _("No transaction found for reference %s.", reference))
        if len(tx) > 1:
            raise ValidationError("1Card: " + _("Multiple transactions found for reference %s.", reference))
        return tx

    def _onecard_validate_remote(self):
        self.ensure_one()
        provider = self.provider_id
        connector = provider._onecard_connector()
        started = time.monotonic()
        status_code = 0
        success = False
        error = None
        try:
            response = requests.post(
                provider.onecard_validation_url,
                data={'reff_id': self.reference, 'token': provider.onecard_validation_token},
                timeout=20, allow_redirects=False,
            )
            status_code = response.status_code
            if not 200 <= status_code < 300:
                raise OnecardUnavailable('1Card validation service rejected the request.')
            payload = response.json()
            if not isinstance(payload, dict):
                raise OnecardUnavailable('1Card validation response is malformed.')
            data = payload.get('data', payload)
            if not isinstance(data, dict):
                raise OnecardUnavailable('1Card validation response is malformed.')
            self._onecard_check_response(data)
            success = True
            return data
        except (requests.RequestException, ValueError) as exc:
            error = 'Gateway verification unavailable.'
            raise OnecardUnavailable(error) from exc
        except (ValidationError, OnecardUnavailable):
            error = 'Gateway response could not be verified.'
            raise
        finally:
            connector._log_call(
                method='POST', endpoint=provider.onecard_validation_url,
                status_code=status_code, success=success,
                duration_ms=int((time.monotonic() - started) * 1000),
                request_body={'reference': self.reference},
                response_body={'verified': success}, error=error,
            )

    def _onecard_check_response(self, data):
        reference = data.get('reff_id')
        gateway_id = data.get('tran_id') or data.get('bank_trx_id') or reference
        status = str(data.get('status') or '').upper()
        if reference != self.reference or not isinstance(gateway_id, str) or not gateway_id.strip():
            raise ValidationError(_('1Card: validation reference or transaction ID is missing/mismatched.'))
        try:
            amount_str = data.get('store_amount')
            if amount_str is None or amount_str == '':
                amount_str = data.get('amount')
            if isinstance(amount_str, bool):
                raise ValueError('Invalid amount')
            amount = float(amount_str)
        except (KeyError, TypeError, ValueError):
            raise ValidationError(_('1Card: verified amount is required.'))
        if not math.isfinite(amount) or self.currency_id.compare_amounts(amount, self.amount):
            raise ValidationError(_('1Card: verified amount does not match.'))
        currency = data.get('currency_code') or data.get('value_c')
        if currency != self.currency_id.name:
            raise ValidationError(_('1Card: verified currency does not match.'))
        if status not in ('VALID', 'VALIDATED', 'PENDING', 'EXPIRED', 'CANCEL', 'CANCELED', 'CANCELLED'):
            raise ValidationError(_('1Card: unrecognized validation status; verification required.'))

    def _process_notification_data(self, notification_data):
        super()._process_notification_data(notification_data)
        if self.provider_code != 'onecard':
            return
        # Never trust callback fields: validate against the selected provider on every path.
        data = self._onecard_validate_remote()
        try:
            with self.env.cr.savepoint():
                self._onecard_apply_verified(data)
        except UniqueViolation as exc:
            if exc.diag.constraint_name != 'payment_transaction_onecard_gateway_reference_unique':
                raise
            raise ValidationError(_('1Card: gateway transaction ID is already used.')) from exc

    def _onecard_apply_verified(self, data):
        # Serialize this provider's callbacks. Odoo retries serialization failures.
        self.env.cr.execute('SELECT id FROM payment_provider WHERE id = %s FOR UPDATE',
                            [self.provider_id.id])
        self.env.cr.execute('SELECT id FROM payment_transaction WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        gateway_id = (data.get('tran_id') or data.get('bank_trx_id') or data.get('reff_id') or '').strip()
        previous_id = self.onecard_gateway_reference or self.provider_reference
        if previous_id and previous_id != gateway_id:
            raise ValidationError(_('1Card: transaction ID changed.'))
        if self.search_count([('id', '!=', self.id), ('provider_code', '=', 'onecard'), '|',
                              ('onecard_gateway_reference', '=', gateway_id), ('provider_reference', '=', gateway_id)]):
            raise ValidationError(_('1Card: gateway transaction ID is already used.'))
        if self.state in ('done', 'cancel'):
            return
        self.write({'provider_reference': gateway_id, 'onecard_gateway_reference': gateway_id,
                    'onecard_txn_type': str(data.get('card_type') or '')[:100]})
        status = str(data['status']).upper()
        if status in ('VALID', 'VALIDATED'):
            self._set_done()
        elif status in ('PENDING', 'EXPIRED'):
            self._set_pending()
        else:
            self._set_canceled()
