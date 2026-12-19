{
    'name': 'Newtec Cash/Bank/Day Report',
    'category': 'Accounting',
    'summary': """
                  Apps will create Cash/Bank/Day Report.
        """,
    'description': """This module will create multi-level group wise balance sheet of different account""",
    'sequence': 1,
    'version': '18.0.1.0.0',
    'author': 'Md. Abdullah Al Mamun',
    'company': 'A@M Software Valley',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'views/aam_report_wizard.xml',
        'views/aam_report_cbd_book.xml',
    ],
    'icon': '/aam_report_cash_bank_day_book_newtec/static/description/icon.png',
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
    'price': 199.0,
    'currency': 'EUR',
}