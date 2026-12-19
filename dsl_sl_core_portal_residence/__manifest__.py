# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Residence Portal',
    'version': '18.0.1.0.0',
    'summary': 'Portal for residence allocation — faculty, admin, guest partner types',
    'description': """
        Extends the Smart Living Core Portal (dsl_sl_core_portal) with residence features:
        - Partners with sl_partner_type in (faculty, admin, guest) get an enhanced
          portal dashboard that includes their residence allocation history.
        - Apply for a new Residence Allocation online.
        - Apply for a Cancellation of an approved allocation online.
        - View full history of allocations and cancellations.

        Depends on dsl_sl_university_residence_core for all residence models
        and on dsl_sl_core_portal for the shared green-themed portal layout.
    """,
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal',
        'dsl_sl_university_residence_core',
        'dsl_sl_guardian_portal',
        'dsl_semester',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_residence.xml',
        'views/portal_sidebar_residence.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dsl_sl_core_portal_residence/static/src/css/portal_residence.css',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
