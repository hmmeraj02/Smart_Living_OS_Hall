# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Portal — Complaints',
    'version': '18.0.1.0.0',
    'summary': 'Portal interface for submitting and tracking complaints',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal',
        'dsl_sl_core_complain',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_complain.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
