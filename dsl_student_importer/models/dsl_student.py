# -*- coding: utf-8 -*-
from odoo import fields, models


class DslStudent(models.Model):
    _inherit = "dsl.student"

    is_alumni = fields.Boolean(
        string="Is Alumni",
        default=False,
        tracking=True,
        help="Indicates whether this student is an alumni graduate."
    )
