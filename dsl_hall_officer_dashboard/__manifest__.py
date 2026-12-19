# -*- coding: utf-8 -*-
{
    'name': 'Smart Hall Officer Desk Dashboard',
    'version': '18.0.1.0.0',
    'category': 'Smart Living/Dashboard',
    'summary': 'All-in-One Responsive Operational Command Desk for Hall Officers',
    'description': """
Hall Officer Desk Dashboard
===========================
Enterprise operational command dashboard designed exclusively for Hall Officers:
- Multi-device, fully responsive layout (Mobile, Tablet, Desktop)
- Hall Officer's Assigned Hall Summary (Capacity, Occupancy %, Active Residents, Pipeline)
- Room Allocations Pipeline (New Allocations, Transfers, Renewals, Vacate/Cancellations)
- Student Leave Desk (Pending Leave Approvals, Departure/Return Tracking, 1-Click Status Update)
- Helpdesk & Resident Support (Tickets & Complaint Management)
- Maintenance Work Orders & Equipment Status
- Hall Digital Notice Feed & Quick Announcement Publishing
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'web',
        'dsl_hall_core',
        'dsl_sl_core',
        'dsl_sl_leave_status',
        'dsl_hall_notice',
        'dsl_sl_notice',
        'daffodil_helpdesk_support_extension',
        'daffodil_maintenance_extension',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_hall_officer_dashboard/static/src/css/officer_dashboard.css',
            'dsl_hall_officer_dashboard/static/src/xml/officer_dashboard.xml',
            'dsl_hall_officer_dashboard/static/src/js/officer_dashboard.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}

