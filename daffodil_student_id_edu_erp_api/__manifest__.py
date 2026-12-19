# -*- coding: utf-8 -*-
{
    'name': 'Edu ERP API Integration (Student Info)',
    'summary': """Edu ERP API integration for data sync.""",
    'description': """
Edu ERP API Integration (Student Info)
======================================
Edu ERP API integration (Student Info) for data sync.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan',
    'company': 'Daffodil Software Limited',
    'website': 'https://github.com/JeshadKhan',
    'category': 'Tools',
    'sequence': 1,
    'depends': [
        'base',
        'dsl_student',
        'daffodil_edu_erp_api',
        'dsl_integration_hub',
    ],
    'data': [
        ## View
        'views/op_student_view.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_student_id_edu_erp_api/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
