# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Sale Stock Purchase Review',
    'category': 'Mail',
    'author': 'Daffodil Software Limited',
    'support': 'https://daffodil-bd.com',
    'website': 'https://daffodil-bd.com',
    'description': """
Send Sale Stock Purchase Review Predically
=============================
""",
    'version': '18.0.1.0.6',
    'depends': [
        'web',
        'base',
        'mail',
        'portal',
        'resource',
        'account',
        'stock',
        'stock_account',
        'product',
        'sale',
        'purchase',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ssp_review_template_data.xml',
        'data/ssp_data.xml',
        'data/ir_cron_data.xml',
        'views/ssp_review_dashboard.xml',
        'report/ssp_review_report.xml',
        'views/ssp_views.xml',
        'views/account_move.xml'
    ],
    'assets': {
        'web.assets_backend': [
            'dsl_ssp_review_hms/static/src/scss/custom.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'post_init_hook': '_generate_summary_data',
}
