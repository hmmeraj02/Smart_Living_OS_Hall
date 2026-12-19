# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Dining Report',
    'version': '18.0.1.0.0',
    'summary': 'Due Report for Dining Management',
    'description': 'Provides a Due Report wizard for Dining registrations with PDF and Excel export.',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': ['dsl_sl_dining'],
    'data': [
        'security/ir.model.access.csv',
        'reports/dsl_sl_dining_due_report.xml',
        'views/dsl_sl_dining_due_report_wizard_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
