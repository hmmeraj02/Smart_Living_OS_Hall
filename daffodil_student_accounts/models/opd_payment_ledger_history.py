# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class OpdPaymentCollection(models.Model):
    _name = "opd.payment.ledger.history"
    _description = 'Ledger History'
    student_id = fields.Many2one(comodel_name='dsl.student', string='Student')
    company_id = fields.Many2one(comodel_name="res.company", string="Company",default=lambda self: self.env.user.company_id.id)
    user_id = fields.Many2one(comodel_name='res.users', string="Responsible", default=lambda self: self.env.user.id, readonly=True)
    search_date = fields.Date(string='Date', default=lambda self: fields.datetime.now())
    search_datetime = fields.Datetime(string='DateTime', default=lambda self: fields.datetime.now())


