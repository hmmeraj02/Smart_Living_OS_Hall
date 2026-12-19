{
    'name': 'Newtec Payment Report',
    'category': 'Accounting',
    'summary': """
                  Apps will set accounting Entries.
        """,
    'description': """This module custom module for daffodil""",
    'sequence': 1,
    'version': '18.0.1.0.0',
    'author': 'Deen Islam & Moshin Khan',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'views/payment_report_data.xml',
        'views/payment_report_wizard.xml',
        'views/customer_vendor_payment_report.xml',
        'views/report_layout_inherit.xml',
        'views/combined_report_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 45.0,
    'currency': 'EUR',
}
