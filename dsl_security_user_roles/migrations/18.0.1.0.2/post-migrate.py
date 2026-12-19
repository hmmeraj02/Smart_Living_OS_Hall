# -*- coding: utf-8 -*-
"""
The Sub Access tab of a User Role no longer grants groups through hidden
groups of its access profile: the role's Access Rights are the one source.

Move what a role's profile granted onto the role itself. The users keep exactly
the same groups: they get them from the role from now on, instead of from the
profile. Safe to run on a database without any such grant (it does nothing).
"""
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.sql import table_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not table_exists(cr, "om_access_profile") or not table_exists(cr, "om_access_grant"):
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    roles = env["security.role"].with_context(active_test=False).search([("access_profile_id", "!=", False)])
    for role in roles:
        profile = role.access_profile_id
        granted = profile.granted_group_ids
        if not granted:
            continue
        _logger.info("User Role %s: moving %s group(s) from its access profile to its Access Rights",
                     role.name, len(granted))
        # 1. forget what the profile added to users, or emptying its grants
        #    below would take those groups away from them
        env["om.access.grant"].search([("profile_id", "=", profile.id)]).unlink()
        # 2. the profile grants nothing any more
        profile.write({"granted_group_ids": [(5,)]})
        # 3. the role gives them: its users get them as from its Access Rights
        role.write({"group_ids": [(4, group.id) for group in granted]})
