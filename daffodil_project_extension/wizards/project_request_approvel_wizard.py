# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProjectRequestApprovelWizard(models.TransientModel):
    _name = 'project.request.approvel.wizard'
    _description = "Project Request Approval Wizard"

    project_request_id = fields.Many2one(
        "project.request", string="Project Request", required=True
    )
    code = fields.Char(string="Code", related="project_request_id.code")
    name = fields.Char(string="Name", related="project_request_id.name")
    project_request_approver_line_ids = fields.One2many(
        related="project_request_id.project_request_approver_line_ids",
        string="Approver Lines", readonly=True
    )
    note = fields.Char(string="Note")
    link = fields.Char(string="Link")
    is_multiple_approver = fields.Boolean(string="Multiple Approvers", default=False)

    def action_approve(self):
        self.ensure_one()
        return self._do_approval('approve')

    def action_reject(self):
        self.ensure_one()
        return self._do_approval('reject')

    def _do_approval(self, approval_state):
        if not self.project_request_id:
            raise ValidationError(_("Bad request: No Project Request linked."))

        if self.is_multiple_approver:
            approver_lines = self.env['project.request.approver.line'].sudo().search([
                ('project_request_id', '=', self.project_request_id.id),
                ('user_id', '=', self.env.user.id),
                ('approval_check', '=', False),
            ])
            if not approver_lines and self.env.is_admin():
                approver_lines = self.env['project.request.approver.line'].sudo().search([
                    ('project_request_id', '=', self.project_request_id.id),
                    ('approval_check', '=', False),
                ])
            if not approver_lines:
                raise ValidationError(_("You are not a pending approver for this Project Request."))
            for line in approver_lines:
                line.with_env(self.env).action_approval(approval_state, self.note, self.link)
        else:
            self.project_request_id.action_verify(approval_state, self.note, self.link)

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
