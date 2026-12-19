# -*- coding: utf-8 -*-
{
    'name': 'Edu ERP API Integration',
    'summary': """Edu ERP API integration for data sync.""",
    'description': """
Edu ERP API Integration
=======================
Edu ERP API integration for data sync.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan',
    'company': 'Daffodil Software Limited',
    'website': 'https://github.com/JeshadKhan',
    'category': 'Tools',
    'sequence': 1,
    'depends': [
        'base',
        'contacts',
        'account',
        'dsl_student',
        'dsl_hall_core',
        'dsl_integration_hub',
    ],
    'data': [
        ## Integration Hub
        'data/dsl_api_connector_data.xml',
        'security/eduerp_sync/ir.model.access.csv',

        ## View
        'views/account_payment_view.xml',
        'views/actions.xml',
        'views/student_eduerp_sync_views.xml',
        'views/student_sync_config_views.xml',
        'data/ir_cron_student_discovery.xml',
        'data/ir_cron_sync_payment.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_edu_erp_api/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
