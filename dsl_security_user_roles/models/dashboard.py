# -*- coding: utf-8 -*-
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.http import get_session_max_inactivity


class DslSecurityDashboard(models.TransientModel):
    _name = "dsl.security.dashboard"
    _description = "User Roles Dashboard"
    _rec_name = "name"

    name = fields.Char(string="Name", default="Dashboard", readonly=True)
    role_count = fields.Integer(string="User Roles", readonly=True)
    active_role_count = fields.Integer(string="Active Roles", readonly=True)
    inactive_role_count = fields.Integer(string="Archived Roles", readonly=True)
    internal_user_count = fields.Integer(string="Internal Users", readonly=True)
    portal_user_count = fields.Integer(string="Portal Users", readonly=True)
    archived_user_count = fields.Integer(string="Archived Users", readonly=True)
    assigned_user_count = fields.Integer(string="Users With Roles", readonly=True)
    unassigned_user_count = fields.Integer(string="Users Without Roles", readonly=True)
    hidden_menu_user_count = fields.Integer(string="Users With Hidden Menus", readonly=True)
    hidden_menu_count = fields.Integer(string="Hidden Menu Rules", readonly=True)
    active_session_count = fields.Integer(string="Active Sessions", readonly=True)
    onboarding_count = fields.Integer(string="Employee Onboardings", readonly=True)
    onboarding_pending_count = fields.Integer(string="Pending Onboardings", readonly=True)
    onboarding_draft_count = fields.Integer(string="Draft Onboardings", readonly=True)
    onboarding_overview_count = fields.Integer(string="Overview Onboardings", readonly=True)
    onboarding_validated_count = fields.Integer(string="Validated Onboardings", readonly=True)
    onboarding_filter = fields.Selection(
        [
            ("all", "All"),
            ("draft", "Draft"),
            ("overview", "Overview"),
            ("validated", "Validated"),
        ],
        string="Onboarding Filter",
        default="all",
    )
    onboarding_ids = fields.Many2many(
        "dsl.employee.onboarding",
        "dsl_security_dashboard_onboarding_rel",
        "dashboard_id",
        "onboarding_id",
        string="Recent Employee Onboardings",
        readonly=True,
    )
    role_status_chart_html = fields.Html(string="Role Status Chart", readonly=True, sanitize=False)
    user_role_chart_html = fields.Html(string="User Role Chart", readonly=True, sanitize=False)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        Role = self.env["security.role"].sudo()
        RoleAll = Role.with_context(active_test=False)
        User = self.env["res.users"].sudo()
        Device = self.env["res.device"].sudo()
        internal_domain = [("share", "=", False)]
        portal_domain = [("share", "=", True)]
        active_session_domain = self._get_active_session_domain()
        role_count = RoleAll.search_count([])
        active_role_count = RoleAll.search_count([("active", "=", True)])
        inactive_role_count = RoleAll.search_count([("active", "=", False)])
        internal_user_count = User.search_count(internal_domain)
        assigned_user_count = User.search_count(internal_domain + [("security_role_ids", "!=", False)])
        unassigned_user_count = max(internal_user_count - assigned_user_count, 0)

        Onboarding = self.env["dsl.employee.onboarding"].sudo()
        onboarding_count = Onboarding.search_count([])
        onboarding_draft_count = Onboarding.search_count([("state", "=", "draft")])
        onboarding_overview_count = Onboarding.search_count([("state", "=", "overview")])
        onboarding_validated_count = Onboarding.search_count([("state", "=", "validated")])
        onboarding_pending_count = onboarding_draft_count + onboarding_overview_count
        recent_onboardings = Onboarding.search([], order="id desc", limit=15)

        values.update({
            "role_count": role_count,
            "active_role_count": active_role_count,
            "inactive_role_count": inactive_role_count,
            "internal_user_count": internal_user_count,
            "portal_user_count": User.search_count(portal_domain),
            "archived_user_count": User.with_context(active_test=False).search_count(
                internal_domain + [("active", "=", False)]
            ),
            "assigned_user_count": assigned_user_count,
            "unassigned_user_count": unassigned_user_count,
            "hidden_menu_user_count": User.search_count(internal_domain + [("sh_hm_hide_menu_ids", "!=", False)]),
            "hidden_menu_count": len(RoleAll.search([]).mapped("menu_ids").ids),
            "active_session_count": Device.search_count(active_session_domain),
            "onboarding_count": onboarding_count,
            "onboarding_pending_count": onboarding_pending_count,
            "onboarding_draft_count": onboarding_draft_count,
            "onboarding_overview_count": onboarding_overview_count,
            "onboarding_validated_count": onboarding_validated_count,
            "onboarding_ids": [(6, 0, recent_onboardings.ids)],
            "role_status_chart_html": self._build_pie_chart_html(
                "Role Status",
                "Active",
                active_role_count,
                "Archived",
                inactive_role_count,
                "#21b573",
                "#f59e0b",
            ),
            "user_role_chart_html": self._build_pie_chart_html(
                "User Assignment",
                "With Roles",
                assigned_user_count,
                "Without Roles",
                unassigned_user_count,
                "#3b82f6",
                "#ef4444",
            ),
        })
        return values

    def _build_pie_chart_html(self, title, first_label, first_value, second_label, second_value, first_color, second_color):
        total = first_value + second_value
        first_percent = round((first_value / total) * 100, 1) if total else 0
        second_percent = round(100 - first_percent, 1) if total else 0
        chart_background = (
            f"conic-gradient({first_color} 0 {first_percent}%, {second_color} {first_percent}% 100%)"
            if total
            else "conic-gradient(#d0d5dd 0 100%)"
        )
        return Markup(f"""
            <div class="dsl_pie_chart_card">
                <div class="dsl_pie_chart_title">{title}</div>
                <div class="dsl_pie_chart_body">
                    <div class="dsl_pie_chart" style="background: {chart_background};">
                        <span>{total}</span>
                    </div>
                    <div class="dsl_pie_legend">
                        <div class="dsl_pie_legend_row">
                            <span class="dsl_pie_dot" style="background: {first_color};"></span>
                            <span>{first_label}</span>
                            <strong>{first_value} ({first_percent}%)</strong>
                        </div>
                        <div class="dsl_pie_legend_row">
                            <span class="dsl_pie_dot" style="background: {second_color};"></span>
                            <span>{second_label}</span>
                            <strong>{second_value} ({second_percent}%)</strong>
                        </div>
                    </div>
                </div>
            </div>
        """)

    def _get_active_session_domain(self):
        active_since = fields.Datetime.now() - timedelta(seconds=get_session_max_inactivity(self.env))
        return [
            ("user_id", "!=", False),
            ("last_activity", ">=", fields.Datetime.to_string(active_since)),
        ]

    def _is_access_hr(self):
        return self.env.user.has_group("dsl_security_user_roles.group_access_control_hr")

    def _is_access_manager(self):
        return self.env.user.has_group("dsl_security_user_roles.group_user_role_manager")

    def _action_by_xmlid(self, xmlid):
        return self.env["ir.actions.actions"]._for_xml_id(xmlid)

    def _apply_onboarding_filter(self, filter_state):
        self.ensure_one()
        Onboarding = self.env["dsl.employee.onboarding"].sudo()
        domain = [] if filter_state == "all" else [("state", "=", filter_state)]
        filtered_ids = Onboarding.search(domain, order="id desc", limit=15).ids
        self.sudo().write({
            "onboarding_filter": filter_state,
            "onboarding_ids": [(6, 0, filtered_ids)],
        })
        return True

    def action_open_onboarding(self):
        return self._action_by_xmlid("dsl_security_user_roles.dsl_employee_onboarding_action")

    def action_filter_onboarding_all(self):
        return self._apply_onboarding_filter("all")

    def action_open_onboarding_draft(self):
        return self._apply_onboarding_filter("draft")

    def action_open_onboarding_overview(self):
        return self._apply_onboarding_filter("overview")

    def action_open_onboarding_validated(self):
        return self._apply_onboarding_filter("validated")

    def action_new_onboarding(self):
        return {
            "type": "ir.actions.act_window",
            "name": "New Employee Onboarding",
            "res_model": "dsl.employee.onboarding",
            "view_mode": "form",
            "target": "current",
        }

    def action_open_role_assignment(self):
        if not self._is_access_hr():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.action_dsl_role_assignment")

    def action_open_roles(self):
        if not self._is_access_hr():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.security_role_action")

    def action_open_archived_roles(self):
        if not self._is_access_hr():
            return False
        action = self._action_by_xmlid("dsl_security_user_roles.security_role_action")
        action["domain"] = [("active", "=", False)]
        action["context"] = {
            "active_test": False,
        }
        return action

    def action_open_users(self):
        if not self._is_access_manager():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.action_security_role_users")

    def action_open_portal_users(self):
        if not self._is_access_manager():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.action_security_role_portal_users")

    def action_open_archived_users(self):
        if not self._is_access_manager():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.action_security_role_archived_users")

    def action_create_role(self):
        if not self._is_access_hr():
            return False
        return self._action_by_xmlid("dsl_security_user_roles.security_role_action_form_only")

    def action_open_active_sessions(self):
        if not self._is_access_manager():
            return False
        return {
            "type": "ir.actions.act_window",
            "name": "Active Sessions",
            "res_model": "res.device",
            "view_mode": "list,form",
            "views": [
                (self.sudo().env.ref("dsl_security_user_roles.res_device_active_session_view_list").id, "list"),
                (self.sudo().env.ref("base.res_device_view_form").id, "form"),
            ],
            "domain": self._get_active_session_domain(),
            "target": "current",
        }
