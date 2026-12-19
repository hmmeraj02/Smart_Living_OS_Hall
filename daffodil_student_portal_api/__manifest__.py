# -*- coding: utf-8 -*-
{
    'name': 'Student Portal API',
    'summary': """Student Portal API for providing api to build mobile application and other purpose.""",
    'description': """
Student Portal API
==================
Student Portal API for providing api to build mobile application and other purpose.
    """,
    'version': '18.0.1.0.0',
    'author': 'Md Habibur Rahman',
    'company': 'Daffodil International University (DIU)',
    'website': 'https://daffodilvarsity.edu.bd/',
    'category': 'Tools',
    'sequence': 1,
    'depends': [
        'base',
        'mail',
        'dsl_student',
        'dsl_hall_core',
        'dsl_smart_billing',
        'dsl_integration_hub',
    ],
    'data': [
        'data/dsl_api_connector_data.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_student_portal_api/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
