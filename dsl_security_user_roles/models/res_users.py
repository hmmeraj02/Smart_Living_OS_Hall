# -*- coding: utf-8 -*-
from odoo import _, models, fields
from odoo.exceptions import UserError

USER_ADMIN_SELF_WARNING = """This operation is not possible since after that your user would not have rights to change 
user access rights."""


class ResUsers(models.Model):
    _inherit = "res.users"

    sh_hm_hide_menu_ids = fields.Many2many(
        comodel_name="ir.ui.menu",
        relation="rel_sh_hm_hide_menu_ir_ui_menu",
        string="Hide Apps"
    )

    def _get_access_control_menu(self):
        return self.env.ref("dsl_security_user_roles.menu_dsl_security_root", raise_if_not_found=False)

    def _menus_hide_access_control(self, menus):
        access_control_menu = self._get_access_control_menu()
        return bool(access_control_menu and access_control_menu in menus)

    def _menu_commands_hide_access_control(self, commands):
        access_control_menu = self._get_access_control_menu()
        if not access_control_menu:
            return False
        access_control_menu_id = access_control_menu.id
        for command in commands:
            if isinstance(command, int):
                if command == access_control_menu_id:
                    return True
                continue
            if not isinstance(command, (tuple, list)) or not command:
                continue
            operation = command[0]
            if operation in (4, 1) and len(command) > 1 and command[1] == access_control_menu_id:
                return True
            if operation == 6 and len(command) > 2 and access_control_menu_id in command[2]:
                return True
        return False

    def _with_internal_user_group(self, groups):
        result = groups or self.env["res.groups"]
        for xml_id in ("base.group_user", "base.group_allow_export"):
            group = self.env.ref(xml_id, raise_if_not_found=False)
            if group:
                result |= group
        return result

    def write(self, vals):
        if (
            "sh_hm_hide_menu_ids" in vals
            and self.env.user in self
            and self._menu_commands_hide_access_control(vals["sh_hm_hide_menu_ids"])
        ):
            raise UserError(_(USER_ADMIN_SELF_WARNING))
        return super().write(vals)

    def _inverse_security_role_ids(self):
        """
        Inverse method for security_role_ids.
        Syncs access rights (groups), hidden menus, and access profiles from roles to user.
        """
        if (
            self.env.su
            or self.env.user.has_group("dsl_security_user_roles.group_access_control_hr")
            or self.env.user.has_group("dsl_security_user_roles.group_user_role_manager")
            or self.env.user.has_group("base.group_system")
        ):
            Role = self.env["security.role"].sudo()
            all_role_profiles = Role.search([("access_profile_id", "!=", False)]).mapped("access_profile_id")
            for user in self:
                user_sudo = user.sudo()
                active_roles = user_sudo.security_role_ids.filtered("active")
                standalone_profiles = user_sudo.access_profile_ids - all_role_profiles
                if active_roles:
                    # Sync access rights (groups)
                    all_groups = self._with_internal_user_group(active_roles.mapped("group_ids"))
                    # Sync hidden menus (Hide Apps)
                    all_menus = active_roles.mapped("menu_ids")
                    if self.env.user == user and self._menus_hide_access_control(all_menus):
                        raise UserError(_(USER_ADMIN_SELF_WARNING))
                    user_sudo.groups_id = [(6, 0, all_groups.ids)]
                    user_sudo.sh_hm_hide_menu_ids = [(6, 0, all_menus.ids)]
                    # Sync access profiles from roles
                    role_profiles = self.env["om.access.profile"].sudo()
                    for role in active_roles:
                        profile = role.sudo().access_profile_id or role._get_or_create_access_profile()
                        if profile:
                            role_profiles |= profile
                    user_sudo.access_profile_ids = [(6, 0, (standalone_profiles | role_profiles).ids)]
                elif self._context.get("empty_rights_possible"):
                    all_groups = self._with_internal_user_group(self.env["res.groups"])
                    user_sudo.groups_id = [(6, 0, all_groups.ids)]
                    user_sudo.sh_hm_hide_menu_ids = [(5,)]
                    user_sudo.access_profile_ids = [(6, 0, standalone_profiles.ids)]
        else:
            raise UserError(_("Sorry you are not allowed to change this role"))

    security_role_ids = fields.Many2many(
        "security.role",
        "security_role_res_users_rel_table",
        "security_role_id",
        "res_users_id",
        string="Roles",
        inverse=_inverse_security_role_ids,
    )

    def action_create_role(self):
        """
        The method to open a role form view with pre-filled groups
        """
        action = self.env["ir.actions.actions"]._for_xml_id("dsl_security_user_roles.security_role_action_form_only")
        action["context"] = {"default_group_ids": [(6, 0, self.groups_id.ids)]}
        return action

    def action_open_change_role_wizard(self):
        """
        Open the Role Assignment popup wizard for changing an existing user's role(s).
        Accessible to HR and Manager without exposing raw res.users form.
        """
        self.ensure_one()
        if not (
            self.env.user.has_group("dsl_security_user_roles.group_access_control_hr")
            or self.env.user.has_group("dsl_security_user_roles.group_user_role_manager")
            or self.env.user.has_group("base.group_system")
        ):
            raise UserError(_("Sorry, you are not allowed to change user roles."))
        role_ids = self.sudo().security_role_ids.ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Change User Role: %s") % self.name,
            "res_model": "dsl.user.role.change.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_user_id": self.id,
                "default_current_role_ids": [(6, 0, role_ids)],
                "default_new_role_ids": [(6, 0, role_ids)],
            },
        }
