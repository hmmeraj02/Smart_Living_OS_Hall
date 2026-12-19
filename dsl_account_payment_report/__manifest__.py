# -*- coding: utf-8 -*-
{
    "name": "DSL Account Payment Report",
    "version": "18.0.1.0.0",
    "summary": "Dynamic Payment Statement Report with live filters, PDF and XLSX export (Receive Amount & Payment Voucher)",
    "description": """
DSL Account Payment Report
==========================
Comprehensive payment statement reporting module inspired by Odoo Accounting design:
- Interactive report view with live filters: From Date, To Date, Report Type (Receive Amount / Payment Voucher).
- One-click PDF export matching the exact payment statement layout.
- One-click XLSX Excel export with auto-formatted numeric columns and summary tables.
- Full details: Date, INV / MR / BILL, Partner Name, Cash, Bank, Inv. Amount, Due, and Totals.
    """,
    "category": "Accounting/Reporting",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "account",
        "web",
        "dsl_accounting",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/report_templates.xml",
        "views/menuitems.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dsl_account_payment_report/static/src/css/payment_report.css",
            "dsl_account_payment_report/static/src/js/payment_report.js",
            "dsl_account_payment_report/static/src/xml/payment_report.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
