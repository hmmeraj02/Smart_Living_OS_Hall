# -*- coding: utf-8 -*-

def pre_init_hook(env):
    """
    Reset noupdate flag on the security_groups_view so the XML update
    can overwrite it. This fixes databases where noupdate=1 was set previously.
    """
    env.cr.execute("""
        UPDATE ir_model_data
        SET noupdate = false
        WHERE module = 'dsl_security_user_roles'
          AND name = 'security_groups_view'
    """)


def post_init_hook(env):
    """
    Introduced to update views after initializing the app and link access profiles to existing roles
    """
    env["res.groups"]._update_security_role_view()
    Profile = env["om.access.profile"].sudo()
    claimed = env["security.role"].sudo().with_context(active_test=False).search([("access_profile_id", "!=", False)]).mapped("access_profile_id").ids
    for role in env["security.role"].with_context(active_test=False).search([]):
        if not role.access_profile_id:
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
            role.access_profile_id = profile.id
    export_group = env.ref("base.group_allow_export", raise_if_not_found=False)
    role_users = env["res.users"]
    all_role_profiles = env["security.role"].sudo().with_context(active_test=False).search([("access_profile_id", "!=", False)]).mapped("access_profile_id")
    for user in env["res.users"].search([("share", "=", False)]):
        active_roles = user.security_role_ids.filtered("active")
        standalone_profiles = user.access_profile_ids - all_role_profiles
        if active_roles:
            role_users |= user
            profiles = active_roles.mapped("access_profile_id")
            user.sudo().access_profile_ids = [(6, 0, (standalone_profiles | profiles).ids)]
    if export_group and role_users:
        missing_users = role_users.filtered(lambda u: export_group not in u.groups_id)
        if missing_users:
            export_group.sudo().write({"users": [(4, u.id) for u in missing_users]})

