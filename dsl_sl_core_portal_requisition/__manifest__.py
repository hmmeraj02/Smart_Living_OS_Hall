# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Portal — Requisitions',
    'version': '18.0.1.0.0',
    'summary': 'Portal interface for submitting and tracking requisitions',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal',
        'dsl_sl_core_requisition',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/portal_templates_requisition.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
