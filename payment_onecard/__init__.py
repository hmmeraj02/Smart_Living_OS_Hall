from . import controllers
from . import models

def post_init_hook(env):
    from odoo.addons.payment import setup_provider
    setup_provider(env, 'onecard')

def uninstall_hook(env):
    from odoo.addons.payment import reset_payment_provider
    reset_payment_provider(env, 'onecard')
