# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Room Notice',
    'version': '18.0.1.0.0',
    'summary': 'Send notices to allocated room users by hall, level, room, user, or gender',
    'description': 'Publish notices targeted to allocated room users via dsl.room.allocated_user_ids.',
    'author': 'DSL',
    'category': 'Smart Living',
    'depends': ['dsl_sl_core', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/dsl_sl_notice_views.xml',
        'views/dsl_sl_notice_recipient_wizard_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
