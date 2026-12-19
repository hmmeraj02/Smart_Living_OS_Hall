# -*- coding: utf-8 -*-
{
    'name': 'DSL HR Dashboard',
    'version': '18.0.1.0.0',
    'summary': 'Interactive HR Dashboard for Management and Leave Lookups',
    'description': """
DSL HR Dashboard
=================
Provides an interactive Single Page Application (SPA) dashboard containing:
- Daily Management Dashboard (At a Glance)
- Monthly Attendance Summary & Analytics
- Individual Day-by-day Attendance Sheet
- Central Leave Dashboard
- Employee Wise Leave Lookup
    """,
    'category': 'Human Resources',
    'author': 'DSL',
    'depends': [
        'hr', 
        'hr_attendance', 
        'hr_holidays', 
        'resource',
        'dsl_hr_attendance_report',
        'dsl_hr_holidays_approval',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_hr_dashboard/static/src/css/dashboard.scss',
            'dsl_hr_dashboard/static/src/js/dashboard.js',
            'dsl_hr_dashboard/static/src/xml/dashboard_templates.xml',
        ],
    },
    'license': 'AGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
    'contributors': [
        'Hossain Md. Meraj <https://github.com/hmmeraj02>',
    ],
}
