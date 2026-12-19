# -*- coding: utf-8 -*-
from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_sl_product = fields.Boolean(
        string='Smart Living Product',
        default=False,
        help='If checked, this product can be selected in Smart Living requisitions.',
    )
