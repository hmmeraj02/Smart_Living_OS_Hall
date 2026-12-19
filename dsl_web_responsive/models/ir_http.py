# Copyright 2023 Taras Shabaranskyi
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        session = super().session_info()
        user = self.env.user
        return {
            **session,
            "apps_menu": {
                "search_type": user.apps_menu_search_type,
                "theme": user.apps_menu_theme,
                "navbar_color": user.apps_menu_navbar_color or "#ffffff",
                "text_color": user.apps_menu_text_color or "#4f4f4f",
                "app_bg_color": user.apps_menu_app_bg_color or "#ffffff",
                "bg_image_url": f"/web/image/res.users/{user.id}/apps_menu_bg_image" if user.apps_menu_bg_image else False,
            },
        }
