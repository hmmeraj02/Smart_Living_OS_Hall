# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Notice — Student Targeting',
    'version': '18.0.1.0.0',
    'summary': 'Extends SL Room Notice with By Student, All Students, and By Gender targets',
    'description': 'Adds student-based and gender-based notice targeting to dsl_sl_notice using dsl.student.',
    'author': 'DSL',
    'category': 'Smart Living',
    'depends': ['dsl_sl_notice', 'dsl_student'],
    'data': [
        'views/dsl_sl_notice_student_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
