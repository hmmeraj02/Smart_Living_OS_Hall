# -*- coding: utf-8 -*-
from odoo import api, models

MENU_ITEM_SEPARATOR = "/"


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _get_full_name(self, level=6):
        """Return the menu name including parent menus."""
        if level <= 0:
            return "..."
        if self.parent_id:
            try:
                return self.parent_id._get_full_name(level - 1) + MENU_ITEM_SEPARATOR + (self.name or "")
            except Exception:
                return self.name or "..."
        return self.name

    @api.returns('self')
    def _filter_visible_menus(self):
        """ Filter `self` to only keep the menu items that should be visible in
            the menu hierarchy of the current user.
        """
        res = super(IrUiMenu, self)._filter_visible_menus()
        if (
            res and
            self.env.user and
            self.env.user.sh_hm_hide_menu_ids
        ):
            return res.filtered(lambda m: m.id not in self.env.user.sh_hm_hide_menu_ids.ids)
        return res
