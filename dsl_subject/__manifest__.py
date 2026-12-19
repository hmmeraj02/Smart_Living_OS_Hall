# -*- coding: utf-8 -*-
{
    'name': 'DSL Faculty & Program',
    'version': '18.0.1.0.0',
    'summary': 'Faculty and Program management with Student',
    'description': """
        - Manage academic Faculties and Programs
        - Link Faculties and Programs to Students
        - Show Faculty (backend + portal)
    """,
    'category': 'Education',
    'author': 'DSL',
    'depends': [
        'dsl_student',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/dsl_department_views.xml',
        'views/dsl_subject_views.xml',
        'views/inherited_views.xml',
        # 'views/portal_templates.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
