# -*- coding: utf-8 -*-
from odoo import api, fields, models, Command, _


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def _get_default_stage_group(self):
        return self.env['project.stage.group'].search([('default', '=', True)], limit=1).id or False

    wk_team_id = fields.Many2one(
        'wk.team', string="Team",
        help="Default team of this project", tracking=True
    )
    wk_extra_team_ids = fields.Many2many(
        'wk.team', 'project_teams', 'project_id', 'team_id',
        string="Extra Teams",
        help="Extra teams involved in this project", tracking=True
    )
    members = fields.Many2many(
        'res.users', 'project_members', 'project_id', 'user_id',
        string='Extra Members',
        help="Project's extra members who have access to tasks related to this project.",
        tracking=True
    )
    stage_group_id = fields.Many2one(
        'project.stage.group', string="Stage Group",
        default=_get_default_stage_group, tracking=True
    )
    task_user_ids = fields.Many2many(
        'res.users', 'project_task_assignee_rel', 'project_id', 'user_id',
        string="Task Assignees",
        compute='_compute_task_user_ids', store=True, compute_sudo=True,
        help="Users assigned to at least one task in this project (used for project visibility)."
    )

    @api.depends('tasks.user_ids', 'genera_task_project')
    def _compute_task_user_ids(self):
        for project in self:
            if project.genera_task_project:
                project.task_user_ids = [Command.clear()]
            else:
                project.task_user_ids = [Command.set(project.tasks.mapped('user_ids').ids)]

    @api.onchange('stage_group_id')
    def _onchange_stage_group_id(self):
        if self.stage_group_id:
            self.type_ids = [Command.set(self.stage_group_id.stages_ids.ids)]

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        for project in projects:
            if project.stage_group_id and not project.type_ids:
                project.type_ids = [Command.set(project.stage_group_id.stages_ids.ids)]
        return projects

    def write(self, vals):
        # Only reset stages when stage_group_id actually changes and caller did not explicitly pass type_ids
        changed_projects = self.env['project.project']
        if 'stage_group_id' in vals and vals['stage_group_id'] and 'type_ids' not in vals:
            changed_projects = self.filtered(lambda p: p.stage_group_id.id != vals['stage_group_id'])
        res = super().write(vals)
        for project in changed_projects:
            if project.stage_group_id:
                project.type_ids = [Command.set(project.stage_group_id.stages_ids.ids)]
        return res
