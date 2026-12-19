# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    product_tmpl_id = fields.Many2one(
        'product.template',
        related='product_id.product_tmpl_id',
        string="Product Template",
        store=True,
        index=True,
    )
    unit_price_inc_tax = fields.Float(
        string="Unit Price (Inc. VAT & AIT)",
        compute="_compute_vat_ait_unit_price",
        digits='Product Price',
    )
    bill_status = fields.Selection([
        ('paid', 'Paid'),
        ('invoiced', 'Invoiced'),
        ('waiting', 'Waiting Bills'),
        ('draft', 'Draft'),
    ], string="Bill Status", compute="_compute_line_bill_status")

    @api.depends(
        'price_total', 'price_subtotal', 'product_qty', 'price_unit',
        'order_id.vat_rate', 'order_id.vat_type',
        'order_id.ait_rate', 'order_id.ait_type',
    )
    def _compute_vat_ait_unit_price(self):
        for line in self:
            if line.product_qty:
                total_with_tax = line.price_total or 0.0
                order = line.order_id
                if order:
                    base = line.price_subtotal or 0.0
                    if order.vat_rate > 0 and order.vat_type == 'excluded':
                        total_with_tax += base * (order.vat_rate / 100.0)
                    if order.ait_rate > 0 and order.ait_type == 'excluded':
                        total_with_tax += base * (order.ait_rate / 100.0)
                line.unit_price_inc_tax = total_with_tax / line.product_qty
            else:
                line.unit_price_inc_tax = line.price_unit

    @api.depends(
        'order_id.invoice_status',
        'qty_invoiced',
        'product_qty',
        'invoice_lines.move_id.state',
        'invoice_lines.move_id.payment_state',
    )
    def _compute_line_bill_status(self):
        for line in self:
            bills = line.invoice_lines.mapped('move_id').filtered(
                lambda m: m.move_type == 'in_invoice' and m.state != 'cancel'
            )
            posted_bills = bills.filtered(lambda m: m.state == 'posted')
            if posted_bills and all(m.payment_state in ('paid', 'in_payment') for m in posted_bills):
                line.bill_status = 'paid'
            elif posted_bills or (line.qty_invoiced >= line.product_qty and line.product_qty > 0):
                line.bill_status = 'invoiced'
            elif bills.filtered(lambda m: m.state == 'draft'):
                line.bill_status = 'draft'
            elif line.order_id.invoice_status == 'to invoice':
                line.bill_status = 'waiting'
            else:
                line.bill_status = 'draft'
