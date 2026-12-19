# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Portal — Venue Reservation',
    'version': '18.0.1.0.0',
    'summary': 'Portal venue booking for any SL portal user — list, new, detail, cancel',
    'description': """
        Provides portal venue reservation pages for all sl_partner_type users:
        - Sidebar link (My Venues) after My Notices
        - Booking form: only rooms with is_venue=True are selectable
        - Overlap check: same date range blocks booking (reject/cancel excluded)
        - My Bookings list and detail view
        - Dashboard venue count block
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_venue_reservation',
        'dsl_sl_core_portal',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_venue.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dsl_sl_core_portal_venue_reservation/static/src/css/venue_portal.css',
            'dsl_sl_core_portal_venue_reservation/static/src/js/venue_form.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
