# -*- coding: utf-8 -*-
{
    'name': 'DSL Leave Approval',
    'version': '18.0.1.0.0',
    'summary': 'Recommender + Supervisor two-level leave approval',
    'description': """
DSL Leave Approval
==================
Features:
- Recommender-only approval (single level)
- Recommender + Supervisor approval (two levels)
- Approval wizard with comment/note
- Activity-based notifications
- Dashboard compatible
    """,
    'category': 'Human Resources',
    'author': 'DSL',
    'depends': ['hr_holidays', 'resource', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'wizards/leave_approval_wizard.xml',
        'views/hr_employee_views.xml',
        'views/hr_leave_views.xml',
        'views/hr_leave_type_views.xml',
        'views/resource_calendar_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_hr_holidays_approval/static/src/scss/attachment_preview.scss',
            'dsl_hr_holidays_approval/static/src/js/attachment_preview.js',
            'dsl_hr_holidays_approval/static/src/xml/attachment_preview.xml',
        ],
    },
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'contributors': [
        'Meraj Serker <https://github.com/MerajAlif>',
    ],
}
