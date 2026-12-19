# -*- coding: utf-8 -*-
{
    "name": "DSL Hall Fee & Due Importer",
    "version": "18.0.1.0.0",
    "summary": "Bulk import Room Rent fees and Student Hall Dues from Excel",
    "description": """
DSL Hall Fee & Due Importer
===========================
This module provides two bulk import wizards:

1. Import Room Fees (dsl.hall.fee.import.wizard):
   - Reads fee schedule from Excel and applies to Room Types (dsl.room.rent).

2. Import Student Dues (dsl.hall.due.import.wizard):
   - Reads 3-column Excel/CSV file: [Student ID, Student registration no, due].
   - Searches dsl.sl.allocation.request by student_id_string or student_registration_no.
   - Creates customer invoices (account.move) with product from res.config.settings (sl_rent_product_id).
   - Populates sl_allocation_id, semester_type_id, semester_id, semester_year, start_date, and end_date on account.move.
   - Updates move_ids on dsl.sl.allocation.request and dsl.student.
    """,
    "category": "Smart Living",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "account",
        "product",
        "dsl_hall_core",
        "dsl_student",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/hall_fee_import_wizard_views.xml",
        "wizard/hall_due_import_wizard_views.xml",
        "views/menus.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
