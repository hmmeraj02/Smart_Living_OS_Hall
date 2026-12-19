# -*- coding: utf-8 -*-
{
    'name': 'Student Accounts',
    'summary': """This app is developed for Student Payment Collection and Control student accounts.""",
    'description': """
    Student Accounts
    ========
    Student Accounts.
    """,
    'version': '18.0.1.0.0',
    'author': 'Farhan Ahamed & Farhan Tanvir',
    'company': 'Daffodil International University (DIU)',
    'website': 'http://pd.daffodilvarsity.edu.bd/',
    'category': 'Accounts',
    'sequence': 1,
    'depends': [
        'base',
        'web',
        'account',
        'dsl_student',
        'dsl_hall_core',
    ],
    'data': [
        ## Data
        'data/ir_sequence.xml',
        'data/opd_student_accounts_dashboard_data.xml',

        # Security
        'security/daffodil_student_accounts_security.xml',
        'security/ir.model.access.csv',

        ## Report
        'reports/report_paper_format.xml',
        'reports/report_opd_student_ledger.xml',
        'reports/report_opd_registration_clearance.xml',
        'reports/report_opd_mid_clearance.xml',
        'reports/report_opd_final_clearance.xml',

        ## Wizard
        'wizards/opd_student_give_clearance_wizard_view.xml',
        'wizards/opd_student_give_clearance_new_wizard_view.xml',
        'wizards/opd_payment_collection_wizard_view.xml',
        'wizards/opd_student_ledger_wizard_view.xml',
        'wizards/opd_payment_head_payable_wizard_view.xml',
        'wizards/opd_payment_head_receivable_wizard_view.xml',
        'wizards/opd_student_collection_check_wizard_view.xml',

        ## View
        'views/student_accounts_dashboard_view.xml',
        'views/web_assets.xml',
        'views/opd_payment_gateway_view.xml',
        'views/op_academic_payment_head_view.xml',
        'views/dsl_payment_journal_view.xml',
        'views/opd_payment_journal_concern_view.xml',
        'views/opd_payment_collection_access_view.xml',
        # 'views/opd_payment_collection_details_view.xml',
        'views/opd_payment_collection_view.xml',
        'views/opd_other_payment_head_payable_receivable_view.xml',
        'views/opd_student_clearance_view.xml',
        'views/menus.xml',

    ],
    'assets': {
        'web.assets_backend': [
            'daffodil_student_accounts/static/src/js/student_accounts_script.js',
            'daffodil_student_accounts/static/src/xml/*.xml',
        ],
    },
    'demo': [],
    'external_dependencies': {
        'python': [
            'werkzeug',
        ],
    },
    'icon': '/daffodil_student_accounts/static/description/icon.png',
    'images': [
        'static/description/banner.png',
    ],
    # Legacy student accounting expects academic fields removed from dsl.student.
    # Hall collections are handled by dsl_smart_billing instead.
    'installable': False,
    'auto_install': False,
    'application': False,
    'price': 0,
    'currency': 'EUR',
    'license': 'OPL-1',
    'contributors': [
        'Jeshad Khan <https://github.com/jeshadkhan>',
    ],
}
