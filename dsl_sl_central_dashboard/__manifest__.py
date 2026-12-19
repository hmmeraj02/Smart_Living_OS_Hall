# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Central Executive Dashboard',
    'version': '18.0.1.4.11',
    'category': 'Hall Management/Dashboard',
    'summary': 'Executive Command Center & Actionable Intelligence for Chairman, Owner & Board of Trustees',
    'description': """
Smart Living Central Executive Dashboard
========================================
Comprehensive executive command center for University Chairman, Managing Director, and Chief Provost.
Unifies:
- Hall Operations & Real Estate (Bed Occupancy, Bed counts, Gender split, Room Allocation Requests)
- Financial Health & Revenue Assurance (Invoiced, Collected, Receivables Aging, Top Debtors)
- Utility & Energy Monitoring (Monthly spend trends, Floor variance spikes, Vendor bills)
- Hall Workforce & Staff Operations (Staff attendance today, Shift duties, Maintenance SLA turnaround)
- Student Safety & Physical Presence (In-hall vs Approved Outstation Leave, Overdue returns)
- Proactive Executive Alert Ticker (Approval bottlenecks, Overdue rent warnings, Critical maintenance)
- Embedded Hall AI Assistant Chat Widget (Natural language queries, voice input, chatter file attachment preview/download)
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'web',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_central_dashboard/static/src/css/central_dashboard.css',
            'dsl_sl_central_dashboard/static/src/css/central_dashboard_mobile.css',
            'dsl_sl_central_dashboard/static/src/js/central_dashboard.js',
            'dsl_sl_central_dashboard/static/src/xml/central_dashboard.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'contributors': [
        'Md Azharul Amin Mulla<https://www.linkedin.com/in/azharul-amin-mulla/>',
        'Rasel Ali',
    ],
}

