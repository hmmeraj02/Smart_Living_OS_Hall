# -*- coding: utf-8 -*-
{
    'name': 'Fixed Asset Schedule Report (CS)',
    'summary': 'Fixed Assets Schedule Report - XLS, PDF, Preview',
    'description': """
Fixed Asset Schedule Report
============================
Generates Fixed Assets Schedule report showing:
- Historical Cost (Opening, Addition, Disposal, Closing)
- Depreciation Rate
- Accumulated Depreciation (Opening, Charge, Adjustment, Closing)
- Written Down Value (WDV)

Supports: PDF, XLS Export, HTML Preview
    """,
    'version': '18.0.1.0.0',
    'category': 'Accounting',
    'author': 'CS',
    'depends': ['base', 'account', 'om_account_asset', 'dsl_fixed_asset_management'],
    'data': [
        'security/ir.model.access.csv',
        'wizard/cs_asset_report_wizard_view.xml',
        'views/cs_asset_report_menu.xml',
        'report/cs_asset_schedule_report.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
}
