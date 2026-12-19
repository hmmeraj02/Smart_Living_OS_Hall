# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_asset_purchase = fields.Boolean(string='Asset Purchase')


class ProductProduct(models.Model):
    _inherit = 'product.product'

    is_asset_purchase = fields.Boolean(
        related='product_tmpl_id.is_asset_purchase',
        string='Asset Purchase',
        readonly=False,
    )
