# -*- coding: utf-8 -*-
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    sl_partner_type = fields.Selection(
        selection=[('user', 'User')],
        string='SL Partner Type',
        default='user',
        help='Smart Living partner type classification.',
    )
