{
    'name': 'Office Expense Management Enterprise',
    'summary': 'External Operational Entries Enterprise',

    'category': 'Accounting',
    'version': '18.0.1.0.0',

    'sequence': 10,
    'description': """External Operational Entries""",

    'author': 'Daffodil Software Limited',
    'company': "Daffodil Computers Limited",
    'website': 'https://daffodil-bd.com',

    'depends': ['base', 'stock_account', 'stock', 'account', 'hr', 'dsl_accounting'],

    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',

        'views/external_entries.xml',
        'views/reports.xml',
        'views/res_config_settings_views.xml'
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    "license": "AGPL-3",
    "images": ['static/description/banner.gif'],
    "price": 200,
    "currency": "USD",
}
