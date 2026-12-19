# -*- coding: utf-8 -*-
from odoo import _, models
from odoo.exceptions import AccessDenied, UserError


class ResDevice(models.Model):
    _inherit = "res.device"

    def action_revoke_session(self):
        if not self.env.user.has_group("dsl_security_user_roles.group_user_role_manager"):
            raise UserError(_("Sorry you are not allowed to deactivate sessions."))
        return self.sudo()._revoke()

    def action_om_end(self):
        """Allow Access Control Managers (in addition to Settings admins) to end sessions from User Audit."""
        if not (
            self.env.user.has_group("base.group_system")
            or self.env.user.has_group("dsl_security_user_roles.group_user_role_manager")
        ):
            raise AccessDenied()
        if "om.user.audit.log" in self.env:
            Log = self.env["om.user.audit.log"].sudo()
            for session in self:
                Log._om_log(
                    "session_end",
                    user_id=session.user_id.id,
                    ip=session.ip_address,
                    detail=f"by {self.env.user.login}",
                )
        self.sudo()._revoke()
        return True
