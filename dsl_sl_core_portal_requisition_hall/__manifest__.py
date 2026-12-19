# -*- coding: utf-8 -*-
{
    'name': 'Smart Living Portal — Requisitions (Hall)',
    'version': '18.0.1.0.0',
    'summary': 'Hall allocation injection for the Requisition Portal',
    'category': 'Smart Living',
    'author': 'DSL',
    'depends': [
        'dsl_sl_core_portal_requisition',
        'dsl_sl_core_requisition_hall',
    ],
    'data': [
        'views/portal_templates_requisition_hall.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
