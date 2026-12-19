# -*- coding: utf-8 -*-
{
    'name': 'Employee Extension',
    'summary': """Employee Extension""",
    'description': """
Employee Extension
==================
Additional fields and functionality for employee.
    """,
    'version': '18.0.1.0.0',
    'author': 'Jeshad Khan',
    'company': 'Daffodil Software Limited',
    'website': 'https://github.com/JeshadKhan',
    'category': 'Human Resources/Employees',
    'sequence': 1,
    'depends': [
        'base',
        'contacts',
        'hr',
        'hr_contract',
        'hr_org_chart',
        'project',
    ],
    'data': [
        ## Views
        'views/res_partner_view.xml',
        'views/hr_employee_view.xml',
        'views/hr_contract_view.xml',
        'views/project_task_view.xml',
        'views/hr_department_view.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'daffodil_employee_extension/static/src/fields/hr_org_chart.js',
        ],
    },
    'demo': [],
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'OPL-1',
    'price': 0,
    'currency': 'EUR',
}
