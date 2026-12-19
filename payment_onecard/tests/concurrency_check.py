"""Run via Odoo shell ONLY against a disposable *_test database; uses mocked HTTP."""
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from psycopg2.errors import SerializationFailure, DeadlockDetected
from odoo import api, SUPERUSER_ID
from odoo.exceptions import ValidationError


def run(registry):
    assert registry.db_name.endswith('_test'), 'Disposable test database required'
    prefix = 'ONECARD-RACE-' + uuid.uuid4().hex
    with registry.cursor() as cr:
        e = api.Environment(cr, SUPERUSER_ID, {})
        provider = e.ref('payment_onecard.payment_provider_onecard').copy({
            'name': prefix, 'state': 'test', 'is_published': False,
            'onecard_domain_url': 'http://localhost:18069',
            'onecard_pay_url': 'https://gateway.example/pay',
            'onecard_validation_url': 'https://gateway.example/validate',
            'onecard_validation_token': 'MOCK-ONLY',
        })
        e.ref('payment_onecard.connector_onecard_payment').active = True
        currency = e.company.currency_id
        currency_name = currency.name
        txs = [e['payment.transaction'].create({
            'provider_id': provider.id,
            'payment_method_id': e.ref('payment_onecard.payment_method_onecard').id,
            'reference': prefix + '-' + str(i), 'amount': 100, 'currency_id': currency.id,
            'partner_id': e.user.partner_id.id, 'operation': 'online_redirect',
        }).id for i in range(3)]
        cr.commit()

    def response(url, data, **kwargs):
        ref = data['reff_id']
        gateway_id = prefix + ('-DUPLICATE' if ref.endswith('-0') else '-REUSED')
        result = Mock(status_code=200)
        result.json.return_value = {'data': {'reff_id': ref, 'tran_id': gateway_id,
                                  'amount': '100', 'currency_code': currency_name, 'status': 'VALID'}}
        return result

    def race(ids):
        barrier = threading.Barrier(2)
        def worker(txid):
            barrier.wait(timeout=15)
            for attempt in range(5):
                try:
                    with registry.cursor() as cr:
                        e = api.Environment(cr, SUPERUSER_ID, {})
                        e['payment.transaction'].browse(txid)._process_notification_data({})
                        cr.commit()
                    return 'accepted'
                except (SerializationFailure, DeadlockDetected):
                    continue  # Equivalent retry boundary to Odoo HTTP service retries.
                except ValidationError:
                    return 'rejected'
            raise AssertionError('Transaction retry budget exhausted')
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(worker, ids))

    with patch('odoo.addons.payment_onecard.models.payment.requests.post', side_effect=response):
        duplicate = race([txs[0], txs[0]])
        assert duplicate == ['accepted', 'accepted'], duplicate
        reused = race(txs[1:])
        assert sorted(reused) == ['accepted', 'rejected'], reused
    with registry.cursor() as cr:
        e = api.Environment(cr, SUPERUSER_ID, {})
        assert e['payment.transaction'].browse(txs[0]).state == 'done'
        assert len(e['payment.transaction'].browse(txs[1:]).filtered(lambda t: t.state == 'done')) == 1
    print('CONCURRENCY VERIFIED: duplicate callbacks idempotent; reused gateway ID accepted once')


if __name__ == '__main__':
    run(env.registry)
