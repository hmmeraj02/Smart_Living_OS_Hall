# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    hall_receipt_tagline = fields.Char(
        string="Receipt Tagline",
        default="Hall Management System",
        help="Shown under the company name on the hall money receipt.",
    )
