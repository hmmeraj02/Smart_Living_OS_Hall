{
    "name": "Concern Dashboard",
    "version": "1.0.1",
    "category": "Dashboard",
    "depends": ["web", "account"],
    "data": [
        "security/ir.model.access.csv",
        "views/daff_dashboard_action.xml",
        "views/daff_concern_data_view.xml",
        "views/res_config_settings_view.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "daff_concern_dashboard/static/src/css/daff_dashboard.css",
            "daff_concern_dashboard/static/src/js/daff_dashboard.js",
            "daff_concern_dashboard/static/src/xml/daff_dashboard_template.xml",
        ],
    },
    "installable": True,
    "auto_install": False,
}
