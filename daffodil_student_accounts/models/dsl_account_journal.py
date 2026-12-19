# -*- coding: utf-8 -*-
from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re


class DslPaymentJournal(models.Model):
    _inherit = "account.journal"
    erp_code = fields.Char(string='ERP Journal Name')
