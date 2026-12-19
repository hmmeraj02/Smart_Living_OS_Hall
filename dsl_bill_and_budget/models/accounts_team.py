# -*- coding: utf-8 -*-

from odoo import models, fields, api, _

class AccountsTeam(models.Model):
    _name = 'accounts.team'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Accounts Team'
    _order = 'name'

    name = fields.Char(string='Team Name', required=True, tracking=True)
    active = fields.Boolean(default=True)
    leader_id = fields.Many2one(
        'res.users',
        string='Team Leader / Manager',
        domain=[('share', '=', False)],
        tracking=True,
    )
    member_ids = fields.Many2many(
        'res.users',
        'accounts_team_user_rel',
        'team_id',
        'user_id',
        string='Accounts Members',
        domain=[('share', '=', False)],
        required=True,
        tracking=True,
        help='Accounts users who can process advances and bills assigned to this team.',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    advance_count = fields.Integer(string='Advances', compute='_compute_team_counts')
    bill_count = fields.Integer(string='Bills', compute='_compute_team_counts')

    def _compute_team_counts(self):
        for team in self:
            team.advance_count = self.env['cost.advance'].search_count([('accounts_team_id', '=', team.id)])
            team.bill_count = self.env['bill.adjustment'].search_count([('accounts_team_id', '=', team.id)])

    def action_open_advances(self):
        self.ensure_one()
        return {
            'name': _('Advances - %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'cost.advance',
            'view_mode': 'list,form',
            'domain': [('accounts_team_id', '=', self.id)],
            'context': {'default_accounts_team_id': self.id},
        }

    def action_open_bills(self):
        self.ensure_one()
        return {
            'name': _('Bills - %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'bill.adjustment',
            'view_mode': 'list,form',
            'domain': [('accounts_team_id', '=', self.id)],
            'context': {'default_accounts_team_id': self.id},
        }

