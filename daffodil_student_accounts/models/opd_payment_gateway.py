# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
from odoo import http
from odoo.http import request
from datetime import datetime
import calendar, math, re, io, base64, os, json, werkzeug

import logging
_logger = logging.getLogger(__name__)


class StudentAccountGateway(models.Model):
    _name = "opd.payment.gateway"
    _description = "DSL Payment Gateway"
    _rec_name = "code"
    _order = "code desc"

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Text(string="Note")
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
        ('code_unique', 'unique(code)', 'Code already exists!'),
    ]


    @api.model
    def create(self, vals):
        vals['code'] = self.env['ir.sequence'].next_by_code('opd.payment.gateway')
        res = super(StudentAccountGateway, self).create(vals)
        return res


    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'

