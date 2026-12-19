# -*- coding: utf-8 -*-
{
    'name': 'DSL Custom Inventory & Contact Extension',
    'version': '18.0.1.0.1',
    'summary': 'Product Additional tab, Code field alignment, Company/Vendor rename, Vendor ID sequence, and Balanced Contact Form',
    'description': """
Customizations for Inventory and Contacts:
=========================================
1. Products:
   - Moves Sales Taxes, Purchase Taxes, and Barcode to a dedicated "Additional" tab.
   - Moves the Reference field to the left side under General Information and renames it to "Code".
2. Contacts:
   - Renames "Company" to "Company/Vendor".
   - Updates Companies search filter to "Companies / Vendors".
   - Adds Vendor ID (vendor_id_string) auto-generated using ir.sequence, readonly, before Phone when is_company is true.
   - Individual: Website positioned between Tax ID and Tags.
   - Company: Website positioned below Email.
    """,
    'category': 'Customizations',
    'author': 'DSL',
    'website': 'https://daffodil-bd.com',
    'depends': [
        'base',
        'contacts',
        'product',
        'stock',
        'account',
        'dsl_sl_core',
        'bi_website_support_ticket',
        'daffodil_employee_extension',
    ],
    'data': [
        'data/ir_sequence_data.xml',
        'views/product_template_views.xml',
        'views/res_partner_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
