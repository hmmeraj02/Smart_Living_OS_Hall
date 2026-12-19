# -*- coding: utf-8 -*-
{
    'name': "BioTime DB Syncer",
    'version': '18.0.1.0.0',
    'summary': "Synchronize ZKTeco BioTime Database with Odoo HR Attendance",
    'description': """
BioTime DB Syncer
=================
This module connects directly to external ZKTeco BioTime MySQL databases to automatically synchronize attendance punch transactions into Odoo.

Key Features:
-------------
* **Direct MySQL Integration**: Connect to remote or local BioTime MySQL servers using PyMySQL.
* **Safe Incremental Sync**: Tracks the highest transaction ID (`last_sync_id`) and queries only new records, avoiding duplicate data transfer.
* **High Performance**: Employs dictionary cursors and bulk ORM creations (`create(vals_list)`) in batches.
* **Smart Employee Matching**: Resolves punches to `hr.employee` via Barcode, Identification ID, Device ID, or Name.
* **Automatic HR Attendance**: Automatically creates check-in and check-out records inside Odoo's native `hr.attendance` app.
* **Scheduled Background Automation**: Configurable cron job to periodically fetch biometric logs.
* **Detailed Biometric & Health Staging**: Captures full punch details including terminal SN, punch state, GPS, body temperature, and mask status.
    """,
    'category': 'Human Resources/Attendances',
    'author': "DSL",
    'company': "Daffodil Software Limited",
    'website': "https://www.daffodilsoft.com",
    'license': 'LGPL-3',
    'depends': [
        'base',
        'hr',
        'hr_attendance',
    ],
    'external_dependencies': {
        'python': ['pymysql'],
    },
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/biotime_connection_views.xml',
        'views/biotime_data_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
