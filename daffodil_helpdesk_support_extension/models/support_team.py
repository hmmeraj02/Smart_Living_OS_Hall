# -*- coding: utf-8 -*-
from datetime import datetime
from markupsafe import Markup
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class SupportTeam(models.Model):
    _inherit = "support.team"
    _description = "Support Teams"

    team_leader = fields.Many2one('res.users', string="Team Leader", domain=[('share', '=', False)])
    user_id = fields.Many2one('res.users', string="Responsible", domain=[('share', '=', False)])
    team_member = fields.Many2many(
        'res.users', 'res_user_rel', 'support_team_id', 'user_id',
        string="Team Member", domain=[('share', '=', False)]
    )

    support_ticket_type_ids = fields.Many2many('support.ticket.type', 'support_team_support_ticket_type_rel', 'support_team_id', 'support_ticket_type_id', 'Support Ticket Types')
    note = fields.Text(string="Description")


class TeamForward(models.TransientModel):
    _inherit = "team.forward"
    _description = "Team Forward"

    user_id = fields.Many2one(
        "res.users",
        string="Forwarded by",
        default=lambda self: self.env.user,
        readonly=True,
    )
    team_id = fields.Many2one("support.team", string="Previous Team", readonly=True)
    new_team_id = fields.Many2one("support.team", string="Forwarding To", required=True)
    ticket_id = fields.Many2one("support.ticket", string="Support Ticket", readonly=True)
    ticket_ids = fields.Many2many(
        "support.ticket",
        "team_forward_support_ticket_rel",
        "wizard_id",
        "ticket_id",
        string="Selected Tickets",
    )
    ticket_count = fields.Integer(string="Selected Tickets Count", compute="_compute_ticket_count")
    is_bulk = fields.Boolean(string="Is Bulk Forward", compute="_compute_ticket_count")

    @api.depends("ticket_ids")
    def _compute_ticket_count(self):
        for rec in self:
            count = len(rec.ticket_ids)
            rec.ticket_count = count
            rec.is_bulk = count > 1

    @api.model
    def default_get(self, fields_list):
        result = models.TransientModel.default_get(self, fields_list)
        active_ids = self.env.context.get("active_ids") or (
            [self.env.context["active_id"]] if self.env.context.get("active_id") else []
        )
        if active_ids:
            tickets = self.env["support.ticket"].browse(active_ids).exists()
            if tickets:
                teams = tickets.mapped("team_id") or tickets.mapped("support_team_id")
                single_team = teams if len(teams) == 1 else False
                result.update({
                    "ticket_id": tickets[0].id,
                    "ticket_ids": [(6, 0, tickets.ids)],
                    "team_id": single_team.id if single_team else False,
                    "user_id": self.env.user.id,
                })
        return result

    def forward_team(self):
        self.ensure_one()
        fallback_ids = self.env.context.get("active_ids") or (
            [self.env.context["active_id"]] if self.env.context.get("active_id") else []
        )
        tickets = self.ticket_ids or self.ticket_id or self.env["support.ticket"].browse(fallback_ids).exists()
        if not tickets:
            raise UserError(_("Please select at least one support ticket to forward."))

        # Ensure the current user has permission to modify the selected tickets before forwarding
        tickets.check_access("write")

        if not self.new_team_id:
            raise UserError(_("Please select a destination team in 'Forwarding To'."))

        if len(tickets) == 1:
            if tickets.is_ticket_closed:
                raise UserError(_("Closed tickets cannot be forwarded."))
            previous_team = tickets.team_id or self.team_id or tickets.support_team_id[:1]
            if previous_team and previous_team == self.new_team_id:
                raise UserError(_("This ticket is already assigned to team '%s'.", self.new_team_id.display_name))

        open_tickets = tickets.filtered(lambda t: not t.is_ticket_closed)
        if not open_tickets:
            raise UserError(_("Selected ticket(s) are already closed and cannot be forwarded."))

        eligible_tickets = open_tickets.filtered(
            lambda t: (t.team_id or t.support_team_id[:1]) != self.new_team_id
        )
        if not eligible_tickets:
            raise UserError(
                _("All selected open ticket(s) are already assigned to team '%s'.", self.new_team_id.display_name)
            )

        # Reassign each eligible ticket to the new team with sudo + context bypass so restricted
        # hall users can hand off tickets to another hall's team without post-write rule failure.
        for ticket in eligible_tickets:
            previous_team = ticket.team_id or self.team_id or ticket.support_team_id[:1]
            ticket_sudo = ticket.sudo().with_context(allow_team_forward=True)
            ticket_sudo.write({
                "team_id": self.new_team_id.id,
            })

            ticket_sudo.message_post(
                body=Markup(
                    _("Ticket forwarded from <b>%(from_team)s</b> to <b>%(to_team)s</b> by <b>%(user)s</b>.")
                ) % {
                    "from_team": previous_team.display_name if previous_team else _("Unassigned"),
                    "to_team": self.new_team_id.display_name,
                    "user": self.env.user.display_name,
                },
                subtype_xmlid="mail.mt_note",
            )

            ticket_sudo.send_email_to_team_members(ticket_sudo, self.new_team_id, previous_team)

        return self.env["ir.actions.actions"]._for_xml_id("bi_website_support_ticket.action_support_ticket")

