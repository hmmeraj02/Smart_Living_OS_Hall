# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.osv import expression


class HREmployeeInherit(models.Model):
    _inherit = 'hr.employee'

    project_count = fields.Integer('Project Count', compute="_get_project_count")
    task_count = fields.Integer('Task Count', compute="_get_task_count")
    timesheet_count = fields.Integer('Timesheet Count', compute="_get_timesheet_count")

    def _get_employee_project_domain(self, user):
        if not user:
            return [('id', '=', False)]
        Project = self.env['project.project']
        or_domains = [
            [('message_partner_ids', 'in', [user.partner_id.id])],
            [('user_id', '=', user.id)],
            [('create_uid', '=', user.id)],
        ]
        if 'members' in Project._fields:
            or_domains.append([('members', 'in', [user.id])])
        if 'wk_team_id' in Project._fields:
            or_domains.append([('wk_team_id.manager', '=', user.id)])
            or_domains.append([('wk_team_id.members', 'in', [user.id])])
        if 'wk_extra_team_ids' in Project._fields:
            or_domains.append([('wk_extra_team_ids.manager', '=', user.id)])
            or_domains.append([('wk_extra_team_ids.members', 'in', [user.id])])
        return expression.AND([
            [('genera_task_project', '=', False)],
            expression.OR(or_domains),
        ])

    def _get_task_count(self):
        for item in self:
            if item.user_id:
                item.task_count = self.env['project.task'].search_count([('user_ids', 'in', [item.user_id.id])])
            else:
                item.task_count = 0

    def _get_timesheet_count(self):
        if not self.ids:
            for item in self:
                item.timesheet_count = 0
            return
        grouped = self.env['account.analytic.line']._read_group(
            [('employee_id', 'in', self.ids), ('project_id', '!=', False)],
            groupby=['employee_id'],
            aggregates=['__count'],
        )
        count_map = {emp.id: count for emp, count in grouped}
        for item in self:
            item.timesheet_count = count_map.get(item.id, 0)

    def _get_project_count(self):
        Project = self.env['project.project']
        for item in self:
            if item.user_id:
                item.project_count = Project.search_count(self._get_employee_project_domain(item.user_id))
            else:
                item.project_count = 0

    def project_view(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("project.open_view_project_all")
        action['domain'] = self._get_employee_project_domain(self.user_id)
        return action

    def task_view(self):
        self.ensure_one()
        domain = [('user_ids', 'in', [self.user_id.id])] if self.user_id else [('id', '=', False)]
        action = {
            'name': _('%s - Tasks', self.name),
            'view_mode': 'kanban,list,form',
            'res_model': 'project.task',
            'type': 'ir.actions.act_window',
            'domain': domain,
        }
        return action

    def timesheet_view(self):
        self.ensure_one()
        domain = [('employee_id', '=', self.id), ('project_id', '!=', False)]
        action = {
            'name': _('%s - Timesheets', self.name),
            'view_mode': 'list,form',
            'res_model': 'account.analytic.line',
            'type': 'ir.actions.act_window',
            'domain': domain,
        }
        return action

    def timesheet_correction(self):
        for emp in self:
            if not emp.user_id:
                continue
            all_timesheets = self.env['account.analytic.line'].sudo().search([('employee_id', '=', emp.id)])
            for ts in all_timesheets:
                if not ts.user_id:
                    ts.user_id = emp.user_id.id
                if ts.task_id and not ts.task_id.user_ids:
                    ts.task_id.user_ids = [(4, emp.user_id.id)]