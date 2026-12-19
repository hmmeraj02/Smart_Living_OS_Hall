# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    @api.depends('unit_amount', 'planned_hour')
    def _get_achievement(self):
        for line in self:
            if line.planned_hour > 0 and line.unit_amount > 0:
                line.achievement = min(round((100.0 * line.unit_amount) / line.planned_hour, 2), 100.0)
            else:
                line.achievement = 0.0

    berp_external_id = fields.Char('berp.external_id')
    general_task = fields.Selection([
        ('general', 'General'),
        ('project', 'Project'),
        ('valueaddition', 'Value Addition')
    ], string="Task Type", default="project")
    achievement = fields.Float("Progress(%)", compute="_get_achievement", store=True, aggregator='avg')
    planned_hour = fields.Float("Planned hour(s)")
    sequence_layer = fields.Float("Sequence", default=0.0)

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        if 'general_task' in fields_list and not self.env.context.get('default_general_task'):
            task_id = vals.get('task_id') or self.env.context.get('default_task_id')
            if task_id:
                task = self.env['project.task'].sudo().browse(task_id).exists()
                if task and task.general_task:
                    vals['general_task'] = task.general_task
            else:
                project_id = vals.get('project_id') or self.env.context.get('default_project_id')
                if project_id:
                    general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
                    val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
                    if general_project and project_id == general_project.id:
                        vals['general_task'] = 'general'
                    elif val_add_project and project_id == val_add_project.id:
                        vals['general_task'] = 'valueaddition'
        return vals

    @api.onchange('general_task')
    def onchange_general_task(self):
        if self.general_task == 'general':
            project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            self.project_id = project_id.id if project_id else False
        elif self.general_task == 'valueaddition':
            project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            self.project_id = project_id.id if project_id else False
        else:
            general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            special_ids = [p.id for p in (general_project, val_add_project) if p]
            if self.project_id and self.project_id.id in special_ids:
                self.project_id = False

    @api.model_create_multi
    def create(self, vals_list):
        general_project = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
        val_add_project = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)

        # Track next sequence_layer per task for auto-numbering
        task_seq_map = {}
        task_ids_needed = {
            v['task_id'] for v in vals_list
            if v.get('task_id') and not v.get('sequence_layer')
        }
        if task_ids_needed:
            existing_lines = self.env['account.analytic.line'].sudo().search([
                ('task_id', 'in', list(task_ids_needed))
            ])
            for existing in existing_lines:
                tid = existing.task_id.id
                current_max = task_seq_map.get(tid, 0.0)
                task_seq_map[tid] = max(current_max, existing.sequence_layer or 0.0)
            for tid in task_ids_needed:
                if tid not in task_seq_map:
                    task_seq_map[tid] = float(
                        len(existing_lines.filtered(lambda l, t=tid: l.task_id.id == t))
                    )

        for values in vals_list:
            # Pure accounting analytic line (no project, no task, no explicit general_task)
            if not values.get('project_id') and not values.get('task_id') and not values.get('general_task'):
                values['general_task'] = False
                continue

            # Inherit general_task from task_id or special project when not explicitly set or mismatched
            if not values.get('general_task') or values.get('general_task') == 'project':
                special_ids = [p.id for p in (general_project, val_add_project) if p]
                task = self.env['project.task'].sudo().browse(values['task_id']).exists() if values.get('task_id') else False
                if task and task.general_task in ('general', 'valueaddition') and (
                    'general_task' not in values
                    or not values.get('project_id')
                    or values.get('project_id') in special_ids
                ):
                    values['general_task'] = task.general_task
                elif values.get('project_id'):
                    if general_project and values['project_id'] == general_project.id:
                        values['general_task'] = 'general'
                    elif val_add_project and values['project_id'] == val_add_project.id:
                        values['general_task'] = 'valueaddition'

            if values.get('general_task') == 'general' and general_project:
                values['project_id'] = general_project.id
            elif values.get('general_task') == 'valueaddition' and val_add_project:
                values['project_id'] = val_add_project.id

            # Auto-increment sequence_layer for timesheets linked to a task
            if values.get('task_id') and not values.get('sequence_layer'):
                tid = values['task_id']
                next_seq = task_seq_map.get(tid, 0.0) + 1.0
                task_seq_map[tid] = next_seq
                values['sequence_layer'] = next_seq

        res = super(AccountAnalyticLine, self).create(vals_list)
        stage = self.env.ref('dsl_task_timesheet.default_project_task_type1', raise_if_not_found=False)
        tasks_to_update = self.env['project.task']
        for line in res:
            if line.task_id:
                tasks_to_update |= line.task_id
                if line.general_task in ['general', 'valueaddition']:
                    task_sudo = line.task_id.sudo()
                    update_vals = {}
                    if task_sudo.general_task != line.general_task:
                        update_vals['general_task'] = line.general_task
                    if stage and not task_sudo.stage_id:
                        update_vals['stage_id'] = stage.id
                    if update_vals:
                        task_sudo.write(update_vals)
        for task in tasks_to_update:
            self.update_task_time(task)
        return res

    def write(self, values):
        if values.get('general_task') == 'general':
            project_id = self.env.ref('dsl_task_timesheet.default_General_project_task', raise_if_not_found=False)
            if project_id:
                values['project_id'] = project_id.id
        elif values.get('general_task') == 'valueaddition':
            project_id = self.env.ref('dsl_task_timesheet.default_value_addition_task', raise_if_not_found=False)
            if project_id:
                values['project_id'] = project_id.id

        previous_tasks = self.mapped('task_id')
        res = super(AccountAnalyticLine, self).write(values)

        if 'task_id' in values or 'planned_hour' in values:
            tasks_to_update = (previous_tasks | self.mapped('task_id')).filtered(lambda t: t)
            for task in tasks_to_update:
                self.update_task_time(task)

        return res

    def unlink(self):
        tasks_to_update = self.mapped('task_id').filtered(lambda t: t)
        res = super(AccountAnalyticLine, self).unlink()
        for task in tasks_to_update:
            self.update_task_time(task)
        return res

    def update_task_time(self, task_id):
        if task_id:
            task_sudo = task_id.sudo()
            if getattr(task_sudo, 'auto_update_planned_hour', False):
                task_sudo.allocated_hours = sum(task_sudo.timesheet_ids.mapped('planned_hour'))