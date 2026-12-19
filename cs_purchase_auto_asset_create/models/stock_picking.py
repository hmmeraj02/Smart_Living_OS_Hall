# -*- coding: utf-8 -*-
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        res = super().button_validate()
        for picking in self.filtered(lambda p: p.purchase_id and p.purchase_id.purchase_type == 'asset'):
            if picking.state == 'done':
                picking.move_line_ids.write({
                    'location_dest_id': picking.location_dest_id.id,
                })
        return res
