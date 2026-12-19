# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlProductAmount(models.Model):
    _name = 'dsl.sl.product.amount'
    _description = 'Dining Menu Product Amount'
    _order = 'product_id'

    parent_id = fields.Many2one(
        'dsl.sl.dining.menu',
        string='Menu',
        required=True,
        ondelete='cascade',
    )

    # ── Domain helper: only products that exist in the menu's food lines ──
    available_food_product_ids = fields.Many2many(
        'product.product',
        related='parent_id.available_food_product_ids',
        string='Available Food Products',
    )

    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        ondelete='restrict',
        domain="[('id', 'in', available_food_product_ids)]",
    )

    # ── Quantity: auto-computed by summing food quantities for this product ──
    quantity = fields.Float(
        string='Total Quantity',
        compute='_compute_quantity',
        store=True,
    )
    amount = fields.Float(string='Cost Price')
    profit = fields.Float(string='Profit')
    sub_total = fields.Float(
        string='Sub Total',
        compute='_compute_sub_total',
        store=True,
    )

    # ── Computed ──
    @api.depends(
        'product_id',
        'parent_id.line_ids.food_line_ids.product_id',
        'parent_id.line_ids.food_line_ids.quantity',
    )
    def _compute_quantity(self):
        for rec in self:
            if not rec.product_id or not rec.parent_id:
                rec.quantity = 0.0
                continue
            total = 0.0
            for line in rec.parent_id.line_ids:
                for food in line.food_line_ids:
                    if food.product_id == rec.product_id:
                        total += food.quantity
            rec.quantity = total

    @api.depends('quantity', 'amount')
    def _compute_sub_total(self):
        for rec in self:
            rec.sub_total = rec.quantity * rec.amount
