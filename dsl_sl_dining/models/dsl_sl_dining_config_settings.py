# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dining_subsidy_product_id = fields.Many2one(
        'product.product',
        string='Dining Subsidy Product',
        help='Product used as the invoice line for subsidy deductions.',
        config_parameter='dsl_sl_dining.subsidy_product_id',
    )
