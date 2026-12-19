# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
from odoo import http
from odoo.http import request
from datetime import datetime
import calendar, math, re, io, base64, os, json, werkzeug

import logging
_logger = logging.getLogger(__name__)


class StudentAccountPaymentJournalConcern(models.Model):
    _name = "opd.payment.journal.concern"
    _description = "Payment Collection Access"

    name = fields.Char(string="Name", required=True)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Text(string="Note")
    payment_collection_access_line_id = fields.Many2one(comodel_name='opd.payment.collection.access.line', string="Payment Collection Access")
    state = fields.Selection(
        [
            ('submit', 'Draft'),
            ('validate', 'Validated'),
        ],
        string="State",
        default="submit"
    )

    _sql_constraints = [
        ('name_unique', 'unique(name)', 'Name already exists!'),
    ]


    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'