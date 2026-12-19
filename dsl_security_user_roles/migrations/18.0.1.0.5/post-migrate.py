# -*- coding: utf-8 -*-
"""
Unify Access Management and Security User Roles into a single 'Access Control'
Access Rights dropdown with 2 levels:
  - User    (Dashboard + Employee Onboarding)
  - Manager (All menus: Dashboard, Employee Onboarding, User Roles, Users,
             Access Manager, User Audit, Settings)
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})

    cat_access_control = env.ref(
        "dsl_security_user_roles.module_category_security_user_roles",
        raise_if_not_found=False,
    )
    cat_admin = env.ref("base.module_category_administration", raise_if_not_found=False)
    cat_hidden = env.ref("base.module_category_hidden", raise_if_not_found=False)

    group_user = env.ref(
        "dsl_security_user_roles.group_access_control_user",
        raise_if_not_found=False,
    )
    group_manager = env.ref(
        "dsl_security_user_roles.group_user_role_manager",
        raise_if_not_found=False,
    )
    group_access_mgr = env.ref(
        "om_access_manager.group_access_manager",
        raise_if_not_found=False,
    )

    # 1. Unify category under Administration as 'Access Control'
    if cat_access_control and cat_admin:
        cat_access_control.write({
            "name": "Access Control",
            "parent_id": cat_admin.id,
            "sequence": 30,
        })

    # 2. Hide standalone Access Management dropdown by moving group_access_manager to hidden category
    if group_access_mgr and cat_hidden:
        group_access_mgr.write({"category_id": cat_hidden.id})

    # 3. Ensure Manager implies User + om_access_manager.group_access_manager
    if group_manager and group_user:
        implied_ids = [group_user.id]
        if group_access_mgr:
            implied_ids.append(group_access_mgr.id)
        group_manager.write({
            "name": "Manager",
            "implied_ids": [(6, 0, implied_ids)],
        })

    # 4. Sync menu visibility
    root_menu = env.ref("dsl_security_user_roles.menu_dsl_security_root", raise_if_not_found=False)
    dash_menu = env.ref("dsl_security_user_roles.menu_dsl_security_dashboard", raise_if_not_found=False)
    if group_user:
        if root_menu:
            root_menu.write({"groups_id": [(6, 0, [group_user.id])]})
        if dash_menu:
            dash_menu.write({"groups_id": [(6, 0, [group_user.id])]})

    access_mgr_menu = env.ref("om_access_manager.om_access_root_menu", raise_if_not_found=False)
    user_audit_menu = env.ref("om_user_audit.menu_om_user_audit_root", raise_if_not_found=False)
    if group_manager:
        if access_mgr_menu:
            access_mgr_menu.write({"groups_id": [(6, 0, [group_manager.id])]})
        if user_audit_menu:
            user_audit_menu.write({"groups_id": [(6, 0, [group_manager.id])]})

    # 5. Rebuild dynamic User & Security Role group views so single Access Control dropdown renders immediately
    env["res.groups"]._update_user_groups_view()
    env["res.groups"]._update_security_role_view()

    # 6. Clear caches
    env["ir.ui.menu"].clear_caches()
    env.registry.clear_cache()
    _logger.info("Migration 18.0.1.0.5 (Unified Access Control + Employee Onboarding) completed.")
