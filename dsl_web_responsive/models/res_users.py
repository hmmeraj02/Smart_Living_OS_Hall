# Copyright 2023 Taras Shabaranskyi
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    apps_menu_search_type = fields.Selection(
        [
            ("canonical", "Canonical"),
            ("fuse", "Fuse"),
            ("command_palette", "Command Palette"),
        ],
        default="canonical",
        required=True,
    )
    apps_menu_theme = fields.Selection(
        [
            ("milk", "Milk"),
            ("community", "Community"),
        ],
        default="milk",
        required=True,
    )
    apps_menu_navbar_color = fields.Char(string="Navbar Color", default="#ffffff")
    apps_menu_text_color = fields.Char(string="Navbar Text Color", default="#4f4f4f")
    apps_menu_app_bg_color = fields.Char(string="Apps Menu Background Color", default="#ffffff")
    apps_menu_bg_image = fields.Image(string="Background Image", max_width=1920, max_height=1080)
    is_redirect_home = fields.Boolean(
        string="Redirect to Home",
        help="Redirect to dashboard after signing in",
        compute="_compute_redirect_home",
        store=True,
        readonly=False,
    )

    @api.depends("action_id")
    def _compute_redirect_home(self):
        """
        Set is_redirect_home to False
        when action_id has a value.
        :return:
        """
        self.filtered("action_id").is_redirect_home = False

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["apps_menu_navbar_color", "apps_menu_text_color", "apps_menu_app_bg_color", "apps_menu_bg_image", "apps_menu_theme", "apps_menu_search_type"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ["apps_menu_navbar_color", "apps_menu_text_color", "apps_menu_app_bg_color", "apps_menu_bg_image", "apps_menu_theme", "apps_menu_search_type"]
