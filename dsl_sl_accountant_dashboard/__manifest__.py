# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Accountant Command Center',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Dashboard',
    'summary': 'Actionable Financial Command Center & Daily Operations Hub for Hall Accountants',
    'description': """
Smart Living Accountant Command Center
======================================
Unified "See & Do" operational and financial command center for University Residence Hall Accountants and Bursars.

Features:
- Live Cashier & Collections Hub (AR Aging, 1-Click Receipts, Collection Velocity)
- Tenancy Clearance Desk (Allocation fee verification, Lease renewal approvals, Resident checkout deposit refund clearances)
- Vendor Bills & Accounts Payable Hub (Utility bill verifications, Food procurement bills, Petty cash vouchers)
- Treasury & Bank Liquidity (Real-time bank balances, Bank reconciliation widget launcher, Internal cash-to-bank sweeps)
- Dining & Cafeteria Settlements (Monthly meal plan billing runs, Guest meals, Meal-off credit vouchers)
- Financial Statements & Aging: hall-wise P&L, Balance Sheet, Cash Flow, Changes in Equity, Trial Balance, General Ledger and Aged Receivables (dsl_financial_reports)
- Fast Action Modals: Direct 1-click execution for cash receipts, tenancy clearances, petty cash expenses, and internal transfers
- 100% Mobile Responsive with dedicated sticky mobile navigation and pinned data columns
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'web',
        'account',
        'om_account_budget',
        'dsl_financial_reports',
        'dsl_bill_and_budget',
        'dsl_external_entries',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_accountant_dashboard/static/src/css/accountant_dashboard.css',
            'dsl_sl_accountant_dashboard/static/src/css/accountant_dashboard_mobile.css',
            'dsl_sl_accountant_dashboard/static/src/js/accountant_dashboard.js',
            'dsl_sl_accountant_dashboard/static/src/xml/accountant_dashboard.xml',
            'dsl_sl_accountant_dashboard/static/src/css/accounts_mis.css',
            'dsl_sl_accountant_dashboard/static/src/js/accounts_mis.js',
            'dsl_sl_accountant_dashboard/static/src/xml/accounts_mis.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'contributors': [
        'Md Azharul Amin Mulla<https://www.linkedin.com/in/azharul-amin-mulla/>',
        'Rasel Ali',
    ],
}
