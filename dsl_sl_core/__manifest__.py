# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Core',
    'version': '18.0.1.0.0',
    'summary': 'Smart Living Type Management',
    'description': """
        Manage Smart Living Types for categorizing Smart Living facilities.
        Provides the dsl.sl.type model used by the Smart Living Management module.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'mail', 'contacts'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',

        'data/ir_sequence.xml',
        'data/dsl_sl_type_data.xml',

        'views/dsl_sl_type_views.xml',
        'views/res_partner_views.xml',
        'views/dsl_room_type_views.xml',
        'views/dsl_sl_views.xml',
        'views/dsl_level_views.xml',
        'views/dsl_room_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
