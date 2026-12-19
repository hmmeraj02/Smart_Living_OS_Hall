# -*- coding: utf-8 -*-
{
    'name': 'Student',
    'version': '18.0.1.0.0',
    'summary': 'Student Management Module',
    'description': """
        This module manages student records.
        - Student: Core student model with personal, contact, and financial information.
    """,
    'category': 'Education',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'mail', 'account', 'dsl_semester'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/dsl_student_views.xml',
        'views/menus.xml',
    ],
    'demo': [],
    'assets': {
        'web.assets_backend': [
            'dsl_student/static/src/css/dsl_student_kanban.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
