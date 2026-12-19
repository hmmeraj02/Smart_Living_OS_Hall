# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

import logging
_logger = logging.getLogger(__name__)

class support_ticket_type_2(models.Model):
    _name = 'support.ticket.type.2'
    _description = "Support Ticket Type 2"

    name = fields.Char('Ticket Name')
