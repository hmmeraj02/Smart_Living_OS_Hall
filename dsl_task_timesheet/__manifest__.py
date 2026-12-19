# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Task TimeSheet',
    'summary': """Task Timesheet Integration using common analytic account""",
    'description': """
        Task Timesheet Integration using common analytic account.
        Developed by Mamun
    """,
    'version': '18.0.1.0.0',
    'author': 'Abdullah Al Mamun',
    'company': 'Daffodil Software Ltd.',
    'category': 'Project',
    'sequence': 7,
    'depends': ['base', 'project', 'analytic', 'hr_timesheet'],
    'data': [
        'data/default_project.xml',
        'views/project_task_views.xml',
        'views/general_project_task_views.xml',
        'reports/timesheet_reports_views.xml',
        'views/employee_project_task_timesheets.xml'
    ],
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': True,
    'license': 'LGPL-3',
}
