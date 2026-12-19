# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, Command, _
from odoo.exceptions import ValidationError, UserError
from odoo.osv import expression

_logger = logging.getLogger(__name__)


class ProjectRequest(models.Model):
    _name = 'project.request'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Project Requests"
    _order = "id desc"

    name = fields.Char(string="Name", required=True, tracking=True)
    code = fields.Char(string="Code", readonly=True, copy=False, default="/")
    company_id = fields.Many2one(
        "res.company", string="Company", tracking=True,
        default=lambda self: self.env.company
    )
    project_id = fields.Many2one("project.project", string="Project", tracking=True, copy=False)
    label_tasks = fields.Char(string="Use Tasks as", default="Tasks", tracking=True)
    user_id = fields.Many2one(
        "res.users", string="Project Manager", tracking=True,
        default=lambda self: self.env.user
    )
    partner_id = fields.Many2one(
        "res.partner", string="Partner", related="user_id.partner_id", store=True
    )
    privacy_visibility = fields.Selection([
        ('followers', 'Invited internal users (private)'),
        ('employees', 'All internal users'),
        ('portal', 'Invited portal users and all internal users (public)')
    ], string="Visibility", default='portal', tracking=True)
    allow_timesheets = fields.Boolean(string="Timesheets", default=True, tracking=True)
    note = fields.Text(string="Note", tracking=True)

    wk_team_id = fields.Many2one("wk.team", string="Team", tracking=True)
    wk_extra_team_ids = fields.Many2many(
        'wk.team', relation="project_request_wk_team_rel",
        column1="project_request_id", column2="wk_team_id",
        string='Extra Teams', tracking=True
    )
    members = fields.Many2many(
        'res.users', relation="project_request_user_rel",
        column1="project_request_id", column2="user_id",
        string='Extra Members', tracking=True
    )

    stage_group_id = fields.Many2one(
        "project.stage.group", string="Stage Group", tracking=True,
        default=lambda self: self.env['project.stage.group'].search([('default', '=', True)], limit=1).id
    )
    type_ids = fields.Many2many(
        'project.task.type', relation="project_request_project_task_type_rel",
        column1="project_request_id", column2="project_task_type_id",
        string='Tasks Stages', tracking=True
    )

    active = fields.Boolean(string="Active", default=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('verify', 'Verified'),
        ('approve', 'Approved'),
        ('done', 'Done'),
        ('reject', 'Rejected'),
    ], string='State', default='draft', tracking=True, copy=False)

    manager_user_id = fields.Many2one("res.users", string="Manager / Supervisor", tracking=True)
    manager_approval_check = fields.Boolean(string="Approval Check", default=False, tracking=True, copy=False)
    manager_approval_state = fields.Selection([
        ('initialize', 'Not Checked'),
        ('reject', 'Rejected'),
        ('approve', 'Approved')
    ], string='Approval State', default='initialize', tracking=True, copy=False)
    manager_approval_state_icon = fields.Html(
        string="Status", compute="_compute_manager_approval_state_icon"
    )
    manager_note = fields.Char(string="Supervisor Note", tracking=True, copy=False)
    manager_link = fields.Char(string="Supervisor Link", tracking=True, copy=False)
    project_request_approver_line_ids = fields.One2many(
        'project.request.approver.line', 'project_request_id',
        string="Approver Lines", copy=False
    )

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Code already exists!'),
    ]

    @api.depends('manager_approval_state')
    def _compute_manager_approval_state_icon(self):
        for row in self:
            if row.manager_approval_state == 'approve':
                row.manager_approval_state_icon = "<span class='fa fa-check-circle text-success'></span> Approved"
            elif row.manager_approval_state == 'reject':
                row.manager_approval_state_icon = "<span class='fa fa-times-circle text-danger'></span> Rejected"
            else:
                row.manager_approval_state_icon = "<span class='fa fa-circle text-secondary'></span> Not Checked"

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for record in self:
            if record.code and record.code != '/':
                record.display_name = f"{record.code} - {record.name or ''}"
            else:
                record.display_name = record.name or _("New")

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain = domain or []
        if name:
            domain = expression.AND([domain, ['|', ('name', operator, name), ('code', operator, name)]])
        return self._search(domain, limit=limit, order=order)

    @api.onchange('stage_group_id')
    def onchange_stage_group_id(self):
        if self.stage_group_id:
            self.type_ids = [Command.set(self.stage_group_id.stages_ids.ids)]
        else:
            self.type_ids = [Command.clear()]

    def _sync_approver_lines(self):
        for res in self:
            approver_lines = [Command.clear()]
            if res.stage_group_id:
                for approver in res.stage_group_id.sudo().project_request_approver_ids:
                    approver_lines.append(Command.create({
                        'sequence': approver.sequence,
                        'user_id': approver.user_id.id,
                        'note': approver.note,
                        'project_request_id': res.id,
                    }))
            res.sudo().write({'project_request_approver_line_ids': approver_lines})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('code') or vals.get('code') == '/':
                vals['code'] = self.env['ir.sequence'].next_by_code('project.request') or '/'

            if not vals.get('manager_user_id'):
                try:
                    manager_user = self.env.user.employee_id.parent_id.user_id
                    if manager_user:
                        vals['manager_user_id'] = manager_user.id
                except Exception:
                    pass

        records = super().create(vals_list)

        for res in records:
            if res.stage_group_id and not res.project_request_approver_line_ids:
                res._sync_approver_lines()

        return records

    def write(self, vals):
        if 'stage_group_id' in vals:
            non_draft = self.filtered(lambda r: r.state != 'draft')
            if non_draft and not self.env.su:
                raise UserError(_("You can only change the Project Category while the request is in Draft state."))

        stage_group_changed = (
            self.filtered(lambda r: r.state == 'draft' and r.stage_group_id.id != vals['stage_group_id'])
            if 'stage_group_id' in vals else self.env['project.request']
        )

        res = super().write(vals)

        if stage_group_changed:
            stage_group_changed._sync_approver_lines()

        if 'state' in vals:
            if vals['state'] == 'approve':
                for record in self:
                    record.send_email_to_approver(record.create_uid, "approve")
            elif vals['state'] == 'reject':
                for record in self:
                    record.send_email_to_approver(record.create_uid, "reject")
        return res

    def unlink(self):
        for line in self:
            if line.state != 'draft':
                raise UserError(_("You cannot delete an entry which has been submitted."))
        return super().unlink()

    def action_confirm(self):
        for row in self:
            if row.state != 'draft':
                raise UserError(_("Only draft project requests can be submitted."))
            if row.create_uid != self.env.user and not self.env.is_admin():
                raise UserError(_("You cannot validate this request. Only the creator can confirm this request."))
            if not row.manager_user_id:
                try:
                    manager_user = row.create_uid.employee_id.parent_id.user_id
                    if manager_user:
                        row.manager_user_id = manager_user.id
                except Exception:
                    pass
                if not row.manager_user_id:
                    raise UserError(_("Supervisor / Manager is not set. Please set a Manager on your Employee profile or in the request."))

            row.state = 'confirm'
            row.send_email_to_approver(row.manager_user_id)

    def action_reset_draft(self):
        for row in self:
            if row.state != 'reject':
                raise UserError(_("Only rejected project requests can be reset to draft."))
            if (
                row.create_uid != self.env.user
                and row.user_id != self.env.user
                and not self.env.is_admin()
                and not self.env.user.has_group('project.group_project_manager')
            ):
                raise UserError(_("You are not allowed to reset this project request to draft."))
            row.write({
                'state': 'draft',
                'manager_approval_check': False,
                'manager_approval_state': 'initialize',
                'manager_note': False,
                'manager_link': False,
            })
            row._sync_approver_lines()

    def action_verify_wizard(self):
        self.ensure_one()
        return {
            'name': _('Project Request Approval'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'project.request.approvel.wizard',
            'target': 'new',
            'context': {
                'default_project_request_id': self.id,
                'default_is_multiple_approver': False,
            },
        }

    def action_verify(self, approval_state='approve', note=None, link=None):
        for row in self:
            if row.state != 'confirm':
                raise ValidationError(_("This project request is not awaiting supervisor verification."))
            if row.manager_approval_check:
                raise ValidationError(_("Approval has already been checked."))
            if row.manager_user_id != self.env.user and not self.env.is_admin():
                raise ValidationError(_("You are not allowed to approve this project request at the supervisor level."))

            # If approved and no multi-level approvers exist, advance directly to 'approve' to avoid deadlock
            if approval_state == 'reject':
                next_state = 'reject'
            elif not row.sudo().project_request_approver_line_ids:
                next_state = 'approve'
            else:
                next_state = 'verify'

            row.sudo().write({
                'manager_approval_check': True,
                'manager_approval_state': approval_state,
                'manager_note': note,
                'manager_link': link,
                'state': next_state,
            })

            if next_state == 'verify':
                for approver in row.sudo().project_request_approver_line_ids:
                    row.send_email_to_approver(approver.user_id)

    def action_approve_wizard(self):
        self.ensure_one()
        return {
            'name': _('Project Request Approval'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'project.request.approvel.wizard',
            'target': 'new',
            'context': {
                'default_project_request_id': self.id,
                'default_is_multiple_approver': True,
            },
        }

    def action_done(self):
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or self.env.user.has_group('daffodil_project_extension.group_project_leader')
            or self.env.user.has_group('project.group_project_manager')
        ):
            raise UserError(_("Only a Manager or Administrator is allowed to create projects."))
        for row in self:
            if row.state != 'approve':
                raise UserError(_("Only approved project requests can be used to create a project."))
            if row.project_id:
                raise UserError(_("A project has already been created for request '%s'.", row.name))
            project_vals = {
                'name': row.name,
                'company_id': row.company_id.id,
                'label_tasks': row.label_tasks,
                'user_id': row.user_id.id,
                'privacy_visibility': row.privacy_visibility,
                'allow_timesheets': row.allow_timesheets,
                'wk_team_id': row.wk_team_id.id if row.wk_team_id else False,
                'wk_extra_team_ids': [Command.set(row.wk_extra_team_ids.ids)],
                'members': [Command.set(row.members.ids)],
                'stage_group_id': row.stage_group_id.id if row.stage_group_id else False,
                'type_ids': [Command.set(row.type_ids.ids)],
            }
            project = self.env['project.project'].sudo().create(project_vals)
            if project:
                row.sudo().write({
                    'project_id': project.id,
                    'state': 'done',
                })
                project._set_favorite_user_ids(False)
                row.send_email_to_approver(row.create_uid, "done")

    def action_view_project(self):
        self.ensure_one()
        if not self.project_id:
            return {}
        return {
            'name': _('Project'),
            'type': 'ir.actions.act_window',
            'res_model': 'project.project',
            'res_id': self.project_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def send_email_to_approver(self, approver_user_id, mail_type="default"):
        for record in self:
            if not approver_user_id or not approver_user_id.partner_id.email:
                continue
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
            main_url = f"{base_url}/web#id={record.id}&model={record._name}&view_type=form"

            subject = _("Project Request Approval: %s", record.name)
            if mail_type == "approve":
                body_html = f"""
                    <p>Dear Sir/Madam,</p>
                    <p>Your project request <b>{record.name}</b> ({record.code or ''}) has been approved. You can now proceed.</p>
                    <p><a href="{main_url}" style="padding: 8px 12px; background-color: #875a7b; color: #fff; text-decoration: none; border-radius: 3px;">View Project Request</a></p>
                """
            elif mail_type == "reject":
                body_html = f"""
                    <p>Dear Sir/Madam,</p>
                    <p>Your project request <b>{record.name}</b> ({record.code or ''}) has been rejected.</p>
                    <p><a href="{main_url}" style="padding: 8px 12px; background-color: #875a7b; color: #fff; text-decoration: none; border-radius: 3px;">View Project Request</a></p>
                """
            elif mail_type == "done":
                project_url = f"{base_url}/web#id={record.project_id.id}&model=project.project&view_type=form" if record.project_id else main_url
                body_html = f"""
                    <p>Dear Sir/Madam,</p>
                    <p>Your project request <b>{record.name}</b> ({record.code or ''}) is completed and the Project has been created.</p>
                    <p>
                        <a href="{main_url}" style="padding: 8px 12px; background-color: #875a7b; color: #fff; text-decoration: none; border-radius: 3px; margin-right: 10px;">View Project Request</a>
                        <a href="{project_url}" style="padding: 8px 12px; background-color: #008784; color: #fff; text-decoration: none; border-radius: 3px;">View Project</a>
                    </p>
                """
            else:
                body_html = f"""
                    <p>Dear Sir/Madam,</p>
                    <p>A project request <b>{record.name}</b> ({record.code or ''}) is waiting for your approval.</p>
                    <p><a href="{main_url}" style="padding: 8px 12px; background-color: #875a7b; color: #fff; text-decoration: none; border-radius: 3px;">View Project Request</a></p>
                """

            mail_vals = {
                'subject': subject,
                'body_html': body_html,
                'email_to': approver_user_id.partner_id.email,
                'recipient_ids': [Command.link(approver_user_id.partner_id.id)],
                'model': record._name,
                'res_id': record.id,
            }
            try:
                mail = self.env['mail.mail'].sudo().create(mail_vals)
                mail.send()
            except Exception as e:
                _logger.warning(
                    "Failed to send project request email for %s (id=%s) to %s: %s",
                    record.code, record.id, approver_user_id.partner_id.email, e
                )


class ProjectRequestApproverLine(models.Model):
    _name = 'project.request.approver.line'
    _description = "Project Request Approver Lines"
    _order = 'sequence, id'

    company_id = fields.Many2one(
        "res.company", string="Company",
        default=lambda self: self.env.company
    )
    sequence = fields.Integer(string="Sequence", default=10)
    user_id = fields.Many2one("res.users", string="Approver", required=True)
    note = fields.Char(string="Note")
    link = fields.Char(string="Link")
    approval_check = fields.Boolean(string="Approval Check", default=False)
    approval_state = fields.Selection([
        ('initialize', 'Not Checked'),
        ('reject', 'Rejected'),
        ('approve', 'Approved')
    ], string='Approval State', default='initialize')
    approval_state_icon = fields.Html(
        string="Status", compute="_compute_approval_state_icon"
    )
    project_request_id = fields.Many2one(
        "project.request", string="Project Request",
        ondelete='cascade'
    )

    @api.depends('approval_state')
    def _compute_approval_state_icon(self):
        for row in self:
            if row.approval_state == 'approve':
                row.approval_state_icon = "<span class='fa fa-check-circle text-success'></span> Approved"
            elif row.approval_state == 'reject':
                row.approval_state_icon = "<span class='fa fa-times-circle text-danger'></span> Rejected"
            else:
                row.approval_state_icon = "<span class='fa fa-circle text-secondary'></span> Not Checked"

    def action_approval(self, approval_state='approve', note=None, link=None):
        for row in self:
            if row.project_request_id.state != 'verify':
                raise ValidationError(_("This project request is not awaiting multi-level approval."))
            if row.approval_check:
                raise ValidationError(_("Approval has already been checked."))

            if row.user_id != self.env.user and not self.env.is_admin():
                raise ValidationError(_("You are not allowed to approve this project request at this level."))

            row.sudo().write({
                'approval_check': True,
                'approval_state': approval_state,
                'note': note or False,
                'link': link or False,
            })

            req = row.project_request_id.sudo()
            if approval_state == 'reject':
                if req.state == 'verify':
                    req.write({'state': 'reject'})
            else:
                if req.state == 'verify':
                    all_approved = all(
                        line.approval_state == 'approve'
                        for line in req.project_request_approver_line_ids
                    )
                    if all_approved:
                        req.write({'state': 'approve'})
