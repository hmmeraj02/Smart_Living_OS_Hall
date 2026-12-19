import json
from unittest.mock import Mock, patch

import requests
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from ..models.payment import OnecardUnavailable


@tagged('post_install', '-at_install')
class TestOnecard(TransactionCase):
    def setUp(self):
        super().setUp()
        self.provider = self.env.ref('payment_onecard.payment_provider_onecard')
        self.provider.write({
            'onecard_domain_url': 'http://localhost:18069',
            'onecard_pay_url': 'https://gateway.example/pay',
            'onecard_validation_url': 'https://gateway.example/validate',
            'onecard_validation_token': 'SECRET-TEST-TOKEN', 'state': 'test',
        })
        self.connector = self.env.ref('payment_onecard.connector_onecard_payment')
        self.connector.active = True
        self.tx = self.make_tx('ONECARD-TEST')

    def make_tx(self, reference):
        return self.env['payment.transaction'].create({
            'provider_id': self.provider.id,
            'payment_method_id': self.env.ref('payment_onecard.payment_method_onecard').id,
            'reference': reference, 'amount': 100,
            'currency_id': self.env.company.currency_id.id,
            'partner_id': self.env.user.partner_id.id, 'operation': 'online_redirect',
        })

    def payload(self, **changes):
        data = {'reff_id': self.tx.reference, 'tran_id': 'GATEWAY-TEST-1',
                'amount': '100.00', 'currency_code': self.tx.currency_id.name, 'status': 'VALID'}
        data.update(changes)
        return data

    def process(self, data, callback=None):
        response = Mock(status_code=200)
        response.json.return_value = {'data': data}
        with patch('odoo.addons.payment_onecard.models.payment.requests.post', return_value=response) as post:
            self.tx._process_notification_data(callback or {'reffId': self.tx.reference, 'status': 'SUCCESS'})
            self.assertEqual(post.call_args.kwargs['data'], {
                'reff_id': self.tx.reference, 'token': 'SECRET-TEST-TOKEN'})
            self.assertFalse(post.call_args.kwargs['allow_redirects'])
        return post

    def test_success_and_duplicate(self):
        self.process(self.payload())
        self.assertEqual(self.tx.state, 'done')
        with patch.object(type(self.tx), '_set_done') as done:
            self.process(self.payload())
            done.assert_not_called()
        self.process(self.payload(status='PENDING'))
        self.assertEqual(self.tx.state, 'done')

    def test_pending_and_cancel(self):
        self.process(self.payload(status='EXPIRED'))
        self.assertEqual(self.tx.state, 'pending')
        self.process(self.payload(status='CANCELLED'))
        self.assertEqual(self.tx.state, 'cancel')

    def test_invalid_validation(self):
        for change in ({'amount': None}, {'amount': 'NaN'}, {'amount': 99},
                       {'currency_code': 'WRONG'}, {'currency_code': None},
                       {'reff_id': None}, {'reff_id': 'OTHER'}, {'tran_id': ''},
                       {'status': 'SUCCESS'}, {'status': 'DONE'}, {'status': 'APPROVED'}):
            with self.subTest(change=change):
                with self.assertRaises(ValidationError):
                    self.process(self.payload(**change))
                self.assertEqual(self.tx.state, 'draft')

    def test_forged_callback_cannot_override_gateway(self):
        self.process(self.payload(status='PENDING'), {'status': 'VALID', 'amount': 100})
        self.assertEqual(self.tx.state, 'pending')

    def test_reference_lookup(self):
        model = self.env['payment.transaction']
        self.assertEqual(model._get_tx_from_notification_data('onecard', {'reffId': self.tx.reference}), self.tx)
        for data in ({}, {'reffId': 'DOES-NOT-EXIST'}):
            with self.assertRaises(ValidationError):
                model._get_tx_from_notification_data('onecard', data)

    def test_hub_off_and_missing(self):
        self.connector.active = False
        with patch('odoo.addons.payment_onecard.models.payment.requests.post') as post:
            with self.assertRaises(OnecardUnavailable):
                self.tx._process_notification_data({'status': 'VALID'})
            with self.assertRaises(ValidationError):
                self.tx._get_specific_rendering_values({})
            post.assert_not_called()
        self.connector.unlink()
        with self.assertRaises(OnecardUnavailable):
            self.tx._process_notification_data({})

    def test_configuration_constraints_and_disabled_provider(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.provider.onecard_validation_token = False
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.provider.onecard_validation_url = 'http://gateway.example/validate'
        self.provider.state = 'disabled'
        with self.assertRaises(ValidationError):
            self.tx._get_specific_rendering_values({})

    def test_rendering_contract(self):
        values = self.tx._get_specific_rendering_values({})
        for key in ('reff_id', 'user_id', 'amount', 'currency_code', 'cus_address',
                    'cus_city', 'cus_state', 'cus_country', 'cus_email', 'cus_name',
                    'cus_phone', 'cus_postcode', 'redirect', 'success'):
            self.assertIn(key, values)
        self.assertTrue(values['success'].endswith('/payment/onecard/webhook'))
        self.assertTrue(values['redirect'].endswith('/payment/onecard/return'))
        self.assertNotIn('SECRET-TEST-TOKEN', json.dumps(values))

    def test_timeout_and_bad_json(self):
        with patch('odoo.addons.payment_onecard.models.payment.requests.post', side_effect=requests.Timeout('SECRET-TEST-TOKEN')):
            with self.assertRaises(OnecardUnavailable):
                self.tx._process_notification_data({})
        response = Mock(status_code=200)
        response.json.side_effect = ValueError('SECRET-TEST-TOKEN')
        with patch('odoo.addons.payment_onecard.models.payment.requests.post', return_value=response):
            with self.assertRaises(OnecardUnavailable):
                self.tx._process_notification_data({})
        self.assertEqual(self.tx.state, 'draft')
        logs = self.connector.log_ids
        self.assertNotIn('SECRET-TEST-TOKEN', str(logs.read(['request_body', 'response_body', 'error'])))

    def test_reused_gateway_id(self):
        self.process(self.payload())
        other = self.make_tx('ONECARD-OTHER')
        self.tx = other
        with self.assertRaises(ValidationError):
            self.process(self.payload())
        self.assertEqual(other.state, 'draft')

    def test_no_network_self_test(self):
        with patch('odoo.addons.payment_onecard.models.payment.requests.post') as post:
            with self.assertRaisesRegex(UserError, 'NOT verified'):
                self.connector._run_self_test()
            post.assert_not_called()

    def test_token_access(self):
        user = self.env['res.users'].create({'name': '1Card ordinary user', 'login': 'onecard-test-user',
                                           'groups_id': [Command.set([self.env.ref('base.group_user').id])]})
        with self.assertRaises(AccessError):
            self.provider.with_user(user).read(['onecard_validation_token'])

    def test_webhook_http_results_and_legacy_routes(self):
        from werkzeug.wrappers import Response
        from ..controllers.main import OnecardController
        controller = OnecardController()
        fake_request = Mock(env=self.env)
        fake_request.make_response.side_effect = lambda body, status=200: Response(body, status=status)
        with patch('odoo.addons.payment_onecard.controllers.main.request', fake_request):
            self.assertEqual(controller.onecard_webhook(reffId='MISSING').status_code, 400)
            self.connector.active = False
            self.assertEqual(controller.onecard_webhook(reffId=self.tx.reference).status_code, 503)
            self.connector.active = True
            response = Mock(status_code=200)
            response.json.return_value = {'data': self.payload()}
            with patch('odoo.addons.payment_onecard.models.payment.requests.post', return_value=response):
                self.assertEqual(controller.onecard_webhook(reffId=self.tx.reference).status_code, 200)
                self.assertEqual(controller.onecard_webhook(reffId=self.tx.reference).status_code, 200)
        self.assertIn('/payment/onecard/ipn/', controller.onecard_webhook.original_routing['routes'])
        self.assertIn('/payment/onecard/dpn/', controller.onecard_return.original_routing['routes'])

    def test_missing_payload_fields_and_malformed_envelope(self):
        for field in ('reff_id', 'tran_id', 'amount', 'currency_code', 'status'):
            data = self.payload()
            del data[field]
            with self.assertRaises(ValidationError):
                self.process(data)
        for body in ([], None, {'data': []}, {'data': None}):
            response = Mock(status_code=200)
            response.json.return_value = body
            with patch('odoo.addons.payment_onecard.models.payment.requests.post', return_value=response):
                with self.assertRaises(OnecardUnavailable):
                    self.tx._process_notification_data({})
        self.assertEqual(self.tx.state, 'draft')

    def test_failure_logs_survive_handled_http_error(self):
        from werkzeug.wrappers import Response
        from ..controllers.main import OnecardController
        fake_request = Mock(env=self.env)
        fake_request.make_response.side_effect = lambda body, status=200: Response(body, status=status)
        before = len(self.connector.log_ids)
        with patch('odoo.addons.payment_onecard.controllers.main.request', fake_request), patch(
                'odoo.addons.payment_onecard.models.payment.requests.post', side_effect=requests.Timeout('SECRET-TEST-TOKEN')):
            result = OnecardController().onecard_webhook(reffId=self.tx.reference)
        self.assertEqual(result.status_code, 503)
        self.assertEqual(len(self.connector.log_ids), before + 1)
        self.assertEqual(self.tx.state, 'draft')
