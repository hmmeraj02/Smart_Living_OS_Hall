# -*- coding: utf-8 -*-
{
    'name': 'Hall ERP API Integration',
    'summary': """Hall ERP API integration for data sync.""",
    'description': """
Hall ERP API Integration
=======================
Hall ERP API integration for data sync.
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
        'data/ir_cron_sync_hallerp.xml',

        ## View
        'views/op_student_view.xml',
        'views/hall_portal_dashboard_template.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_hall_erp_api/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
