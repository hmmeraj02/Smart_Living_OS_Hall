# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Supply Chain & Inventory Operations Hub',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Supply Chain',
    'summary': 'Unified Supply vs. Demand Intelligence, Store-to-Hall Dispatch, and Recipient Custody Handover Hub',
    'description': """
Smart Living Supply Chain & Inventory Operations Dashboard
==========================================================
End-to-end multi-location inventory, requisition fulfillment, and custody tracking system designed for university residence halls.

Key Capabilities:
-----------------
1. Supply vs. Demand Intelligence Cockpit:
   - Real-time visibility into hall material demands vs. Central Store (`WH/Stock`) available on-hand quantities.
   - Identifies fulfillment bottlenecks, stockout risks, and pending backorders.

2. Multi-Location Stock Hub ("Which, How Much, Under Where"):
   - Pinpoints stock counts across Central Main Warehouse, Hall Sub-Stores, and In-Transit goods.

3. 5-Stage Requisition-to-Custody Pipeline:
   - Full lifecycle: Hall Request -> Central Store Review -> Dispatch Challan & Transit -> Hall Delivery Receipt -> Room Allocation.

4. Handover Sign-Off & Custody Accountability ("Who Received That"):
   - Strict delivery verification logging receiver full name, employee/student ID, designation, handover timestamp, and digital acknowledgment.

5. Visual Analytics & Reporting:
   - Interactive Chart.js graphs (Supply vs Demand, Stock Distribution by Location, Requisition Stage Velocity).
   - Instant export to styled Excel (XLSX) spreadsheets and Executive PDF reports.
   - Strict 4 rows per page table pagination for clean operational review.

6. Trendy SaaS Design & 100% Mobile Responsive:
   - Bento grid KPI cards, high-contrast status tokens, and touch-optimized navigation.
    """,
    'author': 'Daffodil Software Ltd',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'web',
        'stock',
        'product',
        'dsl_hall_core',
        'dsl_sl_core_requisition',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/dashboard_views.xml',
        'views/custody_views.xml',
        'views/room_asset_views.xml',
        'views/menus.xml',
        'reports/supply_chain_report.xml',
        'reports/supply_chain_report_template.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_sl_supply_chain_dashboard/static/src/css/supply_chain_dashboard.css',
            'dsl_sl_supply_chain_dashboard/static/src/css/supply_chain_dashboard_mobile.css',
            'dsl_sl_supply_chain_dashboard/static/src/js/supply_chain_dashboard.js',
            'dsl_sl_supply_chain_dashboard/static/src/xml/supply_chain_dashboard.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'contributors': [
        'Md Azharul Amin Mulla<https://www.linkedin.com/in/azharul-amin-mulla/>',
        'Rasel Ali<https://raselali.me/>',
    ],
}
