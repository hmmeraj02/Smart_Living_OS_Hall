# -*- coding: utf-8 -*-
from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError


class ProjectTask(models.Model):
    _inherit = 'project.task'

    stage_group_id = fields.Many2one(
        'project.stage.group', string="Stage Group",
        compute='_compute_stage_group_id', store=True, readonly=False
    )
    allowed_user_ids = fields.Many2many(
        'res.users', compute='_compute_allowed_user_ids', string="Allowed Assignees"
    )

    @api.depends('project_id', 'project_id.stage_group_id')
    def _compute_stage_group_id(self):
        default_group = False
        default_loaded = False
        for task in self:
            project = task.sudo().project_id
            if project and project.stage_group_id:
                task.stage_group_id = project.stage_group_id
            elif project and not task.stage_group_id:
                if not default_loaded:
                    default_group = self.env['project.stage.group'].sudo().search([('default', '=', True)], limit=1)
                    default_loaded = True
                task.stage_group_id = default_group.id if default_group else False
            elif not project:
                task.stage_group_id = False

    @api.depends(
        'project_id', 'project_id.user_id', 'project_id.members',
        'project_id.wk_team_id', 'project_id.wk_team_id.manager', 'project_id.wk_team_id.members',
        'project_id.wk_extra_team_ids', 'project_id.wk_extra_team_ids.manager', 'project_id.wk_extra_team_ids.members',
    )
    def _compute_allowed_user_ids(self):
        for task in self:
            users = set()
            project = task.sudo().project_id
            if project:
                if project.user_id:
                    users.add(project.user_id.id)
                if project.members:
                    users.update(project.members.ids)
                if project.wk_team_id:
                    if project.wk_team_id.manager:
                        users.add(project.wk_team_id.manager.id)
                    if project.wk_team_id.members:
                        users.update(project.wk_team_id.members.ids)
                if project.wk_extra_team_ids:
                    for team in project.wk_extra_team_ids:
                        if team.manager:
                            users.add(team.manager.id)
                        if team.members:
                            users.update(team.members.ids)
            if not users:
                users.add(self.env.uid)
            task.allowed_user_ids = [Command.set(list(users))]


class ProjectTaskType(models.Model):
    _inherit = 'project.task.type'

    def unlink(self):
        for stage in self:
            # Only protect shared project stages; allow deleting user-owned personal stages
            if not stage.user_id and stage.name and stage.name.lower() in ["done", "cancel", "cancelled"]:
                raise UserError(_("You are not allowed to delete the '%s' stage.", stage.name))
        return super().unlink()
