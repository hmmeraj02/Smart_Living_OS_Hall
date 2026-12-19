# -*- coding: utf-8 -*-
{
    'name': 'DSL SL Dining Portal',
    'version': '18.0.1.0.0',
    'summary': 'Portal interface for Dining Registration, Guest Meal and Meal Off',
    'category': 'Portal',
    'author': 'DSL',
    'depends': ['dsl_sl_dining', 'dsl_sl_core_portal'],
    'data': [
        'security/ir.model.access.csv',
        'views/dining_session_portal_views.xml',
        'views/portal_dining_templates.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
