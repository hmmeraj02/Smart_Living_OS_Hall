# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core Venue Reservation',
    'version': '18.0.1.0.0',
    'summary': 'Venue room booking for Smart Living — user-centric, no student dependency',
    'description': """
        Allows users (internal or portal) to book venue rooms (common halls, event spaces)
        for specific date/time ranges. Includes a full approval workflow (multi-level)
        and invoice generation. No dsl_student or dsl_hall_core dependency.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core',
        'multi_level_approval',
        'account',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/res_config_settings_views.xml',
        'views/dsl_room_type_views.xml',
        'views/dsl_room_views.xml',
        'views/dsl_sl_core_venue_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
