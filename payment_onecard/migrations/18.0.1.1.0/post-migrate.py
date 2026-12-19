import base64
from odoo import api, SUPERUSER_ID
from odoo.tools import file_open


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    provider = env.ref('payment_onecard.payment_provider_onecard', raise_if_not_found=False)
    if provider:
        with file_open('payment_onecard/static/src/img/icon.png', 'rb') as icon:
            provider.write({'name': '1Card', 'image_128': base64.b64encode(icon.read())})
