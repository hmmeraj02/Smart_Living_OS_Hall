# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Dashboard',
    'version': '1.0',
    'category': 'Smart Living',
    'summary': 'Dashboard for Smart Living',
    'description': """
        Provides a dashboard for Smart Living with statistics and filters.
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'web', 'dsl_hall_core', 'dsl_sl_notice_student', 'dsl_sl_core_complain_hall', 'dsl_sl_core_requisition_hall'],
    # NOTE: the dashboard's AI chat panel calls the ai_assistant module's
    # /ai/chat endpoint at RUNTIME (soft dependency). It is intentionally NOT a
    # hard manifest dependency, so the dashboard keeps working even if the AI
    # module is not installed/ready (the chat just shows a friendly message).
    'data': [
        'views/dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_dashboard/static/src/css/dashboard.css',
            'dsl_sl_dashboard/static/src/xml/dashboard.xml',
            'dsl_sl_dashboard/static/src/js/dashboard.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
