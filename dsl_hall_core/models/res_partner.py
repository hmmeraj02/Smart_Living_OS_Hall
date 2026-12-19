# -*- coding: utf-8 -*-
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    sl_partner_type = fields.Selection(
        selection_add=[('student', 'Student')],
        ondelete={'student': 'set default'},
    )
