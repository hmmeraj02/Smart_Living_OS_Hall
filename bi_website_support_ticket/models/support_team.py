# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

import logging
_logger = logging.getLogger(__name__)



class SupportTeam(models.Model):

    _name = "support.team"   
    _inherit = ['mail.alias.mixin', 'mail.thread']
    _description = "Support Team"    

    name = fields.Char('Helpdesk Team', translate=True)

    user_id = fields.Many2one('res.users',string="Responsible")
    parent_team_id = fields.Many2one('support.team',string="Parent Team")
    team_member = fields.Many2many('res.users','res_user_rel','support_team_id','user_id',string="Team Member")
    level = fields.Selection([('s_level_1','Level 1'),('s_level_2','Level 2'),('s_level_3','Level 3')])
    team_leader = fields.Many2one('res.users',string="Team Leader")
    
    ticket_id = fields.Many2one('support.ticket', string="Helpdesk Team")

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values['alias_model_id'] = self.env['ir.model']._get('support.ticket').id
        if self.id:
            defaults = safe_eval(self.alias_defaults or "{}")
            defaults['support_team_id'] = self.id
            values['alias_defaults'] = defaults
        return values

    def get_alias_values(self):
        defaults = safe_eval(self.alias_defaults or "{}")
        defaults['support_team_id'] = self.id
        return {'alias_defaults': defaults}

    def get_alias_model_name(self, vals):
        return 'support.ticket'


class TeamForward(models.TransientModel):
    _name = "team.forward"
    _description = "Team Forward"

    @api.model 
    def default_get(self, fields): 
        result = super(TeamForward, self).default_get(fields)
        suport_ticket_id = self.env['support.ticket'].browse(self._context.get('active_id'))
        result['ticket_id'] = suport_ticket_id.id
        result['team_id'] = suport_ticket_id.support_team_id.id
        result['user_id'] = self.env.user.id
        return result


    user_id = fields.Many2one("res.users", "Forwarded by")
    team_id = fields.Many2one('support.team', "Previous Team")
    new_team_id = fields.Many2one('support.team', "Forwarding To")
    ticket_id = fields.Many2one("support.ticket", "Support Ticket")

    def forward_team(self):
        support_ticket_id = self.env['support.ticket'].browse(self._context.get('active_id'))
        team_id = support_ticket_id.support_team_id
        user_id = self.env.user.id

        support_ticket_id.support_team_id = self.new_team_id

        support_ticket_id.send_email_to_team_members(support_ticket_id, self.new_team_id, team_id)

        return self.env.ref('bi_website_support_ticket.action_support_ticket').read()[0]