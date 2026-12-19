# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
from odoo import http
from odoo.http import request
from datetime import datetime
import calendar, math, re, io, base64, os, json, werkzeug

import logging
_logger = logging.getLogger(__name__)


class StudentAccountPaymentCollectionAccess(models.Model):
    _name = "opd.payment.collection.access"
    _description = "Payment Collection Access"
    _rec_name = "code"
    _order = "code desc"

    user_id = fields.Many2one(comodel_name='res.users', string="Responsible")
    code = fields.Char(string="Code", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    active = fields.Boolean(string="Active", default=True)
    note = fields.Text(string="Note")
    payment_collection_access_line_ids = fields.One2many("opd.payment.collection.access.line", "payment_collection_access_id", string="Payment Collection Access Details")
    state = fields.Selection(
        [
            ('submit', 'Draft'),
            ('validate', 'Validated'),
        ],
        string="State",
        default="submit"
    )

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Code already exists!'),
    ]

    @api.model
    def create(self, vals):
        vals['code'] = self.env['ir.sequence'].next_by_code('opd.payment.collection.access')
        res = super(StudentAccountPaymentCollectionAccess, self).create(vals)
        return res

    def action_validate(self):
        for line in self:
            line.state = 'validate'

    def action_cancel(self):
        for line in self:
            line.state = 'submit'


class StudentAccountPaymentCollectionAccessLine(models.Model):
    _name = "opd.payment.collection.access.line"
    _description = "Payment Collection Access Line"

    payment_collection_access_id = fields.Many2one(comodel_name='opd.payment.collection.access', string="Payment Collection Access Details")
    journal_id = fields.Many2one('account.journal', string='Journal')
    journal_concern_ids = fields.Many2many('opd.payment.journal.concern', 'payment_collection_access_line_id', string='Journal Concern')
    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    active = fields.Boolean(string="Active", default=True)
    default_active = fields.Boolean(string='Default', default=False)
    note = fields.Text(string="Note")
    state = fields.Selection(
        [
            ('submit', 'Draft'),
            ('validate', 'Validated'),
        ],
        string="State",
        default="submit"
    )

    @api.model
    def create(self, vals):
        payment_collection_access_id = False
        if 'payment_collection_access_id' in vals.keys():
            payment_collection_access_id = vals['payment_collection_access_id']
        payment_collection_access_exist = self.env['opd.payment.collection.access.line'].search([
            ('payment_collection_access_id', '=', payment_collection_access_id),
            ('default_active', '=', True)
        ])
        if not payment_collection_access_exist:
            vals['default_active'] = True
        else:
            if 'default_active' in vals.keys():
                if vals['default_active'] == True:
                    for item in payment_collection_access_exist:
                        item.write({
                            'default_active': False
                        })
                    vals['default_active'] = True

        res = super(StudentAccountPaymentCollectionAccessLine, self).create(vals)
        return res

    def write(self, vals):
        payment_collection_access_id = self.payment_collection_access_id.id
        if 'payment_collection_access_id' in vals.keys():
            payment_collection_access_id = vals['payment_collection_access_id']
        payment_collection_access_exist = self.env['opd.payment.collection.access.line'].search([
            ('payment_collection_access_id', '=', payment_collection_access_id),
            ('default_active', '=', True)
        ])
        if not payment_collection_access_exist:
            vals['default_active'] = True
        else:
            if 'default_active' in vals.keys():
                if vals['default_active'] == True:
                    for item in payment_collection_access_exist:
                        item.write({
                            'default_active': False
                        })
                    vals['default_active'] = True

        res = super(StudentAccountPaymentCollectionAccessLine, self).write(vals)
        return res


