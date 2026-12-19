# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Portal — Hall Complaints',
    'version': '18.0.1.0.0',
    'summary': 'Portal interface for Hall-specific complaint submission',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal_complain',
        'dsl_sl_core_complain_hall',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_complain_hall.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
