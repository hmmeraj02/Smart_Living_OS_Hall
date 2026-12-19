# -*- coding: utf-8 -*-
{
    "name": "DSL Hall Cancel Failed Row Logger",
    "version": "18.0.1.0.0",
    "summary": "Persistently store and export failed rows from Hall Cancel Data Import with all Excel columns, Row #, and Error Description",
    "description": """
DSL Hall Cancel Failed Row Logger
=================================
Stores failed rows from 'Import Hall Cancel Data' (dsl.hall.cancel.import.wizard) into a persistent table (`dsl.hall.cancel.failed.row`) across multiple file uploads.

Key Features:
-------------
* Automatically captures all 13 Excel columns along with 'Row #' and 'Error Description' whenever a row fails during Hall Cancel Data Import.
* Accumulates failed rows across multiple uploaded Excel (.xlsx, .xls) or CSV (.csv) files.
* Dedicated menu under Smart Hall -> Configuration -> Import -> Hall Cancel Failed Rows.
* Supports both standard Odoo List Export and one-click styled Excel (.xlsx) / CSV export.
    """,
    "category": "Smart Living",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "dsl_hall_core",
        "dsl_hall_importer",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/hall_cancel_failed_row_views.xml",
        "views/hall_cancel_import_wizard_views.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}

