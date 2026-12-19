# -*- coding: utf-8 -*-
{
    "name": "DSL Account Bulk Narration",
    "version": "18.0.1.0.0",
    "summary": "Bulk add or update narration / terms on selected invoices (including posted invoices)",
    "description": """
DSL Account Bulk Narration
==========================
Adds an action to account.move (Invoices / Bills) that allows users to select
multiple invoices (including posted ones) and update or append narration / terms
and conditions in bulk via an action wizard.
    """,
    "category": "Accounting",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/account_bulk_narration_wizard_views.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
