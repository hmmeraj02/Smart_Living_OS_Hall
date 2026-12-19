# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Asset Tracking',
    'summary': """Account Fixed Asset Management and Tracking""",
    'description': """

Fixed Asset Management
=======================
Generate and print fixed asset schedule, register and under custody report.
Some essential fields and asset barcode & search using barcode is integrated also.
    """,
    'version': '18.0.1.0.0',
    'author': 'Daffodil Software Limited',
    'company': "Daffodil Computers Limited",
    'category': 'Accounting',
    'website': "https://daffodil-bd.com",
    'sequence': 7,
    'depends': ['base','om_account_asset', 'account', 'hr', 'purchase','web'],
    'data': [
        'data/ir_sequence.xml',
        'security/asset_group.xml',
        'security/ir.model.access.csv',
        'views/fixed_asset_report_filter_wizard_view.xml',
        'views/fixed_asset_form_view.xml',
        'views/asset_movement.xml',
        'views/asset_barcode_configuration.xml',
        'views/asset_group.xml',
        'views/asset_location.xml',
        'views/asset_menufacturer.xml',
        'views/asset_post_view.xml',
        'views/fixed_asset_menu.xml',
        'report/fixed_asset_schedule_report.xml',
        'report/fixed_asset_register_report.xml',
        'report/fixed_asset_under_custody_report.xml',
        'report/asset_barcode_label.xml'
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': True,
    "license": "AGPL-3",
    "images": ['static/description/banner.gif'],
    "price": 370,
    "currency": "USD",
}
