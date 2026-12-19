# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Dining',
    'version': '18.0.3.0.0',
    'summary': 'Dining Management for Smart Living Facilities',
    'description': """
        Manage Dining Types, Menus, Sessions, Registrations, Meal-offs,
        Guest Meals and Daily Orders for Smart Living Dining facilities.
        Includes Kitchen BoM/Production filtering, PO creation from dining orders,
        and cost price sync on PO receipt.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'website': 'https://www.yourcompany.com',
    'depends': [
        'base',
        'mail',
        'account',
        'product',
        'mrp',
        'purchase',
        'stock',
        'dsl_sl_core',
        'multi_level_approval',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',

        'data/ir_sequence.xml',
        'data/ir_cron.xml',
        'data/dsl_sl_dining_weekday_data.xml',

        'views/dsl_sl_type_inherit_views.xml',
        'views/dsl_sl_dining_type_views.xml',
        'views/dsl_sl_dining_menu_views.xml',
        'views/dsl_sl_dining_menu_line_views.xml',
        'views/dsl_sl_dining_session_views.xml',
        'views/dsl_sl_dining_session_activate_wizard_views.xml',
        'views/dsl_sl_dining_registration_views.xml',
        'views/dsl_sl_dining_meal_off_views.xml',
        'views/dsl_sl_dining_guest_meal_views.xml',
        'views/dsl_sl_dining_order_views.xml',
        'views/dsl_sl_dining_mrp_bom_views.xml',
        'views/dsl_sl_dining_vendor_views.xml',
        'views/dsl_sl_dining_create_po_wizard_views.xml',
        'views/dsl_sl_dining_config_settings_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
