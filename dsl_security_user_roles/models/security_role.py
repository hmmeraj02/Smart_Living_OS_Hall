# -*- coding: utf-8 -*-

from itertools import chain, repeat
from collections import defaultdict

from odoo import _, api, models, fields

from odoo.addons.base.models.res_users import name_boolean_group, name_selection_groups, is_boolean_group, \
     is_selection_groups, is_reified_group, get_boolean_group, get_selection_groups, parse_m2m
from odoo.tools import partition
from odoo.tools.sql import column_exists, table_exists


class security_role(models.Model):
    """
    The model to keep security rights combined in a role
    """
    _name = "security.role"
    _description = "User Role"

    def _default_group_ids(self):
        """
        Default method for group_ids: taken from default user
        """
        default_user = self.env.ref('base.default_user', raise_if_not_found=False)
        return default_user.sudo().groups_id if default_user else []

    name = fields.Char(string="Name", required=True)
    group_ids = fields.Many2many(
        "res.groups",
        "res_groups_security_role_rel_table",
        "res_group_id",
        "security_role_id",
        string="Security groups",
        default=_default_group_ids,
    )
    user_ids = fields.Many2many(
        "res.users",
        "security_role_res_users_rel_table",
        "res_users_id",
        "security_role_id",
        string="Users",
    )
    menu_ids = fields.Many2many(
        "ir.ui.menu",
        "security_role_ir_ui_menu_rel",
        "security_role_id",
        "menu_id",
        string="Hide Apps",
    )
    active = fields.Boolean(string="Active", default=True)
    color = fields.Integer(string="Color index", default=10)
    # Display only, never stored: what the Access Rights tab shows. "Given"
    # hides the applications and rights the role does not give (they stay on
    # the form, hidden, so nothing is lost on save). A new role opens on "All".
    rights_display = fields.Selection(
        [("given", "Given"), ("all", "All")],
        string="Show",
        compute="_compute_rights_display",
        inverse="_inverse_rights_display",
        readonly=False,
    )

    def _compute_rights_display(self):
        for role in self:
            role.rights_display = "given" if role._origin.id else "all"

    def _inverse_rights_display(self):
        """ Display only: nothing to save. """

    access_profile_id = fields.Many2one(
        "om.access.profile",
        string="Access Profile",
        ondelete="restrict",
        copy=False,
    )
    hidden_menu_ids = fields.Many2many(
        related="access_profile_id.hidden_menu_ids",
        readonly=False,
        string="Hidden Menus",
    )
    granted_group_ids = fields.Many2many(
        related="access_profile_id.granted_group_ids",
        readonly=False,
        string="Granted Groups",
    )
    model_ids = fields.One2many(
        related="access_profile_id.model_ids",
        readonly=False,
        string="Models",
    )
    menu_rule_ids = fields.One2many(
        related="access_profile_id.menu_rule_ids",
        readonly=False,
        string="Rights set on menus",
    )

    def _get_or_create_access_profile(self):
        """ Ensure a corresponding om.access.profile exists and is linked. """
        self.ensure_one()
        if not self.id or isinstance(self.id, models.NewId):
            return False
        if self.sudo().access_profile_id:
            return self.sudo().access_profile_id
        Profile = self.env["om.access.profile"].sudo()
        claimed = self.env["security.role"].sudo().search([("access_profile_id", "!=", False)]).mapped("access_profile_id").ids
        profile = Profile.search([("name", "=", self.name), ("id", "not in", claimed)], limit=1)
        if not profile:
            profile = Profile.create({
                "name": self.name,
                "active": self.active,
                "user_ids": [(6, 0, self.user_ids.ids)],
            })
        else:
            if self.user_ids:
                profile.write({"user_ids": [(6, 0, self.user_ids.ids)]})
        super(security_role, self.sudo()).write({"access_profile_id": profile.id})
        return profile

    def action_load_models(self):
        self.ensure_one()
        profile = self._get_or_create_access_profile()
        return {
            "type": "ir.actions.act_window",
            "name": _("Load Models"),
            "res_model": "om.access.load.models",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "om.access.profile",
                "active_id": profile.id,
                "default_profile_id": profile.id,
                "security_role_id": self.id,
            },
        }

    def action_open_access_profile(self):
        self.ensure_one()
        profile = self._get_or_create_access_profile()
        return {
            "type": "ir.actions.act_window",
            "name": _("Access Profile: %s", profile.name),
            "res_model": "om.access.profile",
            "res_id": profile.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_restrict_app(self):
        self.ensure_one()
        profile = self._get_or_create_access_profile()
        return {
            "type": "ir.actions.act_window",
            "name": _("Restrict an App"),
            "res_model": "om.access.app.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "om.access.profile",
                "active_id": profile.id,
                "default_profile_id": profile.id,
                "security_role_id": self.id,
            },
        }

    @api.model
    def get_views(self, views, options=None):
        form_view = self.sudo().env.ref("dsl_security_user_roles.security_role_view_form", raise_if_not_found=False)
        if form_view and 'name="rights_display" widget="radio"' in (form_view.arch_db or ""):
            form_view.write({
                "arch_db": form_view.arch_db.replace(
                    'name="rights_display" widget="radio"',
                    'name="rights_display" widget="dsl_display_radio"',
                )
            })
        view = self.sudo().env.ref("dsl_security_user_roles.security_groups_view", raise_if_not_found=False)
        if view and "2COL_GIVEN_V1" not in (view.arch or ""):
            self.env["res.groups"].sudo()._update_security_role_view()
        return super().get_views(views, options=options)

    @api.model
    def _register_hook(self):
        super()._register_hook()
        if not table_exists(self.env.cr, "om_access_profile") or not column_exists(self.env.cr, "security_role", "access_profile_id"):
            return
        try:
            self.env["res.groups"]._update_security_role_view()
        except Exception:
            pass
        roles = self.with_context(active_test=False).search([("access_profile_id", "=", False)])
        if roles:
            Profile = self.env["om.access.profile"].sudo()
            claimed = self.sudo().with_context(active_test=False).search([("access_profile_id", "!=", False)]).mapped("access_profile_id").ids
            for role in roles:
                if not role.name:
                    continue
                profile = Profile.search([("name", "=", role.name), ("id", "not in", claimed)], limit=1)
                if not profile:
                    profile = Profile.create({
                        "name": role.name,
                        "active": role.active,
                        "user_ids": [(6, 0, role.user_ids.ids)],
                    })
                else:
                    if role.user_ids:
                        profile.write({"user_ids": [(6, 0, role.user_ids.ids)]})
                claimed.append(profile.id)
                super(security_role, role.sudo()).write({"access_profile_id": profile.id})

    @api.model_create_multi
    def create(self, vals_list):
        """
        Re-write to process dummy groups fields and link access profile
        """
        new_vals_list = []
        Profile = self.env["om.access.profile"].sudo()
        claimed = self.env["security.role"].sudo().search([("access_profile_id", "!=", False)]).mapped("access_profile_id").ids
        for values in vals_list:
            clean_vals = self._remove_reified_groups(values)
            if not clean_vals.get("access_profile_id") and clean_vals.get("name"):
                name = clean_vals["name"]
                profile = Profile.search([("name", "=", name), ("id", "not in", claimed)], limit=1)
                if not profile:
                    profile = Profile.create({
                        "name": name,
                        "active": clean_vals.get("active", True),
                    })
                claimed.append(profile.id)
                clean_vals["access_profile_id"] = profile.id
            new_vals_list.append(clean_vals)
        roles = super(security_role, self).create(new_vals_list)
        for role in roles:
            role_sudo = role.sudo()
            if not role_sudo.access_profile_id:
                role._get_or_create_access_profile()
            if role.user_ids and role_sudo.access_profile_id:
                role_sudo.access_profile_id.write({
                    "user_ids": [(6, 0, role.user_ids.ids)]
                })
        roles.user_ids.with_context(empty_rights_possible=True)._inverse_security_role_ids()
        return roles

    def write(self, vals):
        """
        Re-write to process dummy groups fields and sync access profile
        """
        def update_users():
            if force_roles_update or vals.get("user_ids") is not None or vals.get("active") is not None \
                    or vals.get("group_ids") is not None or vals.get("menu_ids") is not None:
                all_user_ids = old_user_ids | self.mapped("user_ids")
                all_user_ids.with_context(empty_rights_possible=True)._inverse_security_role_ids()            
        force_roles_update = self._context.get("force_roles_update")
        vals = self._remove_reified_groups(vals)
        old_user_ids = self.mapped("user_ids")
        res = super(security_role, self).write(vals)
        for role in self:
            role_sudo = role.sudo()
            if not role_sudo.access_profile_id:
                role._get_or_create_access_profile()
            profile = role_sudo.access_profile_id
            if profile:
                profile_vals = {}
                if "name" in vals and profile.name != vals["name"]:
                    profile_vals["name"] = vals["name"]
                if "active" in vals and profile.active != vals["active"]:
                    profile_vals["active"] = vals["active"]
                if "user_ids" in vals:
                    profile_vals["user_ids"] = [(6, 0, role.user_ids.ids)]
                if profile_vals:
                    profile.write(profile_vals)
        update_users()
        return res

    @api.model
    def new(self, values={}, origin=None, ref=None):
        """
        Re-write to process dummy groups fields
        
        Methods:
         * _remove_reified_groups
         * _inverse_security_role_ids of res.users
        """
        values = self._remove_reified_groups(values)
        role = super().new(values=values, origin=origin, ref=ref)
        return role
    
    def copy(self, default=None):
        default = dict(default or {})
        new_role = super().copy(default)
        src_profile = self.sudo().access_profile_id
        dst_profile = new_role.sudo().access_profile_id
        if src_profile and dst_profile:
            for rule in src_profile.model_ids:
                rule.sudo().copy({"profile_id": dst_profile.id})
            for menu_rule in src_profile.menu_rule_ids:
                menu_rule.sudo().copy({"profile_id": dst_profile.id})
        return new_role

    def unlink(self):
        """
        Re-write to trigger roles re-calculations and clean up linked profiles
        """
        profiles = self.sudo().mapped("access_profile_id")
        all_user_ids = self.mapped("user_ids")
        res = super(security_role, self).unlink()
        all_user_ids.with_context(empty_rights_possible=True)._inverse_security_role_ids()
        if profiles:
            profiles.sudo().unlink()
        return res

    def read(self, fields=None, load="_classic_read"):
        """
        Re-write to process dummy groups fields
         1. determine required group fields
         2. read regular fields and add group_ids if necessary
         3. add reified group fields

        Methods:
         * fields_get
         * is_reified_group
         * super of read
         * _add_reified_groups
        """
        # 1
        fields1 = fields or list(self.fields_get())
        group_fields, other_fields = partition(is_reified_group, fields1)
        # 2
        drop_group_ids = False
        if group_fields and fields:
            if "group_ids" not in other_fields:
                other_fields.append("group_ids")
                drop_group_ids = True
        else:
            other_fields = fields
        res = super(security_role, self).read(other_fields, load=load)
        # 3
        if group_fields:
            for values in res:
                self._add_reified_groups(group_fields, values)
                if drop_group_ids:
                    values.pop("group_ids", None)
        return res

    @api.model
    def default_get(self, fields):
        """
        Re-write

        Methods:
         * is_reified_group
         * super of default_get
         * _add_reified_groups
        """
        group_fields, fields = partition(is_reified_group, fields)
        fields1 = (fields + ["group_ids"]) if group_fields else fields
        values = super(security_role, self).default_get(fields1)
        self._add_reified_groups(group_fields, values)
        return values

    def _determine_fields_to_fetch(self, field_names, ignore_when_in_cache=False):
        valid_fields = partition(is_reified_group, field_names)[1]
        return super()._determine_fields_to_fetch(valid_fields, ignore_when_in_cache)

    def _read_format(self, fnames, load="_classic_read"):
        valid_fields = partition(is_reified_group, fnames)[1]
        return super()._read_format(valid_fields, load)

    def onchange(self, values, field_names, fields_spec):
        """
        Re-write

        Methods:
         * is_reified_group
         * super
         * _add_reified_groups
        """
        reified_fnames = [fname for fname in fields_spec if is_reified_group(fname)]
        if reified_fnames:
            values = {key: val for key, val in values.items() if key != "group_ids"}
            values = self._remove_reified_groups(values)

            if any(is_reified_group(fname) for fname in field_names):
                field_names = [fname for fname in field_names if not is_reified_group(fname)]
                field_names.append("group_ids")

            fields_spec = {
                field_name: field_spec
                for field_name, field_spec in fields_spec.items()
                if not is_reified_group(field_name)
            }
            fields_spec["group_ids"] = {}

        result = super().onchange(values, field_names, fields_spec)

        if reified_fnames and "group_ids" in result.get("value", {}):
            self._add_reified_groups(reified_fnames, result["value"])
            result["value"].pop("group_ids", None)

        return result

    def _remove_reified_groups(self, values):
        """
        The method to return values without reified group fields

        Args:
         * values - dict of values

        Methods:
         * is_boolean_group
         * get_boolean_group
         * is_selection_groups
         * get_selection_groups

        Returns:
         * dict of updated values
        """
        add, rem = [], []
        values1 = {}
        for key, val in values.items():
            if is_boolean_group(key):
                (add if val else rem).append(get_boolean_group(key))
            elif is_selection_groups(key):
                rem += get_selection_groups(key)
                if val:
                    add.append(val)
            else:
                values1[key] = val
        if "group_ids" not in values and (add or rem):
            values1["group_ids"] = list(chain(
                zip(repeat(3), rem),
                zip(repeat(4), add)
            ))
        return values1

    def _add_reified_groups(self, fields, values):
        """
        The method to add reified group fields to values

        Args:
         * fields
         * values

        Methods:
         * parse_m2m
         * is_boolean_group
         * get_boolean_group
         * get_selection_groups
        """
        gids = set(parse_m2m(values.get("group_ids") or []))
        for f in fields:
            if is_boolean_group(f):
                values[f] = get_boolean_group(f) in gids
            elif is_selection_groups(f):
                sel_groups = self.env["res.groups"].sudo().browse(get_selection_groups(f))
                sel_order = {g: len(g.trans_implied_ids & sel_groups) for g in sel_groups}
                sel_groups = sel_groups.sorted(key=sel_order.get)
                selected = [gid for gid in sel_groups.ids if gid in gids]
                if self.env.ref("base.group_user").id in selected:
                    values[f] = self.env.ref("base.group_user").id
                else:
                    values[f] = selected and selected[-1] or False

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        """
        Re-write to get dummy group fields

        Method:
         * super of fields_get
         * get_groups_by_application
         * name_selection_groups
         * name_boolean_group
        """
        res = super(security_role, self).fields_get(allfields, attributes=attributes)
        Group = self.env["res.groups"].sudo()
        for app, kind, gs, category_name in Group.get_groups_by_application():
            if kind == "selection":
                selection_vals = [(False, "")]
                if app.xml_id == "base.module_category_user_type":
                    selection_vals = []
                field_name = name_selection_groups(gs.ids)
                if allfields and field_name not in allfields:
                    continue
                # selection group field
                tips = ["%s: %s" % (g.name, g.comment) for g in gs if g.comment]
                res[field_name] = {
                    "type": "selection",
                    "string": app.name or _("Other"),
                    "selection": selection_vals + [(g.id, g.name) for g in gs],
                    "help": "\n".join(tips),
                    "exportable": False,
                    "selectable": False,
                }
            else:
                # boolean group fields
                for g in gs:
                    field_name = name_boolean_group(g.id)
                    if allfields and field_name not in allfields:
                        continue
                    res[field_name] = {
                        "type": "boolean",
                        "string": g.name,
                        "help": g.comment,
                        "exportable": False,
                        "selectable": False,
                    }
        return res

    def action_create_user(self):
        """
        The method to open a user form view with pre-filled groups

        Returns:
         * ir.actions.window

        Extra info:
         * Expected singletom
        """
        action = self.env["ir.actions.actions"]._for_xml_id("dsl_security_user_roles.action_res_users_only_form")
        action["context"] = {
            "default_groups_id": [(6, 0, self.group_ids.ids)],
            "default_security_role_ids": [(6, 0, self.ids)],
            "form_view_ref": "base.view_users_form",
        }
        return action

    # @api.model
    # def action_block_or_activate_users(self):
    #     """
    #     The method to find all rules that migth potentially influence role users and force required action
    #     Primarily designed for the cron job

    #     Methods:
    #      * _get_all_active_periods of security.role.rule.period
    #      * _refresh_blocking
    #     """
    #     period_ids = self.env["security.role.rule.period"]._get_all_active_periods()
    #     role_ids = self.env["security.role"].search([])
    #     for role in role_ids:
    #         role._refresh_blocking(period_ids)

    # def action_refresh_blockings(self):
    #     """
    #     The method to acticate/block users based on the advanced rules
        
    #     Methods:
    #      * _get_all_active_periods of security.role.rule.period
    #      * _refresh_blocking

    #     Extra info:
    #      * Expected singleton
    #     """
    #     period_ids = self.env["security.role.rule.period"]._get_all_active_periods(self)
    #     self._refresh_blocking(period_ids)

    # def _refresh_blocking(self, period_ids):
        # """
        # The method to check this role blocking/activation rules and amend users correspondinly

        # Args:
        #  * period_ids - security.role.rule.period recordset (so, period which requires the action)

        # Extra info:
        #  * Expected singleton
        # """
        # user_commands = []
        # for rule in self.rule_ids:
        #     rule_user_id = rule.user_id
        #     user_active = rule_user_id in self.user_ids
        #     rule_active = rule.period_ids & period_ids and True or False
        #     if rule.rule_type == "activate":
        #         if rule_active:
        #             # found at least a single rule to activate > a user should be activated
        #             if not user_active:
        #                 # otherwise the user should be activated, but he is already
        #                 user_commands.append((4, rule_user_id.id))
        #         else:
        #             # no rule to activate > a user should be blocked
        #             if user_active:
        #                 # otherwise the user should be blocked, but he is already
        #                 user_commands.append((3, rule_user_id.id))
        #     else:
        #         if rule_active:
        #             # found at least a single rule to block > a user should be blocked
        #             if user_active:
        #                 # otherwise the user should be blocked, but he is already
        #                 user_commands.append((3, rule_user_id.id))
        #         else:
        #             # no rule to block > a user should be active
        #             if not user_active:
        #                 # otherwise the user should be activated, but he is already
        #                 user_commands.append((4, rule_user_id.id))                              

        # if user_commands:
        #     self.write({"user_ids": user_commands})


class OmAccessLoadModels(models.TransientModel):
    _inherit = "om.access.load.models"

    def action_load(self):
        res = super().action_load()
        role_id = self.env.context.get("security_role_id")
        if role_id and isinstance(res, dict) and res.get("res_model") == "om.access.profile":
            res["res_model"] = "security.role"
            res["res_id"] = role_id
            res["name"] = _("User Role")
        return res

