# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DiningCreatePoWizardLine(models.TransientModel):
    _name = 'dsl.sl.dining.create.po.wizard.line'
    _description = 'Create PO Wizard Line'

    wizard_id = fields.Many2one(
        'dsl.sl.dining.create.po.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
    )
    # If this line originated from a dining order costing record, keep ref
    costing_id = fields.Many2one(
        'dsl.sl.dining.order.costing',
        string='Costing Line',
        ondelete='set null',
    )

    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        ondelete='restrict',
    )
    quantity = fields.Float(string='Quantity', default=1.0)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    cost_price = fields.Float(string='Cost Price')
    sub_total = fields.Float(
        string='Sub Total',
        compute='_compute_sub_total',
        store=True,
    )

    @api.depends('quantity', 'cost_price')
    def _compute_sub_total(self):
        for rec in self:
            rec.sub_total = rec.quantity * rec.cost_price

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.uom_id = (
                self.product_id.uom_po_id or self.product_id.uom_id
            )
            self.cost_price = self.product_id.standard_price
