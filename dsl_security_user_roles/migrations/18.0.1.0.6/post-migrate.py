# -*- coding: utf-8 -*-
"""
Introduce 3-tier Access Control hierarchy:
  User -> HR -> Manager
And grant HR access to User Roles (without Sub Access / Access Profile / New user)
plus dedicated Role Assignment (Change User Roles + Role Change History).
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})

    group_user = env.ref("dsl_security_user_roles.group_access_control_user", raise_if_not_found=False)
    group_hr = env.ref("dsl_security_user_roles.group_access_control_hr", raise_if_not_found=False)
    group_manager = env.ref("dsl_security_user_roles.group_user_role_manager", raise_if_not_found=False)
    group_access_mgr = env.ref("om_access_manager.group_access_manager", raise_if_not_found=False)

    # 1. Ensure clean linear hierarchy: User -> HR -> Manager
    if group_hr and group_user:
        group_hr.write({"implied_ids": [(6, 0, [group_user.id])]})

    if group_manager and group_hr:
        implied_ids = [group_hr.id]
        if group_access_mgr:
            implied_ids.append(group_access_mgr.id)
        group_manager.write({"implied_ids": [(6, 0, implied_ids)]})

    # 2. Ensure User Roles menu is visible to HR (and Manager via inheritance)
    roles_menu = env.ref("dsl_security_user_roles.menu_security_roles", raise_if_not_found=False)
    if roles_menu and group_hr:
        roles_menu.write({"groups_id": [(6, 0, [group_hr.id])]})

    # 3. Rebuild dynamic User & Role Access Rights group views so 3-tier dropdown appears immediately
    env["res.groups"]._update_user_groups_view()
    env["res.groups"]._update_security_role_view()

    # 4. Clear caches
    env["ir.ui.menu"].clear_caches()
    env.registry.clear_cache()
    _logger.info("Migration 18.0.1.0.6 (Access Control 3-tier User/HR/Manager + Role Assignment) completed.")
