from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request


class OnecardController(http.Controller):
    @http.route(['/payment/onecard/return', '/payment/onecard/dpn', '/payment/onecard/dpn/'],
                type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def onecard_return(self, **data):
        return request.redirect('/payment/status')

    @http.route(['/payment/onecard/webhook', '/payment/onecard/ipn', '/payment/onecard/ipn/'],
                type='http', auth='public', methods=['POST'], csrf=False)
    def onecard_webhook(self, **data):
        from ..models.payment import OnecardUnavailable
        try:
            tx = request.env['payment.transaction'].sudo()._get_tx_from_notification_data('onecard', data)
            tx._handle_notification_data('onecard', data)
        except ValidationError:
            return request.make_response('Invalid payment notification; verification required.', status=400)
        except OnecardUnavailable:
            return request.make_response('Payment verification unavailable; retry later.', status=503)
        return request.make_response('OK', status=200)
