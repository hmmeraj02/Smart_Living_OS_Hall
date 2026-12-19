# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Reports',
    'version': '18.0.1.0.0',
    'summary': 'Advanced Reports for Smart Living System',
    'description': """
        Provides Smart Living Availability, Smart Living Payment, and Smart Living Collection Reports.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': ['dsl_hall_core', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'views/sl_report_wizard_views.xml',
        'reports/sl_report_templates.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
