# -*- coding: utf-8 -*-
{
    'name': 'Smart Hall Provost Dashboard',
    'version': '18.0.1.0.0',
    'category': 'Smart Living/Dashboard',
    'summary': 'Executive Action Dashboard for Hall Provosts',
    'description': """
Provost Action Dashboard
========================
Provides an executive command and approval dashboard designed exclusively for Hall Provosts:
- Sidebar menu with expandable/collapsible navigation and future menu integration slots
- Occupancy KPI Ribbon (Total Rooms, Total Seats, Booked Seats, Available Seats)
- Core Approval Action Cards (Allocation, Room Transfer, Renewal, Clearance) with 4-state status breakdown
- Support & Welfare (Requisitions, Complaints, Student Leave Status)
- One-click navigation and bulk approval workflow support
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'web',
        'hr_holidays',
        'dsl_hall_core',
        'dsl_sl_core_requisition_hall',
        'dsl_sl_core_complain_hall',
        'dsl_sl_leave_status',
        'dsl_hall_notice',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_provost_dashboard/static/src/css/provost_dashboard.css',
            'dsl_provost_dashboard/static/src/xml/provost_dashboard.xml',
            'dsl_provost_dashboard/static/src/js/provost_dashboard.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
