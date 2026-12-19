# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlCoreRequisitionLine(models.Model):
    _name = 'dsl.sl.core.requisition.line'
    _description = 'Smart Living Core Requisition Line'

    requisition_id = fields.Many2one(
        'dsl.sl.core.requisition',
        string='Requisition',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        domain="[('is_sl_product', '=', True)]",
    )
    quantity = fields.Float(string='Quantity', default=1.0, required=True)
    note = fields.Char(string='Note')
