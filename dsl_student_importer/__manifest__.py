# -*- coding: utf-8 -*-
{
    "name": "DSL Student Importer",
    "version": "18.0.1.0.0",
    "summary": "Import student records from Excel (.xlsx, .xls) and CSV files into dsl.student",
    "description": """
DSL Student Importer Module
===========================
Easily import bulk student records into the dsl.student model using Excel (.xlsx, .xls) or CSV files.

Key Features:
-------------
* Supports both Excel (.xlsx, .xls) and CSV file formats.
* Downloadable pre-formatted demo Excel and CSV template files with sample data.
* Clear instructions and field guidelines directly on the import wizard.
* Intelligent column header recognition (supports various case and spacing formats).
* Automatic matching and resolution of Relations (Country, Semester Type, Semester, Semester Year).
* Intelligent date parsing (supports DD/MM/YYYY, YYYY-MM-DD, DD-MM-YYYY, etc.).
* Option to create new students or update existing students (matched by Student ID, Registration No., or Email).
* Robust row-by-row error detection with detailed report showing the exact row number and failure reason.
    """,
    "category": "Education",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "mail",
        "dsl_student",
        "dsl_semester",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/student_import_wizard_views.xml",
        "views/menus.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
