{
    "name": "Group/Categ wise Trial Balance Report",
    "category": 'Accounting',
    "summary": """
                  Apps will create Trial Balance Report.
        """,
    "description": """This module will create multi-level group wise balance sheet of different account""",
    "sequence": 1,
    "version": '18.0',
    "author": "Md. Abdullah Al Mamun",
    'company': 'A@M Software Valley',
    "depends": ['account',],
    "data": [
        'security/ir.model.access.csv',
        'views/aam_report_wizard.xml',
        'views/aam_report_trial_balance.xml',
    ],
    'icon': "/aam_report_trial_balance/static/description/icon.png",
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": True,
    "auto_install": False,
    "license": "OPL-1",
    'price':199.0,
    'currency':'EUR',     
}
