# -*- coding: utf-8 -*-
{
    'name': 'Smart Billing Reports',
    'version': '18.0.1.0.0',
    'summary': 'Daily and Monthly Collection Reports with live filters, Landscape PDF & XLSX export',
    'description': """
Smart Billing Reports
=====================
Comprehensive collection reporting for Smart Billing:
- Daily Collection Report: detailed list of student collections with Reg, Rent, Other fees, and totals.
- Monthly Collection Report: day-by-day fee collection statements.
- Interactive control panel view with live date, hall, level, journal, user, and payment type filters.
- Landscape PDF export with three signature blocks (Prepared By, Checked By, Director / Head).
- Professional XLSX export with formatted data and summary tables.
    """,
    'category': 'Education/Reporting',
    'author': 'Daffodil Software Limited',
    'company': 'Daffodil Software Limited',
    'website': 'https://daffodil.software',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'web',
        'account',
        'dsl_hall_core',
        'dsl_smart_billing',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/paperformat.xml',
        'views/report_templates.xml',
        'views/report_views.xml',
        'views/menuitems.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_smart_billing_report/static/src/css/billing_report.css',
            'dsl_smart_billing_report/static/src/js/billing_report.js',
            'dsl_smart_billing_report/static/src/xml/billing_report.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
