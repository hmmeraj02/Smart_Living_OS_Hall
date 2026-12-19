# -*- coding: utf-8 -*-
###################################################################################
#    A part of Open HRMS Project <https://www.openhrms.com>
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    This program is free software: you can modify
#    it under the terms of the GNU Affero General Public License (AGPL) as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
###################################################################################
{
    'name': "ESS dashboard",
    'version': '18.0.1.0.0',
    'summary': """Employee Self Service dashboard""",
    'description': """Employee Self Service dashboard""",
    'category': 'Human Resources',
    'author': 'Daffodil Software Limited(DSL)',
    'company': 'Daffodil Software Limited(DSL)',
    'maintainer': 'Daffodil Software Limited(DSL)',
    'website': "https://daffodilsoft.com/",
    # NOTE: 'hr_reward_warning' removed per instruction - confirmed unused
    #       anywhere in this module's code (manifest-only reference in v13).
    # NOTE: manual attendance-regularization feature now backed by
    #       'attendance_regularization' (Open HRMS Attendance Regularization,
    #       provides attendance.regular / reg.categories) - confirmed and
    #       wired in below.
    'depends': [
        'hr', 'hr_holidays', 'hr_timesheet', 'hr_payroll_community',
        'hr_attendance', 'hr_timesheet_attendance',
        'hr_resignation', 'dsl_general_requisition',
        'attendance_regularization', 'dsl_hr_holidays_approval',
        'website_slides',
    ],
    'external_dependencies': {
        'python': ['pandas'],
    },
    'data': [
        'security/ir.model.access.csv',
        'report/broadfactor.xml',
        'views/dashboard_views.xml',
    ],
    # 'qweb' manifest key removed (Odoo >=17). Templates are declared as
    # plain XML files inside the relevant asset bundle below.
    # Frontend is now a genuine OWL 2 component (static/src/js/hrms_dashboard.js,
    # registered via registry.category("actions")) with an OWL template
    # (static/src/xml/hrms_dashboard.xml, t-name="hrms_dashboard.HrDashboard").
    # See the large comment block at the top of hrms_dashboard.js for the
    # full list of what changed and what still needs QA on a live v18 box.
    'assets': {
        'web.assets_backend': [
            'hrms_dashboard/static/src/css/hrms_dashboard.css',
            'hrms_dashboard/static/src/js/hrms_dashboard.js',
            'hrms_dashboard/static/src/xml/hrms_dashboard.xml',
        ],
    },
    'images': ["static/description/banner.gif"],
    'license': "AGPL-3",
    'installable': True,
    'application': True,
    'contributors': [
        'Meraj Serker <https://github.com/MerajAlif>',
    ],
}
