{
    "name": "DSL Bank API",
    "version": "18.0.1.0.0",
    "summary": "Authenticated student invoice lookup and invoice payment API",
    "category": "Accounting/Accounting",
    "author": "DSL",
    "contributors": [
        "Rasel Ali",
        "Ibrahim Khalil",
        "Meraj Serker <https://github.com/MerajAlif>",
    ],
    "license": "LGPL-3",
    "depends": ["account", "account_payment", "dsl_student", "dsl_hall_core", "dsl_integration_hub"],
    "data": [
        "security/ir.model.access.csv",
        "data/dsl_api_connector_data.xml",
        "views/dsl_api_connector_views.xml",
    ],
    "installable": True,
    "application": False,
}
