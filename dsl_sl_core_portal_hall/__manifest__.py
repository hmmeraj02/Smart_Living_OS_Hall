# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Hall Portal',
    'version': '18.0.1.0.0',
    'summary': 'Student portal for Hall Allocation, Renewal and Cancellation requests',
    'description': """
        Provides the student-only portal experience for Hall Management:
        - Apply for Hall Allocation (/my/hall/allocations)
        - Apply for Hall Renewal   (/my/hall/renewals)
        - Apply for Hall Cancellation (/my/hall/cancellations)
        Only partners with sl_partner_type == 'student' can access these routes.
        Adds a separate "Hall" navigation block in the portal sidebar.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal',
        'dsl_hall_core',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/dsl_sl_terms_data.xml',
        'views/dsl_sl_terms_views.xml',
        'views/res_config_settings_views.xml',
        'views/portal_templates_hall.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
