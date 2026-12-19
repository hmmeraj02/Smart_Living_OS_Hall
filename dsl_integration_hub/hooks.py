# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

# Every adapter module that registers itself with the Integration Hub.
# daffodil_student_accounts is deliberately excluded - it is 'installable: False',
# superseded by dsl_smart_billing, and not an Integration Hub adapter.
ADAPTER_MODULES = [
    'daffodil_edu_erp_api',
    'daffodil_student_id_edu_erp_api',
    'daffodil_hall_erp_api',
    'dsl_bank_api',
    'payment_onecard',
    'daffodil_student_portal_api',
]


def post_init_hook(env):
    """Installing dsl_integration_hub installs every registered adapter module
    with it, so the hub is a single entry point for the whole integration
    layer. This has to be a post_init_hook rather than a manifest 'depends'
    entry: each adapter's own data file creates a dsl.api.connector record at
    install time, which requires that model to already exist - so the hub
    must finish installing (and commit its own models) before any adapter
    installs. A 'depends' edge from the hub to the adapters would force the
    opposite order and also create a dependency cycle, since the adapters
    already depend on the hub."""
    modules = env['ir.module.module'].search([
        ('name', 'in', ADAPTER_MODULES),
        ('state', '=', 'uninstalled'),
    ])
    if not modules:
        return
    _logger.info(
        "dsl_integration_hub: marking %d adapter module(s) for install: %s",
        len(modules), ', '.join(modules.mapped('name')),
    )
    # button_immediate_install() cannot run mid-registry-load (this hook runs
    # while the hub's own install is still in progress). button_install() just
    # flags the modules 'to install'; Odoo's loader picks up newly-flagged
    # modules and installs them within the same load_modules() pass.
    modules.button_install()
