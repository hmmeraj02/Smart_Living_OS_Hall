# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProjectStageGroup(models.Model):
    _name = 'project.stage.group'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Project Stages Group"
    _order = 'sequence, id'

    name = fields.Char(string="Name", required=True, tracking=True)
    stages_ids = fields.Many2many(
        'project.task.type', 'project_group_type_rel',
        'group_id', 'type_id', string='Tasks Stages'
    )
    default = fields.Boolean(string="Use as Default", tracking=True)
    sequence = fields.Integer(string="Sequence", default=1)
    project_request_approver_ids = fields.One2many(
        'project.request.approver', 'project_stage_group_id',
        string="Approvers"
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        default_recs = records.filtered('default')
        if default_recs:
            keep = default_recs[-1]
            others = self.sudo().search([('default', '=', True), ('id', '!=', keep.id)])
            if others:
                others.write({'default': False})
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get('default'):
            keep = self[-1]
            others = self.sudo().search([('default', '=', True), ('id', '!=', keep.id)])
            if others:
                others.write({'default': False})
        return res


class ProjectRequestApprover(models.Model):
    _name = 'project.request.approver'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Project Request Approvers"
    _order = 'sequence, id'

    company_id = fields.Many2one(
        'res.company', string="Company",
        default=lambda self: self.env.company
    )
    sequence = fields.Integer(string="Sequence", default=10, tracking=True)
    user_id = fields.Many2one('res.users', string="Approver", required=True, tracking=True)
    note = fields.Char(string="Note", tracking=True)
    project_stage_group_id = fields.Many2one(
        'project.stage.group', string="Stage Group",
        ondelete='cascade', tracking=True
    )
