# -*- coding: utf-8 -*-
{
    'name': 'Hall Management — Notice',
    'version': '18.0.1.0.0',
    'summary': 'Adds a Notice menu item inside the Hall Management app',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': ['dsl_hall_core', 'dsl_sl_notice_student'],
    'data': [
        'views/dsl_hall_notice_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
