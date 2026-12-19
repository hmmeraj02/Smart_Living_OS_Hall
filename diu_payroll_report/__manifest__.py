# -*- coding: utf-8 -*-
{
    'name': "DIU Payroll Report",

    'summary': """
        DIU Payroll Report""",

    'description': """
        DIU Payroll Report
    """,

    'author': "Farhan Tanvir",
    'company': "Daffodil International University",
    'website': "https://www.daffodilvarsity.edu.bd",

    'category': 'HR',
    'version': '18.0.1.0.0',
    'license': 'LGPL-3',

    # any module necessary for this one to work correctly
    'depends': ['base', 'hr_payroll_community', 'hr', 'diu_payroll_OLD', 'hr_payslip_monthly_report'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/advance_salary_template.xml',
        'views/clpb_template.xml',
        'views/cpl_template.xml',
        'views/group_insurance_template.xml',
        'views/benevolent_fund_template.xml',
        'views/provident_fund_template.xml',
        'views/salary_deduction_template.xml',
        'views/tax_template.xml',
        'views/transfort_template.xml',

        'reports/diu_payroll_reports.xml',

        'wizard/advance_salary/payroll_wizard.xml',
        'wizard/clpb_report/payroll_wizard.xml',
        'wizard/cpl_report/payroll_wizard.xml',
        'wizard/group_insurance/payroll_wizard.xml',
        'wizard/benevolent_fund/payroll_wizard.xml',
        'wizard/provident_fund/payroll_wizard.xml',
        'wizard/salary_deduction/payroll_wizard.xml',
        'wizard/tax_report/payroll_wizard.xml',
        'wizard/transfort_report/payroll_wizard.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}
