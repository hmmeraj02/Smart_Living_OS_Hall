# -*- coding: utf-8 -*-
{
    'name': "DIU Payroll",

    'summary': """
        Diu Payroll """,

    'description': """
        Diu Payroll
    """,

    'author': "Farhan Tanvir",
    'company': "Daffodil International University",
    'website': "https://www.daffodilvarsity.edu.bd",

    'category': 'HR',
    'version': '18.0.1.0.0',
    'license': 'LGPL-3',

    # any module necessary for this one to work correctly
    'depends': ['base', 'hr_payroll_community', 'hr'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/confirm_wizard.xml',
        'views/salary_wizard.xml',
        'views/salary_bank_wizard.xml',
        'views/etin_wizard.xml',
        'views/salary_approve_wizard.xml',
        'views/salary_approve_all_wizard.xml',
        'views/diu_salary_apply_approve.xml',
        'views/diu_payslip_generate.xml',
        'views/diu_payslip_inherit.xml',
        'views/diu_payslip_employee.xml',
        'views/diu_employee_contract.xml',
        'views/forwarding_letter.xml',
        'views/diu_payroll_signature.xml',
        'views/diu_payroll_salary_report.xml',
        'views/diu_salary_sheet_templates.xml',
        'views/diu_salary_bonus_sheet_templates.xml',
        'views/diu_salary_bank_disbursement_templates.xml',
        'views/diu_salary_cash_disbursement_templates.xml',
        'views/diu_salary_cheque_disbursement_templates.xml',
        'views/hr_employee_views.xml',
        'reports/forwarding_letter_report.xml',
        'views/templates.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': True,
}
