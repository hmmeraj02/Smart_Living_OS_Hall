# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Event Portal',
    'version': '18.0.1.0.0',
    'category': 'Smart Living',
    'summary': 'Portal access for Smart Living Events — registration, tickets, questions and cancellation',
    'description': """
        Provides a portal interface for Smart Living Events:
        - Event listing (public + restricted to invited users)
        - Ticket selection and portal payment
        - Event questions (mandatory validation)
        - Registration status and cancellation with deadline enforcement
        No dependency on hall, residence, requisition or complaint modules.
    """,
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_event',
        'dsl_sl_core_portal',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_event.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
