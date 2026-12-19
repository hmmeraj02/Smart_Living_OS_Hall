# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Hall All-In-One',
    'version': '18.0.1.0.0',
    'summary': 'Installs all Smart Living Hall modules at once',
    'description': """
Smart Living Hall All-In-One
============================
Meta-module to install the complete Smart Living Hall suite in one click.

Includes:
- Core Smart Living & Facility Management (dsl_sl_core, dsl_hall_core)
- Creative Website (dsl_creative_website)
- Academic Information (dsl_student, dsl_semester)
- Notices & Portals (dsl_hall_notice, dsl_sl_notice, dsl_sl_notice_portal, dsl_sl_notice_student)
- Complaints & Portals (dsl_sl_core_complain, dsl_sl_core_complain_hall, dsl_sl_core_portal_complain, dsl_sl_core_portal_complain_hall)
- Events & Portals (dsl_sl_core_event, dsl_sl_core_event_hall, dsl_sl_core_event_portal)
- Portals (dsl_sl_core_portal, dsl_sl_core_portal_hall)
- Requisitions & Portals (dsl_sl_core_requisition, dsl_sl_core_requisition_hall, dsl_sl_core_portal_requisition, dsl_sl_core_portal_requisition_hall)
- Venue Reservation & Portals (dsl_sl_core_venue_reservation, dsl_sl_core_venue_reservation_hall, dsl_sl_core_portal_venue_reservation, dsl_sl_core_portal_venue_reservation_hall)
- Dashboard (dsl_sl_dashboard)
- Guardian & Portal (dsl_sl_guardian, dsl_sl_guardian_portal)
    """,
    'category': 'Smart Living',
    'author': 'Daffodil Software Ltd. (DSL)',
    'website': 'https://daffodilweb.com',
    'license': 'LGPL-3',
    'depends': [
        'dsl_sl_core',
        'dsl_hall_core',
        'dsl_creative_website',
        'dsl_student',
        'dsl_semester',
        'dsl_sl_core_complain',
        'dsl_sl_core_complain_hall',
        'dsl_sl_core_event',
        'dsl_sl_core_event_hall',
        'dsl_sl_core_event_portal',
        'dsl_sl_core_portal',
        'dsl_sl_core_portal_complain',
        'dsl_sl_core_portal_complain_hall',
        'dsl_sl_core_portal_hall',
        'dsl_sl_core_portal_requisition',
        'dsl_sl_core_portal_requisition_hall',
        'dsl_sl_core_portal_venue_reservation',
        'dsl_sl_core_portal_venue_reservation_hall',
        'dsl_sl_core_requisition',
        'dsl_sl_core_requisition_hall',
        'dsl_sl_core_venue_reservation',
        'dsl_sl_core_venue_reservation_hall',
        'dsl_sl_dashboard',
        'dsl_sl_guardian',
        'dsl_sl_guardian_portal',
        'dsl_sl_notice',
        'dsl_sl_notice_portal',
        'dsl_sl_notice_student',
    ],
    'data': [],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
}
