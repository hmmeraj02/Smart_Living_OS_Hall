# -*- coding: utf-8 -*-
{
    "name": "One Card Payments",
    "version": "18.0.1.1.0",
    "author": "Farhan Tanvir",
    "website": "http://farhantanvir.com",
    "category": "eCommerce",
    "description": "1Card redirect payments with server-side verification and Integration Hub controls.",
    "license": "LGPL-3",
    "depends": ["payment", "account_payment", "dsl_integration_hub"],
    "data": [
        "views/payment_views.xml",
        "data/payment_provider_data.xml",
        "data/dsl_api_connector_data.xml",
        "data/setup_data.xml",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
}
