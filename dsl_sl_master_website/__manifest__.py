# -*- coding: utf-8 -*-
{
    "name": "SLOS Master Website",
    "version": "18.0.1.0.0",
    "summary": "SLOS public marketing website with role-based redirect on /",
    "description": """
        Replaces the / route:
          - Internal users  ? /web
          - Portal users    ? /my
          - Public visitors ? SLOS marketing homepage
        Does NOT modify /web or /my.
    """,
    "category": "Smart Living",
    "author": "DSL",
    "website": "https://www.yourcompany.com",
    "depends": ["web", "website", "dsl_sl_website"],
    "data": [
        "views/res_partner_views.xml",
        "views/templates.xml",
        "views/pages.xml",
        "views/about_template.xml",
        "views/contact_template.xml",
        "views/subpage_templates.xml",
        "views/legal_templates.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
    "license": "LGPL-3",
}
