# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string='Purchase Order Line',
        copy=False,
        readonly=True,
    )

    def action_view_purchase_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Order',
            'res_model': 'purchase.order',
            'view_mode': 'form',
            'res_id': self.purchase_order_id.id,
            'target': 'current',
        }
