# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Portal',
    'version': '18.0.1.0.0',
    'summary': 'Custom portal for Smart Living "user" partner type — dashboard, invoices, profile, security',
    'description': """
        Provides a branded portal experience for partners with sl_partner_type = 'user':
        - Home dashboard (/my) with invoice payment summary
        - Invoice list (/my/invoices)
        - My Profile (/my/sl/profile) — update name, phone, email
        - Change Password (/my/sl/security)

        Partners with sl_partner_type != 'user' (e.g. students, guardians)
        fall through to their own portal modules.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': ['dsl_sl_core', 'portal', 'web', 'account', 'account_payment', 'bi_website_support_ticket'],
    'data': [
        'views/portal_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dsl_sl_core_portal/static/src/css/portal.css',
            'dsl_sl_core_portal/static/src/js/portal_sidebar.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
