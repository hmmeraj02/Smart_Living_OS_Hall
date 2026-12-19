# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class DslUserRoleChangeLog(models.Model):
    _name = "dsl.user.role.change.log"
    _description = "User Role Change History"
    _order = "changed_date desc, id desc"
    _rec_name = "user_id"

    user_id = fields.Many2one("res.users", string="User", required=True, readonly=True, ondelete="cascade")
    user_login = fields.Char(string="Email / Login", related="user_id.login", readonly=True)
    employee_id = fields.Many2one("hr.employee", string="Employee", readonly=True)
    department_id = fields.Many2one("hr.department", string="Department", readonly=True)
    previous_role_ids = fields.Many2many(
        "security.role",
        "dsl_role_change_log_prev_rel",
        "log_id",
        "role_id",
        string="Previous Role(s)",
        readonly=True,
    )
    new_role_ids = fields.Many2many(
        "security.role",
        "dsl_role_change_log_new_rel",
        "log_id",
        "role_id",
        string="New Role(s)",
        readonly=True,
    )
    reason = fields.Text(string="Reason / Note", readonly=True)
    changed_by_id = fields.Many2one(
        "res.users",
        string="Changed By",
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
    )
    changed_date = fields.Datetime(
        string="Changed On",
        default=fields.Datetime.now,
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
    )


class DslUserRoleChangeWizard(models.TransientModel):
    _name = "dsl.user.role.change.wizard"
    _description = "Change User Role"

    user_id = fields.Many2one(
        "res.users",
        string="User",
        required=True,
        readonly=True,
    )
    user_login = fields.Char(
        string="Email / Login",
        related="user_id.login",
        readonly=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        compute="_compute_user_meta",
        readonly=True,
    )
    department_id = fields.Many2one(
        "hr.department",
        string="Department",
        compute="_compute_user_meta",
        readonly=True,
    )
    current_role_ids = fields.Many2many(
        "security.role",
        "dsl_role_change_wiz_curr_rel",
        "wizard_id",
        "role_id",
        string="Current Role(s)",
        readonly=True,
    )
    new_role_ids = fields.Many2many(
        "security.role",
        "dsl_role_change_wiz_new_rel",
        "wizard_id",
        "role_id",
        string="New Role(s)",
    )
    reason = fields.Text(string="Reason / Note")

    @api.depends("user_id")
    def _compute_user_meta(self):
        for wiz in self:
            emp = wiz.user_id.sudo().employee_id if wiz.user_id else False
            wiz.employee_id = emp.id if emp else False
            wiz.department_id = emp.department_id.id if emp and emp.department_id else False

    def action_apply_role_change(self):
        self.ensure_one()
        if not (
            self.env.user.has_group("dsl_security_user_roles.group_access_control_hr")
            or self.env.user.has_group("dsl_security_user_roles.group_user_role_manager")
            or self.env.user.has_group("base.group_system")
        ):
            raise AccessError(_("You are not allowed to change user roles."))

        if not self.user_id:
            raise UserError(_("No target user selected."))

        if not self.new_role_ids:
            raise UserError(_("Please select at least one Role to assign to this user."))

        target_user = self.user_id.sudo()
        prev_roles = target_user.security_role_ids
        if set(prev_roles.ids) == set(self.new_role_ids.ids):
            raise UserError(_("The selected role(s) are identical to the user's current role(s)."))

        # Update user roles (automatically syncs Access Rights, Hide Apps, and Sub Access profiles)
        target_user.with_context(empty_rights_possible=True).write({
            "security_role_ids": [(6, 0, self.new_role_ids.ids)],
        })

        # Record permanent audit history
        emp = target_user.employee_id
        self.env["dsl.user.role.change.log"].sudo().create({
            "user_id": target_user.id,
            "employee_id": emp.id if emp else False,
            "department_id": emp.department_id.id if emp and emp.department_id else False,
            "previous_role_ids": [(6, 0, prev_roles.ids)],
            "new_role_ids": [(6, 0, self.new_role_ids.ids)],
            "reason": (self.reason or "").strip() or False,
            "changed_by_id": self.env.user.id,
            "changed_date": fields.Datetime.now(),
            "company_id": target_user.company_id.id or self.env.company.id,
        })

        new_names = ", ".join(self.new_role_ids.mapped("name"))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("User Role Updated"),
                "message": _("Assigned role(s) for %s updated to: %s") % (target_user.name, new_names),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
