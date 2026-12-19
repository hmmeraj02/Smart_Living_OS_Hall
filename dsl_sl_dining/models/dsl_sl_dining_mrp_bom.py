# -*- coding: utf-8 -*-
from odoo import models, fields


class MrpBomDining(models.Model):
    _inherit = 'mrp.bom'

    is_dining = fields.Boolean(
        string='Is Dining',
        default=False,
        help='If enabled, this Bill of Materials will be visible in the Kitchen menu.',
    )
