# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class Project(models.Model):
    _inherit = 'project.project'

    genera_task_project = fields.Boolean("General Task")
    berp_external_id = fields.Char('berp.external_id')

    def unlink(self):
        for item in self:
            general_project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            value_addition_project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            if general_project_id and item.id == general_project_id.id:
                raise UserError(_("Project '%s' is restricted from deletion by Administrator.", general_project_id.name))
            if value_addition_project_id and item.id == value_addition_project_id.id:
                raise UserError(_("Project '%s' is restricted from deletion by Administrator.", value_addition_project_id.name))
        return super(Project, self).unlink()


class ProjectTask(models.Model):
    _inherit = 'project.task'

    general_task = fields.Selection([
        ('general', 'General'),
        ('project', 'Project'),
        ('valueaddition', 'Value Addition')
    ], string="Task Type", default="project")
    berp_external_id = fields.Char('berp.external_id')
    auto_update_planned_hour = fields.Boolean('Auto Update Time', default=True)
    planned_hours = fields.Float('Planned Hours', related='allocated_hours', readonly=False)

    @api.onchange('parent_id')
    def update_parent(self):
        if not self.parent_id:
            if self.general_task == 'general':
                project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
                self.project_id = project_id.id if project_id else False
            elif self.general_task == 'valueaddition':
                project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
                self.project_id = project_id.id if project_id else False

    @api.model
    def _is_project_manager_or_admin(self):
        return (
            self.env.is_superuser()
            or self.env.user.has_group('daffodil_project_extension.group_project_leader')
            or self.env.user.has_group('project.group_project_manager')
        )

    @api.model
    def default_get(self, fields_list):
        vals = super(ProjectTask, self).default_get(fields_list)
        parent_id = vals.get('parent_id') or self.env.context.get('default_parent_id')
        if parent_id:
            parent_task = self.env['project.task'].sudo().browse(parent_id).exists()
            if parent_task:
                if parent_task.general_task:
                    vals['general_task'] = parent_task.general_task
                if parent_task.project_id:
                    vals['project_id'] = parent_task.project_id.id
                return vals

        general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        special_ids = [p.id for p in (general_project, val_add_project) if p]
        ctx_project_id = self.env.context.get('default_project_id') or vals.get('project_id')
        opened_from_regular_project = bool(ctx_project_id and ctx_project_id not in special_ids)

        if (
            not self._is_project_manager_or_admin()
            and not opened_from_regular_project
            and vals.get('general_task') not in ('general', 'valueaddition')
        ):
            vals['general_task'] = 'general'
        if vals.get('general_task') == 'general':
            if general_project:
                vals['project_id'] = general_project.id
            vals['user_ids'] = [(4, self.env.user.id)]
        elif vals.get('general_task') == 'valueaddition':
            if val_add_project:
                vals['project_id'] = val_add_project.id
            vals['user_ids'] = [(4, self.env.user.id)]
        return vals

    @api.onchange('general_task')
    def onchange_general_task(self):
        if self.general_task == 'general':
            project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            self.project_id = project_id.id if project_id else False
            self.user_ids = [(4, self.env.user.id)]
        elif self.general_task == 'valueaddition':
            project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            self.project_id = project_id.id if project_id else False
            self.user_ids = [(4, self.env.user.id)]
        elif self.general_task == 'project':
            default_project_id = self.env.context.get('default_project_id') or self.env.context.get('project_id', False)
            general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            special_ids = [p.id for p in (general_project, val_add_project) if p]
            if default_project_id and default_project_id not in special_ids:
                self.project_id = default_project_id
            elif self.project_id and self.project_id.id in special_ids:
                self.project_id = False

    @api.model_create_multi
    def create(self, vals_list):
        is_mgr_or_admin = self._is_project_manager_or_admin()
        general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        for values in vals_list:
            parent_id = values.get('parent_id') or self.env.context.get('default_parent_id')
            if parent_id:
                parent_task = self.env['project.task'].sudo().browse(parent_id).exists()
                if parent_task:
                    values.setdefault('general_task', parent_task.general_task or 'project')
                    if parent_task.project_id and not values.get('project_id'):
                        values['project_id'] = parent_task.project_id.id

            task_type = values.get('general_task') or self.env.context.get('default_general_task') or 'project'
            # Allow regular users to create sub-tasks under an existing task,
            # while restricting top-level Project Task creation to Manager/Admin
            if not is_mgr_or_admin and not parent_id and task_type not in ('general', 'valueaddition'):
                raise UserError(_(
                    "You are only allowed to create General Tasks and Value-Added Tasks. "
                    "Only a Manager or Administrator can create Project Tasks."
                ))
            if task_type == 'general' and general_project:
                values['general_task'] = 'general'
                values['project_id'] = general_project.id
            elif task_type == 'valueaddition' and val_add_project:
                values['general_task'] = 'valueaddition'
                values['project_id'] = val_add_project.id
        return super(ProjectTask, self).create(vals_list)

    def write(self, values):
        general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        special_ids = [p.id for p in (general_project, val_add_project) if p]

        if 'general_task' in values and not self._is_project_manager_or_admin():
            if values.get('general_task') not in ('general', 'valueaddition'):
                raise UserError(_(
                    "You are only allowed to create General Tasks and Value-Added Tasks. "
                    "Only a Manager or Administrator can set Project Tasks."
                ))
        if values.get('general_task') == 'general' and general_project:
            values['project_id'] = general_project.id
        elif values.get('general_task') == 'valueaddition' and val_add_project:
            values['project_id'] = val_add_project.id
        elif values.get('general_task') == 'project' and 'project_id' not in values:
            for task in self:
                if task.project_id and task.project_id.id in special_ids:
                    raise UserError(_("Please select a valid Project when changing a task to Project type."))

        new_stage = self.env['project.task.type'].browse(values['stage_id']) if values.get('stage_id') else False
        closing_via_state = values.get('state') in ('1_done', '1_canceled')
        closing_via_stage = bool(new_stage and new_stage.fold)

        if values.get('stage_id') or closing_via_state:
            for task in self:
                effective_type = values.get('general_task') or task.general_task
                # Restrict moving general / valueaddition tasks outside their permitted stages
                if values.get('stage_id'):
                    if effective_type == 'general' and general_project:
                        if values['stage_id'] not in general_project.sudo().type_ids.ids:
                            raise UserError(_("You are not allowed to move a general task to this stage."))
                    elif effective_type == 'valueaddition' and val_add_project:
                        if values['stage_id'] not in val_add_project.sudo().type_ids.ids:
                            raise UserError(_("You are not allowed to move a value-added task to this stage."))

                # Prevent closing parent task if any child subtasks remain open (checks both fold and Odoo 18 state)
                if (closing_via_stage or closing_via_state) and task.child_ids:
                    open_subtasks = task.child_ids.filtered(
                        lambda c: not c.stage_id.fold and c.state not in ('1_done', '1_canceled')
                    )
                    if open_subtasks:
                        raise UserError(_("You cannot close parent task '%s' until all child subtasks are closed.", task.name))

        return super(ProjectTask, self).write(values)

    @api.onchange('timesheet_ids', 'auto_update_planned_hour')
    def update_planned_hour(self):
        for item in self:
            if item.auto_update_planned_hour:
                item.allocated_hours = sum(item.timesheet_ids.mapped('planned_hour'))

    @api.model
    def _get_special_task_domain(self, task_type, default_stage_ids):
        user_id = self.env.user
        base_domain = [('general_task', '=', task_type)]
        if default_stage_ids:
            base_domain += ['|', ('stage_id', '=', False), ('stage_id', 'in', default_stage_ids)]
        if self.env.is_superuser() or self.env.user.has_group('project.group_project_manager'):
            return base_domain
        if self.env.user.has_group('daffodil_project_extension.group_project_leader'):
            team_member_ids = (
                self.env['wk.team'].sudo().search([('manager', '=', user_id.id)]).mapped('members').ids
                if 'wk.team' in self.env else []
            )
            allowed_uids = list(set([user_id.id] + team_member_ids))
            return base_domain + [
                '|', '|', '|',
                ('user_ids', 'in', allowed_uids),
                ('create_uid', 'in', allowed_uids),
                ('user_ids.employee_ids.parent_id.user_id', '=', user_id.id),
                ('create_uid.employee_ids.parent_id.user_id', '=', user_id.id),
            ]
        return base_domain + [
            '|', ('user_ids', 'in', [user_id.id]), ('create_uid', '=', user_id.id)
        ]

    @api.model
    def view_general_tasks(self):
        action = self.env["ir.actions.act_window"]._for_xml_id("project.action_view_task")
        stage_id = self.env.ref('dsl_task_timesheet.default_project_task_type1', raise_if_not_found=False)
        project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        default_stage_ids = project_id.sudo().type_ids.ids if project_id else []
        action['name'] = "General Task"
        action['domain'] = self._get_special_task_domain('general', default_stage_ids)
        action['context'] = {
            'default_general_task': 'general',
            'default_stage_id': stage_id.id if stage_id else False,
            'default_project_id': project_id.id if project_id else False,
            'search_default_project_id': project_id.id if project_id else False
        }
        return action

    @api.model
    def view_value_addition_tasks(self):
        action = self.env["ir.actions.act_window"]._for_xml_id("project.action_view_task")
        stage_id = self.env.ref('dsl_task_timesheet.default_project_task_type1', raise_if_not_found=False)
        project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
        default_stage_ids = project_id.sudo().type_ids.ids if project_id else []
        action['name'] = "Value Added Task"
        action['domain'] = self._get_special_task_domain('valueaddition', default_stage_ids)
        action['context'] = {
            'default_general_task': 'valueaddition',
            'default_stage_id': stage_id.id if stage_id else False,
            'default_project_id': project_id.id if project_id else False,
            'search_default_project_id': project_id.id if project_id else False
        }
        return action


