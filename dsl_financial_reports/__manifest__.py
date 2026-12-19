# -*- coding: utf-8 -*-
{
    'name': 'DSL Hall Financial Reports',
    'version': '18.0.1.2.0',
    'category': 'Accounting/Reporting',
    'summary': 'Hall-wise layered financial statements: P&L, Balance Sheet, Cash Flow, Changes in Equity, '
               'Trial Balance, General Ledger and Aged Receivables',
    'description': """
DSL Hall Financial Reports
==========================
* Configurable multi-level chart-of-account layers (L1 -> L2 -> L3 -> L4 -> L5 -> L6, with GL accounts linked at any level), auto-mapped by account code prefix
* Hall (residence block) dimension on every journal entry, derived from allocations, billing, collections and utility bills
* Profit & Loss, Balance Sheet, Cash Flow (indirect, always reconciles), Changes in Equity,
  Trial Balance, General Ledger and Aged Receivables with period comparison
* Drill-down from any layer to account and journal entry, PDF and XLSX export
* Responsive OWL panel, embedded in the Accountant Command Center and available as a stand-alone menu
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'contributors': ['Meraj Serker'],
    'depends': ['account', 'dsl_hall_core', 'dsl_smart_billing', 'dsl_sl_utility'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/coa_layer_data.xml',
        'views/coa_layer_views.xml',
        'views/account_views.xml',
        'views/menus.xml',
        'report/statement_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_financial_reports/static/src/css/fin_panel.css',
            'dsl_financial_reports/static/src/js/fin_panel.js',
            'dsl_financial_reports/static/src/xml/fin_panel.xml',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
