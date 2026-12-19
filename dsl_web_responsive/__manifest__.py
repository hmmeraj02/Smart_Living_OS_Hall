# Copyright 2016-2017 LasLabs Inc.
# Copyright 2017-2018 Tecnativa - Jairo Llopis
# Copyright 2018-2019 Tecnativa - Alexandre Díaz
# Copyright 2021 ITerra - Sergey Shebanin
# Copyright 2023 Onestein - Anjeel Haria
# Copyright 2023 Taras Shabaranskyi
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

{
    "name": "DSL Web Responsive",
    "summary": "Responsive web client, customized for DSL",
    "version": "18.0.1.0.11",
    "category": "Website",
    "website": "https://github.com/OCA/web",
    "author": "LasLabs, Tecnativa, ITerra, Onestein, "
    "Odoo Community Association (OCA)",
    "license": "LGPL-3",
    "installable": True,
    "depends": ["web", "web_tour", "mail"],
    "development_status": "Production/Stable",
    "maintainers": ["Tardo", "SplashS"],
    "excludes": ["web_enterprise"],
    "data": [
        "views/res_users_views.xml",
    ],
    "assets": {
        "web._assets_primary_variables": {
            "/dsl_web_responsive/static/src/legacy/scss/form_variable.scss",
            "/dsl_web_responsive/static/src/legacy/scss/primary_variable.scss",
        },
        "web.assets_backend": [
            "dsl_web_responsive/static/src/lib/fuse/fuse.basic.min.js",
            "/dsl_web_responsive/static/src/legacy/scss/dsl_web_responsive.scss",
            "/dsl_web_responsive/static/src/legacy/scss/big_boxes.scss",
            "/dsl_web_responsive/static/src/legacy/scss/list_sticky_header.scss",
            "/dsl_web_responsive/static/src/legacy/js/dsl_web_responsive.esm.js",
            "/dsl_web_responsive/static/src/legacy/xml/form_buttons.xml",
            "/dsl_web_responsive/static/src/legacy/xml/custom_favorite_item.xml",
            "/dsl_web_responsive/static/src/components/apps_menu_tools.esm.js",
            "/dsl_web_responsive/static/src/components/apps_menu/*",
            "/dsl_web_responsive/static/src/components/apps_menu_item/*",
            "/dsl_web_responsive/static/src/components/menu_canonical_searchbar/*",
            "/dsl_web_responsive/static/src/components/menu_odoo_searchbar/*",
            "/dsl_web_responsive/static/src/components/menu_fuse_searchbar/*",
            "/dsl_web_responsive/static/src/components/menu_searchbar/*",
            "/dsl_web_responsive/static/src/components/hotkey/*",
            "/dsl_web_responsive/static/src/components/file_viewer/*",
            "/dsl_web_responsive/static/src/components/chatter/*",
            "/dsl_web_responsive/static/src/components/control_panel/*",
            "/dsl_web_responsive/static/src/components/command_palette/*",
            "/dsl_web_responsive/static/src/views/form/*",
        ],
        "web.assets_clickbot": [
            "/dsl_web_responsive/static/src/clickbot/clickbot.esm.js",
        ],
        "web.qunit_suite_tests": [
            "/dsl_web_responsive/static/tests/apps_menu_tests.esm.js",
            "/dsl_web_responsive/static/tests/apps_menu_search_tests.esm.js",
        ],
    },
    "sequence": 1,
}
