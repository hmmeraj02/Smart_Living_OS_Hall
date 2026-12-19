# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Complain — Hall Extension',
    'version': '18.0.1.0.0',
    'summary': 'Extends dsl.sl.core.complain with student and allocation fields for Hall Management',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': ['dsl_sl_core_complain', 'dsl_hall_core', 'dsl_student'],
    'data': [
        'views/dsl_sl_core_complain_hall_views.xml',
        'views/dsl_sl_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
