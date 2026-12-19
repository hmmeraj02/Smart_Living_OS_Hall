# -*- coding: utf-8 -*-
"""
Consolidate Access Manager and User Audit menus under Access Control.
Update top-level sequence:
  1. Dashboard (seq 10)
  2. User Roles (seq 20)
  3. Users (seq 30)
  4. Access Manager (seq 40)
  5. User Audit (seq 50)
  6. Settings (seq 60)
"""
import logging
from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})

    root_menu = env.ref("dsl_security_user_roles.menu_dsl_security_root", raise_if_not_found=False)
    if not root_menu:
        return

    # 1. Deactivate legacy standalone Access Profiles menu
    legacy_profile_menu = env.ref("dsl_security_user_roles.menu_access_profiles_root", raise_if_not_found=False)
    if legacy_profile_menu:
        legacy_profile_menu.write({"active": False})

    # 2. Re-parent Access Manager under Access Control
    access_mgr_menu = env.ref("om_access_manager.om_access_root_menu", raise_if_not_found=False)
    if access_mgr_menu:
        access_mgr_menu.write({
            "parent_id": root_menu.id,
            "sequence": 40,
            "web_icon": False,
        })
        _logger.info("Consolidated om_access_manager.om_access_root_menu under Access Control (seq 40)")

    # 3. Re-parent User Audit under Access Control
    user_audit_menu = env.ref("om_user_audit.menu_om_user_audit_root", raise_if_not_found=False)
    if user_audit_menu:
        user_audit_menu.write({
            "parent_id": root_menu.id,
            "sequence": 50,
            "web_icon": False,
        })
        _logger.info("Consolidated om_user_audit.menu_om_user_audit_root under Access Control (seq 50)")

    # 4. Update top bar sequences: 1, 2, 5, 3, 4, 6
    dashboard_menu = env.ref("dsl_security_user_roles.menu_dsl_security_dashboard", raise_if_not_found=False)
    if dashboard_menu:
        dashboard_menu.write({"sequence": 10})

    roles_menu = env.ref("dsl_security_user_roles.menu_security_roles", raise_if_not_found=False)
    if roles_menu:
        roles_menu.write({"sequence": 20})

    users_menu = env.ref("dsl_security_user_roles.menu_dsl_security_users", raise_if_not_found=False)
    if users_menu:
        users_menu.write({"sequence": 30})

    settings_menu = env.ref("dsl_security_user_roles.menu_dsl_security_settings", raise_if_not_found=False)
    if settings_menu:
        settings_menu.write({"sequence": 60})

    # 5. User Activity Report label
    audit_report_menu = env.ref("om_user_audit.menu_om_user_audit_report", raise_if_not_found=False)
    if audit_report_menu:
        audit_report_menu.write({"name": "User Activity Report"})

    # 6. Clear menu caches
    env["ir.ui.menu"].clear_caches()
    _logger.info("Access Control menu consolidation and sequence reordering complete.")
