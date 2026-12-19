# -*- coding: utf-8 -*-
{
    'name': 'Semester',
    'version': '18.0.1.0.0',
    'summary': 'Semester Management Module',
    'description': """
        This module manages semester types and semesters.
        - Semester Type: Categories like Tri-Semester, Bi-Semester, etc.
        - Semester: Individual semesters with schedule details.
    """,
    'category': 'Education',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'data/default_semester_types.xml',
        'views/dsl_semester_type_views.xml',
        'views/dsl_semester_views.xml',
        'views/menus.xml',
    ],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
