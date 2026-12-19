# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Guardian',
    'version': '18.0.1.0.0',
    'summary': 'Guardian (parent) portal access for Smart Living students',
    'description': """
        - Manage guardian records linked to students (M2M)
        - Configurable relationship types (dsl.sl.relationship)
        - Toggle portal access per guardian
        - Guardian read-only portal: student summary, invoices, payment totals
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    # dsl_hall_core is intentionally excluded — it already depends on this module (circular)
    # portal is not listed — it is always installed as a base Odoo module
    'depends': ['dsl_student', 'dsl_sl_core', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/dsl_sl_relationship_data.xml',
        'views/dsl_sl_relationship_views.xml',
        'views/dsl_sl_guardian_views.xml',
        'views/dsl_student_inherit_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'assets': {},
}
