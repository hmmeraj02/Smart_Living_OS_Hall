# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    default_code = fields.Char(string='Code', index=True)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    default_code = fields.Char(string='Code', index=True)


class ProductSupplierinfo(models.Model):
    _inherit = 'product.supplierinfo'

    partner_id = fields.Many2one(
        'res.partner',
        domain="['|', ('is_company', '=', True), '&', ('is_company', '=', False), ('sl_partner_type', '=', 'user')]",
    )