class ProjectTaskType(models.Model):
    _inherit = 'project.task.type'

    def _can_manage_task_stage(self):
        if (
            self.env.is_superuser()
            or self.env.user.has_group('project.group_project_manager')
            or self.env.user.has_group('daffodil_project_extension.group_project_leader')
        ):
            return True
        group = self.env.ref('dsl_task_timesheet.group_task_type_create', raise_if_not_found=False)
        return bool(group and self.env.user.id in group.users.ids)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._can_manage_task_stage():
            # Allow users to create their own Personal Stages (My Tasks), not shared project stages
            for vals in vals_list:
                is_personal = (
                    not vals.get('project_ids')
                    and not self.env.context.get('default_project_id')
                    and (vals.get('user_id') in (None, False, self.env.uid))
                )
                if not is_personal:
                    raise UserError(_("You are not allowed to create stage. Please contact with system administrator."))
        return super(ProjectTaskType, self).create(vals_list)

    def write(self, values):
        if not self._can_manage_task_stage():
            # Allow users to update their own Personal Stages without assigning them to projects
            is_own_personal = (
                not values.get('project_ids')
                and all(stage.user_id.id == self.env.uid for stage in self)
            )
            if not is_own_personal:
                raise UserError(_("You are not allowed to update stage. Please contact with system administrator."))
        return super(ProjectTaskType, self).write(values)