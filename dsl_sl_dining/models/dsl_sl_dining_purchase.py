# -*- coding: utf-8 -*-
from odoo import models, fields


class PurchaseOrderDining(models.Model):
    """Extend purchase.order with a back-link to the dining order."""
    _inherit = 'purchase.order'

    dining_order_id = fields.Many2one(
        'dsl.sl.dining.order',
        string='Dining Order',
        ondelete='set null',
        index=True,
        copy=False,
    )


class PurchaseOrderLineDining(models.Model):
    """Extend purchase.order.line with a back-link to the costing line."""
    _inherit = 'purchase.order.line'

    dining_costing_id = fields.Many2one(
        'dsl.sl.dining.order.costing',
        string='Dining Costing Line',
        ondelete='set null',
        index=True,
        copy=False,
    )


class StockPickingDining(models.Model):
    """
    On PO receipt validation:
     1. Update costing line cost price from the confirmed PO line unit price.
     2. Recompute menu item cost prices (sum of BoM component costs).
    """
    _inherit = 'stock.picking'

    def button_validate(self):
        result = super().button_validate()
        for picking in self:
            po = picking.purchase_id
            if not (po and po.dining_order_id):
                continue
            dining_order = po.dining_order_id
            # ── Update raw material cost prices from PO line unit prices ──
            for po_line in po.order_line:
                matching = dining_order.costing_ids.filtered(
                    lambda c: c.product_id.id == po_line.product_id.id
                )
                for costing in matching:
                    costing.amount = po_line.price_unit
            # ── Recompute menu item cost prices ──
            dining_order._recompute_menu_item_costs()
        return result
