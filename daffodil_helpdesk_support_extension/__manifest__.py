# -*- coding: utf-8 -*-
{
    'name': 'Helpdesk Support Extension',
    'summary': """Extend features of Helpdesk Support.""",
    'description': """
Helpdesk Support Extension
==========================
Extend features of Helpdesk Support.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan & Abir Mahmud',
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
    ],
    'data': [
        ## Security
        'security/ir.model.access.csv',
        'security/website_support_security.xml',

        ## View
        'views/support_ticket_type_view.xml',
        'views/support_team_view.xml',
        'views/support_ticket_view.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_helpdesk_support_extension/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
