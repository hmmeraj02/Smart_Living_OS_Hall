# -*- coding: utf-8 -*-
{
    'name': 'CS Purchase Auto Asset Create',
    'version': '18.0.1.0.0',
    'category': 'Purchase',
    'summary': 'Create fixed assets automatically from asset purchase orders',
    'author': 'CS',
    'depends': [
        'purchase',
        'stock',
        'purchase_stock',
        'dsl_fixed_asset_management',
    ],
    'data': [
        'views/product_views.xml',
        'views/purchase_views.xml',
        'views/asset_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
