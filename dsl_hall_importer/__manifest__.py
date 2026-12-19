# -*- coding: utf-8 -*-
{
    "name": "DSL Hall Importer",
    "version": "18.0.1.0.0",
    "summary": "Import Hall, Level, Room, Room Type, and Rent configuration from Excel (.xlsx, .xls) and CSV files",
    "description": """
DSL Hall Importer Module
========================
Bulk import tool for Smart Hall infrastructure and pricing configuration into Odoo:
- Hall / Building (dsl.sl)
- Level / Floor (dsl.level)
- Room Type (dsl.room.type) with Capacity & Registration Cost
- Room (dsl.room)
- Room Rent Pricing (dsl.room.rent) with Semester Type & Booking Type

Key Features:
-------------
* Supports Excel (.xlsx, .xls) and CSV file uploads.
* Downloadable pre-filled demo Excel and CSV templates.
* Comprehensive column header auto-detection.
* Automatic validation of Semester Types with detailed row error reporting.
* Auto-creation or linking of Halls, Levels, Room Types, Rooms, and Rent rules.
* Detailed post-import summary and error grid.
    """,
    "category": "Smart Living",
    "author": "Daffodil Software Ltd. (DSL)",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "mail",
        "dsl_semester",
        "dsl_sl_core",
        "dsl_hall_core",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/hall_import_wizard_views.xml",
        "wizard/hall_allocation_import_wizard_views.xml",
        "wizard/hall_cancel_import_wizard_views.xml",
        "views/menus.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
