# -*- coding: utf-8 -*-
{
    'name': "DSL Settings Footer Remover",
    'description': """
        Remove About and Developer section From general settings.
    """,
    'author': "Daffodil Software Limited",
    'website': "https://daffodilsoft.com/",
    'category': 'Uncategorized',
    'version': '18.0.1.0',
    'depends': ['base',
                'base_setup'],
    'data': [
        ## Data
        'views/res_config_settings_view.xml',
    ],
    'demo': [
        'demo/demo.xml',
    ],
}
