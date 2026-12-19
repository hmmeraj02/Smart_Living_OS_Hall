# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class SupportTicketType(models.Model):
    _inherit = "support.ticket.type"
    _description = "Support Ticket Types"

    support_team_ids = fields.Many2many('support.team', 'support_ticket_type_support_team_rel', 'support_ticket_type_id', 'support_team_id', 'Support Teams')
    note = fields.Text(string="Description")

