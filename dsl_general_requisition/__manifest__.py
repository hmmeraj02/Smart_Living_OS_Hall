# -*- coding: utf-8 -*-
{
    'name': 'DSL General Requisition',
    'version': '18.0.2.0.0',
    'category': 'Inventory',
    'summary': 'General product requisition with multi-level approval, central requisition, store receive, stock allocation, and dashboard',
    'description': """
        DSL General Requisition for Odoo 18
        ===================================
        - Checkbox-style access rights (User / Dept Manager / Manager)
        - Multi-level approval: User -> Dept Manager -> Manager
        - Central Requisitions (Manager only) combining Department-Approved General Requisitions
        - Generate button to pull in-progress Hall Requisitions
        - Receive from Store wizard with stock impact into central stock
        - Issue/Allocate products to hall locations via internal stock transfers
        - 3-quantity tracking: Required / Received / Issued
        - Purchase order integration and hard copy requisition reports
        - Automatic inventory deduction upon completion
        - Modern OWL 2 Interactive Dashboard
    """,
    'author': 'DSL',
    'license': 'LGPL-3',
    'depends': ['hr', 'stock', 'product', 'mail', 'uom', 'web', 'account', 'dsl_sl_core_requisition', 'purchase'],
    'data': [
        'security/requisition_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'report/requisition_report.xml',
        'report/requisition_report_template.xml',
        'report/central_requisition_report.xml',
        'report/central_requisition_report_template.xml',
        'wizard/receive_wizard_view.xml',
        'wizard/central_requisition_po_wizard_view.xml',
        'wizard/requisition_report_wizard_view.xml',
        'wizard/supply_chain_cleanup_wizard_view.xml',

        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
        'views/requisition_team_views.xml',
        'views/hr_employee_views.xml',
        'views/general_requisition_views.xml',
        'views/central_requisition_views.xml',
        'views/core_requisition_inherit_views.xml',
        'views/product_issue_views.xml',
        'views/purchase_order_views.xml',
        'views/product_category_inherit_views.xml',
        'views/product_template_inherit_views.xml',
        'views/disposal_committee_views.xml',
        'views/disposal_approval_views.xml',
        'views/inventory_custom_menus.xml',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_general_requisition/static/src/css/dashboard.css',
            'dsl_general_requisition/static/src/xml/dashboard.xml',
            'dsl_general_requisition/static/src/js/dashboard.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'icon': '/dsl_general_requisition/static/description/icon.png',
}
