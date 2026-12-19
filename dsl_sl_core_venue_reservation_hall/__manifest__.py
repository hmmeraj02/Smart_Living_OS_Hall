# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Venue Reservation — Hall Extension',
    'version': '18.0.1.0.0',
    'summary': 'Extends venue reservation with Hall student/allocation fields, portal and dashboard',
    'description': """
        Extends dsl.sl.core.venue to add student_id and allocation_id.
        Only students with a provost-approved hall allocation can submit venue bookings.
        Auto-fills all location fields from either student or allocation selection.
        Includes portal pages at /my/sl/hall/venues and dashboard section.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_venue_reservation',
        'dsl_hall_core',
        'dsl_student',
        'dsl_sl_dashboard',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dsl_sl_core_venue_hall_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_core_venue_reservation_hall/static/src/xml/dashboard.xml',
            'dsl_sl_core_venue_reservation_hall/static/src/js/dashboard.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
