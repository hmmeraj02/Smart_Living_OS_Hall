# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Events — Hall Extension',
    'version': '18.0.1.0.0',
    'summary': 'Hall-specific events: student registration, portal, and dashboard integration',
    'description': """
        Extends dsl_sl_core_event for Hall Management:
        - Filters events to SL Type search_code='SH'
        - event.registration extended with student_id, allocation, hall room
        - Standalone backend views (no marketing UTM fields)
        - Student portal: /my/sl/hall/events — list, detail, register, cancel
        - Backend SL Dashboard: Hall Events section
        Depends on dsl_hall_core, dsl_student, dsl_sl_portal, dsl_sl_dashboard.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_event',
        'dsl_hall_core',
        'dsl_student',
        'dsl_sl_dashboard',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/event_event_hall_views.xml',
        'views/event_registration_hall_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_core_event_hall/static/src/xml/dashboard.xml',
            'dsl_sl_core_event_hall/static/src/js/dashboard.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
