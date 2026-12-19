# -*- coding: utf-8 -*-
{
    "name": "Creative Helpdesk Connector",
    "summary": "Routes Support -> Help & Support directly to /support_ticket with Creative International /contact styling",
    "description": """
Creative Helpdesk Support Connector
===================================
Connects Creative International Student Hall Website with daffodil_helpdesk_support_extension_online.

Features:
---------
* Routes Support -> Help & Support navigation links directly to /support_ticket.
* Redirects legacy /support route straight to /support_ticket.
* Redesigned /support_ticket page matching the /contact layout design system (hero, 2-column contact layout, cards, and submit form).
* Redesigned /support_ticket/thanks confirmation page in the same design system.
* Pre-populates official institutional contact details (phone, email, WhatsApp, emergency) on the support page.
    """,
    "version": "18.0.1.0.0",
    "category": "Website/Helpdesk",
    "author": "Daffodil Software Ltd.",
    "website": "https://daffodilweb.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "website",
        "dsl_creative_website",
        "daffodil_helpdesk_support_extension_online",
    ],
    "data": [
        "views/layout_templates.xml",
        "views/support_templates.xml",
    ],
    "demo": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
