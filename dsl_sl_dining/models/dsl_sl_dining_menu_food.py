# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningMenuFood(models.Model):
    _name = 'dsl.sl.dining.menu.food'
    _description = 'Dining Menu Food Item'
    _order = 'product_id'

    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        ondelete='restrict',
    )
    parent_id = fields.Many2one(
        'dsl.sl.dining.menu.line',
        string='Menu Line',
        required=True,
        ondelete='cascade',
    )

    quantity = fields.Float(string='Quantity', default=1.0)

    # ── Override CRUD to sync parent menu's product amount lines ──

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_parent_product_amounts()
        return records

    def write(self, vals):
        result = super().write(vals)
        # Sync if product or quantity changed
        if 'product_id' in vals or 'quantity' in vals:
            self._sync_parent_product_amounts()
        return result

    def unlink(self):
        # Collect menus before deletion
        menus = self.mapped('parent_id.parent_id')
        result = super().unlink()
        menus._sync_product_amounts()
        return result

    def _sync_parent_product_amounts(self):
        """Trigger sync on the grandparent dsl.sl.dining.menu records."""
        menus = self.mapped('parent_id.parent_id')
        menus._sync_product_amounts()
