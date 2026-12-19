# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningOrderLine(models.Model):
    """One line per menu item in a Dining Order."""
    _name = 'dsl.sl.dining.order.line'
    _description = 'Dining Order Menu Item Line'
    _order = 'id'

    order_id = fields.Many2one(
        'dsl.sl.dining.order',
        string='Dining Order',
        required=True,
        ondelete='cascade',
        index=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Menu Item',
        required=True,
        ondelete='restrict',
    )
    quantity = fields.Float(string='Quantity', default=1.0)
    served_qty = fields.Float(string='Served Qty', default=0.0)

    # Populated automatically when costing_ids is (re)computed;
    # also updated after PO receipt by _recompute_menu_item_costs().
    cost_price = fields.Float(
        string='Cost Price',
        help='Sum of (BoM component qty × component cost price) for this menu item.',
    )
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
    ], string='Status',
        compute='_compute_stock_status',
        store=False,
    )

    @api.depends('quantity', 'cost_price')
    def _compute_sub_total(self):
        for rec in self:
            rec.sub_total = rec.quantity * rec.cost_price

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
