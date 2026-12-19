# -*- coding: utf-8 -*-
"""
A profile linked to a User Role: the role's Access Rights tab is the one
source of the groups. What the Sub Access tab grants an app is read from and
written to the role's groups, never to hidden groups of the profile, so both
tabs always show the same thing.
"""
from odoo import _, models
from odoo.exceptions import UserError


class OmAccessProfile(models.Model):
    _inherit = "om.access.profile"

    def _dsl_role(self):
        """ The User Role this profile belongs to, if any (in the user's env). """
        self.ensure_one()
        if not self.id:
            return self.env["security.role"]
        role = self.env["security.role"].sudo().with_context(active_test=False).search(
            [("access_profile_id", "=", self.id)], limit=1)
        return self.env["security.role"].browse(role.ids)

    def _om_app_grants(self, menu):
        result = super()._om_app_grants(menu)
        if len(self) != 1:
            return result
        role = self._dsl_role()
        if not role:
            return result
        role_groups = role.sudo().group_ids
        for level in result:
            ids = [group["id"] for group in level["groups"]]
            given = [gid for gid in ids if gid in role_groups.ids]
            # the highest level the role gives (groups come lowest first)
            level["granted"] = given[-1] if given else False
        return result

    def om_menu_panel(self, menu_id):
        data = super().om_menu_panel(menu_id)
        data["role"] = bool(self._dsl_role())
        return data

    def _om_set_grant(self, menu, model_name, change):
        role = self._dsl_role()
        if not role:
            return super()._om_set_grant(menu, model_name, change)
        privilege = self.env["ir.module.category"].sudo().browse(change.get("privilege_id")).exists()
        if not privilege:
            raise UserError(_("Unknown access level."))
        of_privilege = self.env["res.groups"].sudo().search([("category_id", "=", privilege.id)])
        commands = [(3, group.id) for group in role.sudo().group_ids & of_privilege]
        if change.get("group_id"):
            group = of_privilege.filtered(lambda group: group.id == change["group_id"])
            if not group:
                raise UserError(_("This group does not open this app."))
            commands.append((4, group.id))
        if commands:
            # the same write as the Access Rights tab: the role's users follow
            role.write({"group_ids": commands})
