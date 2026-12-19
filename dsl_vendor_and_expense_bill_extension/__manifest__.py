# -*- coding: utf-8 -*-
{
    'name': 'DSL Vendor & Expense Bill Extension',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Vendor Bill Narration & Expense Entries Customizations and Reports',
    'description': """
        DSL Vendor & Expense Bill Extension:
        ===================================
        Part 1: Vendor Bills Customization
        - Renames 'Bill Reference' to 'Narration' on Vendor Bill form and list views.
        - Adds 'Payment Voucher' report under Actions -> Download, containing:
          * Bill table with Bill's Journal Items (Account Head, Partner, Description, Dr, Cr).
          * Payment table with Payment's Journal Items (Account, Cheque No, Partner, Label, Dr, Cr).
          * In Words, Narration, Received By, and approval signatures on 1 single line.

        Part 2: Expense Entries Customization
        - Hides 'Company' field from the Expense Entries form view.
        - Moves 'Memo' field to the left group and renames it to 'Reference' (form, tree, and report).
        - Corrects Expense Voucher report table: 1st row (Payment Journal) amount is shown in Credit column.
        - Updates Expense Voucher report signatures to 4 columns: Prepared By, Checked By, Recommended By, Approved By, with extra lines removed.
    """,
    'author': 'DSL',
    'license': 'OPL-1',
    'depends': [
        'account',
        'dsl_bill_and_budget',
        'dsl_external_entries',
    ],
    'data': [
        'views/account_move_views.xml',
        'views/expense_entries_views.xml',
        'reports/payment_voucher_report.xml',
        'reports/expense_voucher_report.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
