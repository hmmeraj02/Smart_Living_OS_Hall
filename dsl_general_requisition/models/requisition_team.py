# -*- coding: utf-8 -*-
from odoo import fields, models, _


class RequisitionTeam(models.Model):
    _name = "dsl.requisition.team"
    _description = "Requisition Team"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "sequence, name"

    name = fields.Char(
        string="Team Name",
        required=True,
        tracking=True,
    )
    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(default=True)
    leader_id = fields.Many2one(
        'res.users',
        string="Team Leader (Legacy)",
        required=False,
    )
    member_ids = fields.Many2many(
        'res.users',
        'dsl_requisition_team_user_rel',
        'team_id',
        'user_id',
        string="Team Members",
        domain=[('share', '=', False)],
        required=True,
        tracking=True,
        help="Users who will receive and verify requisitions forwarded to this team after Departmental Approval.",
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
    )
    note = fields.Text(string="Description")
    requisition_count = fields.Integer(
        string="Requisitions",
        compute="_compute_requisition_count",
    )

    def _compute_requisition_count(self):
        for team in self:
            team.requisition_count = self.env['dsl.general.requisition'].search_count([
                ('requisition_team_id', '=', team.id)
            ])

    def action_open_requisitions(self):
        self.ensure_one()
        return {
            'name': _('Requisitions - %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.general.requisition',
            'view_mode': 'list,form',
            'domain': [('requisition_team_id', '=', self.id)],
            'context': {'default_requisition_team_id': self.id},
        }
