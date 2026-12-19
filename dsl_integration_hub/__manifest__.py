# -*- coding: utf-8 -*-
{
    'name': 'Integration Hub',
    'summary': """Central registry, on/off switch and call log for all external API integrations.""",
    'description': """
Integration Hub
================
Central place to register, configure, enable/disable and monitor every
outbound/inbound API integration (EduERP, Hall ERP, Bank API, Student
Portal, payment gateways, etc.).

Adapter modules self-register a connector record (code, base URL, auth,
timeout) and call the shared client, which centralizes retries, timeouts
and request/response logging. Toggling a connector off in Settings stops
its syncs without uninstalling anything.
    """,
    'version': '18.0.1.0.0',
    'author': 'Daffodil Software Limited',
    'company': 'Daffodil Software Limited',
    'category': 'Tools',
    'sequence': 1,
    'depends': [
        'base',
        'web',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dsl_api_connector_views.xml',
        'views/dsl_api_log_views.xml',
        'views/menus.xml',
    ],
    'demo': [],
    'assets': {
        'web.assets_backend': [
            'dsl_integration_hub/static/src/components/dashboard/dashboard.scss',
            'dsl_integration_hub/static/src/components/dashboard/dashboard.js',
            'dsl_integration_hub/static/src/components/dashboard/dashboard.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'application': True,
    'post_init_hook': 'post_init_hook',
    'icon': '/dsl_integration_hub/static/description/icon.png',
    'license': 'LGPL-3',
    'price': 0,
    'currency': 'EUR',
}
