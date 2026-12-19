# -*- coding: utf-8 -*-
{
    'name': 'DSL HR Attendance Report',
    'version': '18.0.1.1.0',
    'summary': 'Detailed individual attendance report wizard',
    'description': """
Adds a reporting wizard under Attendances > Reporting and prints a
day-by-day attendance PDF for a selected employee and date range.
    """,
    'category': 'Human Resources/Attendances',
    'author': 'Daffodil Software Limited',
    'website': 'https://daffodilsoft.com',
    'depends': [
        'hr_attendance',
        'hr_holidays',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/attendance_report_wizard_views.xml',
        'report/attendance_report_templates.xml',
        'report/attendance_report_actions.xml',
    ],
    'contributors': [
        'Meraj Serker <https://github.com/MerajAlif>',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'post_init_hook': 'post_init_hook',
    'license': 'AGPL-3',
}
