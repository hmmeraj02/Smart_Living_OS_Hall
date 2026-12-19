# -*- coding: utf-8 -*-
{
    'name': 'Project Extension',
    'summary': """Project Extension with Teams, Stage Groups and Project Request Workflow""",
    'description': """
Project Extension
=================
- Project Request and Multi-level Approval workflow before project creation.
- Advance Team Management (Leader, Manager, Members, Hierarchy).
- Project Categories & Stage Groups configuration.
- Task categorization and timesheet integration.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan, Daffodil Software Limited',
    'company': 'Daffodil Software Limited',
    'website': 'https://daffodil-bd.com',
    'category': 'Project',
    'sequence': 1,
    'depends': [
        'base',
        'project',
        'hr',
        'hr_timesheet',
        'dsl_task_timesheet',
    ],
    'data': [
        # Security
        'security/project_security.xml',
        'security/ir.model.access.csv',

        # Data
        'data/ir_sequence.xml',
        'data/project_stage_group_data.xml',

        # Wizards
        'wizards/project_request_approvel_wizard.xml',

        # Views
        'views/wk_team_views.xml',
        'views/project_stage_group_views.xml',
        'views/project_request_view.xml',
        'views/project_project_views.xml',
        'views/project_task_view.xml',
        'views/project_task_checklist_views.xml',
        'views/menus.xml',
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'icon': "/daffodil_project_extension/static/description/icon.png",
    'images': ["/static/description/banner.png"],
    'license': 'LGPL-3',
}
