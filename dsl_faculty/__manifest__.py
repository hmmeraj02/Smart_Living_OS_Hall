# -*- coding: utf-8 -*-
{
    'name': 'Faculty',
    'version': '18.0.1.0.0',
    'summary': 'Faculty Management Module',
    'description': """
        This module manages faculty records.
        - Faculty: Core faculty model with personal and contact information.
        - Student Supervisor History: Tracks which faculty member supervises each student.
    """,
    'category': 'Education',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'mail', 'dsl_student'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/dsl_faculty_views.xml',
        'views/dsl_student_inherit_views.xml',
        'views/menus.xml',
    ],
    'demo': [],
    'assets': {
        'web.assets_backend': [
            'dsl_faculty/static/src/css/dsl_faculty_kanban.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
