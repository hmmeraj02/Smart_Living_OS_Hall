# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Notice Portal',
    'version': '18.0.1.0.0',
    'summary': 'Portal page showing published notices for the logged-in user',
    'description': """
        Provides a portal notice list and detail view for any SL portal user.
        - Sidebar link (after My Requisitions) visible to all sl_partner_type users.
        - Notices filtered by: published, from_date <= today <= to_date, and user is in target.
        - Attached files are downloadable from the detail page.
        - Notice count block injected into the portal dashboard.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal',
        'dsl_sl_notice',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_notice.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dsl_sl_notice_portal/static/src/css/notice_portal.css',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
