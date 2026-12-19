{
    'name': 'Newtec Group/Categ wise General Ledger Report',
    'category': 'Accounting',
    'summary': """
                  Apps will create General Ledgers Report.
        """,
    'description': """This module will create General Ledger of different account""",
    'sequence': 1,
    'version': '18.0.1.0.0',
    'author': 'Deen Islam',
    'company': 'A@M Software Valley',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'views/aam_report_wizard.xml',
        'views/aam_report_general_ledger.xml',
    ],
    'icon': '/aam_report_general_ledger_newtec/static/description/icon.png',
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
    'price': 199.0,
    'currency': 'EUR',
}