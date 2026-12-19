# -*- coding: utf-8 -*-
{
    'name': 'Maintenance Extension',
    'summary': """Extend features of Maintenance.""",
    'description': """
Maintenance Extension
==========================
Extend features of Maintenance.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan',
    'company': 'Daffodil International University (DIU)',
    'website': 'https://github.com/JeshadKhan',
    'category': 'Education',
    'sequence': 1,
    'depends': [
        'maintenance',
        'hr_maintenance',
    ],
    'data': [
        ## Security
        'security/maintenance_security.xml',
        'security/ir.model.access.csv',

        ## Data
        'data/maintenance_sequence.xml',
        'data/maintenance_stage_data.xml',

        ## View
        'views/maintenance_request_view.xml',
        'views/maintenance_team_view.xml',
        'views/maintenance_menus_override.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_maintenance_extension/static/description/icon.png",
    "images": ["/static/description/banner.png"],
    "license": "OPL-1",
    "price": 0,
    "currency": "EUR",
}
