# -*- coding: utf-8 -*-
{
    'name': 'Helpdesk Support Extension Online',
    'summary': """Extend online features of Helpdesk Support.""",
    'description': """
Helpdesk Support Extension Online
=================================
Extend online features of Helpdesk Support.
    """,
    'version': '18.0.1.0.0',
    'author': 'Farhan Ahamed & Jeshad Khan',
    'company': 'Daffodil International University (DIU)',
    'website': 'https://github.com/JeshadKhan',
    'category': 'Education',
    'sequence': 1,
    'depends': [
        'base',
        'mail',
        'website',
        'hr',
        'bi_website_support_ticket',
        'daffodil_helpdesk_support_extension',
    ],
    'data': [
        'views/website_support_templates_extension.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'daffodil_helpdesk_support_extension_online/static/src/css/custom.css',
            'daffodil_helpdesk_support_extension_online/static/src/js/script.js',
        ],
    },
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_helpdesk_support_extension_online/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
