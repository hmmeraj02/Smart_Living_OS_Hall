# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningOrderCosting(models.Model):
    _name = 'dsl.sl.dining.order.costing'
    _description = 'Dining Order Raw Material Costing'
    _order = 'product_id'

    parent_id = fields.Many2one(
        'dsl.sl.dining.order',
        string='Dining Order',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Raw Material',
        required=True,
        ondelete='restrict',
    )
    quantity = fields.Float(string='Quantity', default=1.0)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    amount = fields.Float(string='Cost Price')
    sub_total = fields.Float(
        string='Sub Total',
        compute='_compute_sub_total',
        store=True,
    )

    # ── Stock Availability ──
    qty_available = fields.Float(
        string='On Hand',
        compute='_compute_stock_status',
        store=False,
        digits=(12, 2),
    )
    stock_status = fields.Selection([
        ('available',   'Available'),
        ('low',         'Low Stock'),
        ('unavailable', 'Unavailable'),
    ], string='Stock Status',
        compute='_compute_stock_status',
        store=False,
    )

    @api.depends('quantity', 'amount')
    def _compute_sub_total(self):
        for rec in self:
            rec.sub_total = rec.quantity * rec.amount

    @api.depends('product_id', 'quantity')
    def _compute_stock_status(self):
        for rec in self:
            if not rec.product_id:
                rec.qty_available = 0.0
                rec.stock_status = 'unavailable'
                continue
            on_hand = rec.product_id.qty_available
            rec.qty_available = on_hand
            needed = rec.quantity or 0.0
            if on_hand >= needed:
                rec.stock_status = 'available'
            elif on_hand > 0:
                rec.stock_status = 'low'
            else:
                rec.stock_status = 'unavailable'

