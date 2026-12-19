# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Guardian Portal',
    'version': '18.0.1.0.0',
    'summary': 'Guardian read-only portal for Smart Living — dashboard, allocations, invoices, complains, notices',
    'description': """
        Provides the guardian portal experience for Smart Living:
        - Guardian home dashboard (/my redirected for guardian users)
        - Allocation / renewal / cancellation read-only views
        - Invoice list and detail
        - Complain list and new complain form
        - Notices (filtered to linked students)
        - Profile update and change password pages

        Extracted from dsl_sl_portal. Depends on dsl_sl_guardian for the
        guardian model, and on dsl_sl_portal for shared portal CSS / layout.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_guardian',
        'dsl_sl_core_portal',
        'dsl_sl_core_complain_hall',
        'dsl_sl_notice_student',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_guardian.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dsl_sl_guardian_portal/static/src/css/guardian_portal.css',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
