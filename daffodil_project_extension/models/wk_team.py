# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError
from odoo.osv import expression


class WkTeam(models.Model):
    _name = 'wk.team'
    _inherit = ['mail.thread']
    _description = "Project Team"

    name = fields.Char(string="Name", required=True, tracking=True)
    active = fields.Boolean(string="Active", default=True, tracking=True)
    description = fields.Text(string="Description", tracking=True)
    members = fields.Many2many(
        'res.users', 'team_members', 'team_id', 'user_id',
        string='Members',
        help="A group of people with complementary skills required to complete tasks.",
        tracking=True
    )
    manager = fields.Many2one(
        'res.users', string='Manager', required=True,
        default=lambda self: self.env.uid, tracking=True
    )
    project_ids = fields.One2many('project.project', 'wk_team_id', string="Projects")
    extra_project_ids = fields.Many2many(
        'project.project', 'project_teams', 'team_id', 'project_id',
        string="Extra Projects"
    )
    project_count = fields.Integer(string="Projects Count", compute="_compute_project_count")
    parent_id = fields.Many2one(
        'wk.team', string='Parent Team', index=True, ondelete='cascade',
        tracking=True
    )
    child_ids = fields.One2many('wk.team', 'parent_id', string='Child Teams')
    department_id = fields.Many2one(
        'hr.department', string="Department", compute="_compute_department_id",
        store=True, readonly=False, tracking=True
    )

    @api.depends('manager')
    def _compute_department_id(self):
        for record in self:
            employee = record.sudo().manager.employee_id if record.manager else False
            record.department_id = employee.department_id.id if employee and employee.department_id else False

    def _get_team_projects(self):
        self.ensure_one()
        return self.env['project.project'].sudo().search([
            ('active', '=', True),
            ('genera_task_project', '=', False),
            '|',
            ('wk_team_id', '=', self.id),
            ('wk_extra_team_ids', 'in', [self.id]),
        ])

    @api.depends('project_ids', 'project_ids.active', 'extra_project_ids', 'extra_project_ids.active')
    def _compute_project_count(self):
        for record in self:
            record.project_count = len(record._get_team_projects())

    @api.constrains('parent_id')
    def _check_team_recursion(self):
        if not self._check_recursion():
            raise ValidationError(_('Error! You cannot create recursive teams.'))
        return True

    @api.depends('name', 'parent_id.display_name')
    def _compute_display_name(self):
        for team in self:
            names = []
            curr = team
            while curr:
                if curr.name:
                    names.append(curr.name)
                curr = curr.parent_id
            team.display_name = " / ".join(reversed(names))

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain = domain or []
        if name:
            domain = expression.AND([domain, [('name', operator, name)]])
        return self._search(domain, limit=limit, order=order)

    def projects_action(self):
        self.ensure_one()
        projects = self._get_team_projects()
        action = self.env["ir.actions.act_window"]._for_xml_id("project.open_view_project_all")
        action['domain'] = [('id', 'in', projects.ids)]
        action['context'] = {'default_wk_team_id': self.id}
        if len(projects) == 1:
            action['views'] = [(self.env.ref('project.edit_project').id, 'form')]
            action['res_id'] = projects.id
        return action
