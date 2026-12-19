# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Student Leave Status',
    'version': '18.0.1.0.0',
    'summary': 'Track student out pass and leave status with departure and arrival dates/times in AM/PM format',
    'category': 'Smart Living',
    'author': 'DSL',
    'website': 'https://daffodilvarsity.edu.bd',
    'depends': [
        'base',
        'mail',
        'portal',
        'dsl_student',
        'dsl_hall_core',
        'dsl_sl_core_portal',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/ir_sequence_data.xml',
        'views/dsl_sl_leave_status_views.xml',
        'views/menus.xml',
        'views/portal_templates_leave_status.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}

