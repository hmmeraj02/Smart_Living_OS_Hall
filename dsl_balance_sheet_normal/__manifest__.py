{
    "name": "Balance Sheet Report Normal",
    "category": 'Accounting',
    "summary": """
                  Apps will create balance sheet report.
        """,
    "description": """This module will create multi-level group wise balance sheet of different account""",
    "sequence": 1,
    "version": '18.0',
    "author": "Deen Islam",
    'company': 'Daffodil Software Limited',
    "depends": ['account'],
    "data": [
        'security/ir.model.access.csv',
        'views/normal_balance_sheet_report_wizard.xml',
        'views/normal_balance_sheet_report.xml',
    ],
    'icon': "/dsl_balance_sheet_normal/static/description/icon.png",
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": True,
    "auto_install": False,
    "license": "OPL-1",
    'price':199.0,
    'currency':'EUR',     
}
