# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Requisition - Hall',
    'version': '18.0.1.0.0',
    'summary': 'Hall Management integration for Smart Living Core Requisition',
    'description': 'Adds student_id/allocation_id to dsl.sl.core.requisition and registers Hall menus.',
    'author': 'DSL',
    'category': 'Smart Living',
    'depends': [
        'dsl_hall_core',
        'dsl_sl_core_requisition',
    ],
    'data': [
        'views/dsl_sl_views.xml',
        'views/dsl_sl_core_requisition_hall_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
