# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DiningCreatePoWizard(models.TransientModel):
    """Wizard: pick a dining vendor and generate a Purchase Order
    pre-filled with all raw materials from the dining order's costing lines."""
    _name = 'dsl.sl.dining.create.po.wizard'
    _description = 'Create Purchase Order Wizard'

    order_id = fields.Many2one(
        'dsl.sl.dining.order',
        string='Dining Order',
        required=True,
        ondelete='cascade',
        readonly=True,
    )

    # Domain is driven by the dining vendor list
    allowed_vendor_ids = fields.Many2many(
        'res.partner',
        string='Allowed Vendors',
    )
    vendor_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        required=True,
        domain="[('id', 'in', allowed_vendor_ids)]",
    )

    # Editable raw-material lines
    line_ids = fields.One2many(
        'dsl.sl.dining.create.po.wizard.line',
        'wizard_id',
        string='Raw Materials',
    )

    # ── Defaults ──
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        # Populate allowed vendors
        vendor_partners = self.env['dsl.sl.dining.vendor'].sudo().search([]).mapped('partner_id')
        res['allowed_vendor_ids'] = [(6, 0, vendor_partners.ids)]

        # Populate raw-material lines from the dining order's costing
        order_id = self.env.context.get('default_order_id')
        if order_id:
            order = self.env['dsl.sl.dining.order'].browse(order_id)
            lines = []
            for costing in order.costing_ids:
                if costing.stock_status != 'available':
                    lines.append((0, 0, {
                        'costing_id': costing.id,
                        'product_id': costing.product_id.id,
                        'quantity': costing.quantity - costing.qty_available,
                        'uom_id': costing.uom_id.id,
                        'cost_price': costing.amount,
                    }))
            res['line_ids'] = lines

        return res

    # ── Action ──
    def action_create_po(self):
        self.ensure_one()
        order = self.order_id

        if not self.line_ids:
            raise UserError(
                'No raw material lines found.\n'
                'Please add at least one raw material line before creating the Purchase Order.'
            )

        # ── Sync wizard lines back to dining order costing ──
        # • Existing products → update quantity & cost_price on the costing record
        # • New products      → create a new costing record
        existing_costing = {c.product_id.id: c for c in order.costing_ids}
        for line in self.line_ids:
            pid = line.product_id.id
            if pid in existing_costing:
                # Update the existing costing with wizard values
                existing_costing[pid].write({
                    'quantity': line.quantity,
                    'amount': line.cost_price,
                })
            else:
                # Genuinely new product — create costing record
                self.env['dsl.sl.dining.order.costing'].create({
                    'parent_id': order.id,
                    'product_id': pid,
                    'quantity': line.quantity,
                    'uom_id': line.uom_id.id,
                    'amount': line.cost_price,
                })

        # ── Build PO lines from all wizard lines ──
        po_lines = []
        for line in self.line_ids:
            po_lines.append((0, 0, {
                'product_id': line.product_id.id,
                'name': line.product_id.display_name,
                'product_qty': line.quantity,
                'product_uom': (
                    line.uom_id.id
                    or line.product_id.uom_po_id.id
                    or line.product_id.uom_id.id
                ),
                'price_unit': line.cost_price,
                'date_planned': fields.Datetime.now(),
            }))

        po = self.env['purchase.order'].create({
            'partner_id': self.vendor_id.id,
            'dining_order_id': order.id,
            'order_line': po_lines,
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Order',
            'res_model': 'purchase.order',
            'res_id': po.id,
            'view_mode': 'form',
            'target': 'current',
        }
