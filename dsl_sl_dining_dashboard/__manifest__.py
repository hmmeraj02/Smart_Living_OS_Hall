# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Dining Dashboard',
    'version': '18.0.1.0.0',
    'category': 'Smart Living',
    'summary': 'Dashboard for Smart Living Dining Management',
    'description': """
        Provides a dashboard for Smart Living Dining Management with
        session statistics, registration counters, capacity tracking,
        meal-off/guest-meal summaries and daily activity blocks.
    """,
    'author': 'DSL',
    'depends': ['base', 'web', 'dsl_sl_dining'],
    'data': [
        'views/dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_dining_dashboard/static/src/css/dashboard.css',
            'dsl_sl_dining_dashboard/static/src/xml/dashboard.xml',
            'dsl_sl_dining_dashboard/static/src/js/dashboard.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}