# -*- coding: utf-8 -*-
{
    "name": "Access Control",
    "version": "18.0.1.0.6",
    "category": "Extra Tools",
    "author": "Daffodil Software Limited",
    "contributors": [
        "Meraj Serker <https://github.com/MerajAlif>",
    ],
    "website": "https://www.daffodil-bd.com",
    "license": "LGPL-3",
    "application": True,
    "installable": True,
    "auto_install": False,
    "depends": [
        "base",
        "base_setup",
        "mail",
        "hr",
        "hr_contract",
        "hr_payroll_community",
        "om_access_manager",
        "om_user_audit",
    ],
    "data": [
        "security/security_groups.xml",
        "security/ir.model.access.csv",
        "views/dashboard_views.xml",
        "views/employee_onboarding_views.xml",
        "views/role_assignment_views.xml",
        "views/settings_menu_views.xml",
        "views/top_menu_views.xml",
        "views/security_role_views.xml",
        "views/res_users_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dsl_security_user_roles/static/src/css/dashboard.css",
            "dsl_security_user_roles/static/src/js/display_only_radio.js",
        ],
    },
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
}
