# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Events',
    'version': '18.0.1.0.0',
    'summary': 'Core Smart Living Events — room-based registration with ticket & invoice support',
    'description': """
        Extends Odoo Events for Smart Living management:
        - SL Type classification (M2O to dsl.sl.type)
        - Venue room M2O, portal description
        - Cancellation policy (allow/deadline)
        - Invoice auto-confirmation on payment
        - Event-venue flag on dsl.room and dsl.room.type
        - Invite contacts via mass mailing
        No dependency on dsl_hall_core, dsl_sl_portal, dsl_sl_dashboard or dsl_sl_notice_student.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'event',
        'account',
        'mass_mailing',
        'dsl_sl_core',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/event_event_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
