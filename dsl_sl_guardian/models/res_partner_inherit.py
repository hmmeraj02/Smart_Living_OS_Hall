# -*- coding: utf-8 -*-
from odoo import models, fields


class ResPartnerGuardian(models.Model):
    _inherit = 'res.partner'

    sl_partner_type = fields.Selection(
        selection_add=[('guardian', 'Guardian')],
        ondelete={'guardian': 'set default'},
    )
