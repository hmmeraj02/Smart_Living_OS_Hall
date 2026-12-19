# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

class ReceiveWizard(models.TransientModel):
    _name = "dsl.general.requisition.receive.wizard"
    _description = "Receive from Store Wizard"

    requisition_id = fields.Many2one('dsl.general.requisition', string="Requisition", required=True, readonly=True)
    line_ids = fields.One2many('dsl.general.requisition.receive.wizard.line', 'wizard_id', string="Receive Lines")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('default_requisition_id'):
            req = self.env['dsl.general.requisition'].browse(self.env.context['default_requisition_id'])
            lines = []
            for line in req.line_ids:
                remaining = line.qty_required - line.qty_received
                if remaining > 0:
                    lines.append((0, 0, {
                        'requisition_line_id': line.id,
                        'product_id': line.product_id.id,
                        'qty_required': line.qty_required,
                        'qty_already_received': line.qty_received,
                        'qty_remaining': remaining,
                        'qty_to_receive': remaining,
                        'uom_id': line.uom_id.id,
                    }))
            res['line_ids'] = lines
        return res

    def action_receive(self):
        """Create an incoming stock.picking (receipt) into the central location and update qty_received."""
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No products to receive."))

        req = self.requisition_id

        # Find a receipt picking type for the company
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'incoming'),
            ('warehouse_id.company_id', '=', req.company_id.id)
        ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([('code', '=', 'incoming')], limit=1)
        if not picking_type:
            raise UserError(_("No incoming picking type found. Please configure a Receipt operation type."))

        # Supplier/virtual location
        supplier_location = self.env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
        if not supplier_location:
            supplier_location = self.env['stock.location'].search([('usage', '=', 'supplier')], limit=1)
        if not supplier_location:
            raise UserError(_("No supplier location found. Please configure stock locations."))

        # Create the receipt picking: Supplier -> Central Location
        picking_vals = {
            'partner_id': req.employee_id.user_id.partner_id.id if req.employee_id.user_id else False,
            'picking_type_id': picking_type.id,
            'location_id': supplier_location.id,
            'location_dest_id': req.source_location_id.id,
            'origin': req.name,
            'company_id': req.company_id.id,
        }
        picking = self.env['stock.picking'].create(picking_vals)

        for line in self.line_ids.filtered(lambda l: l.qty_to_receive > 0):
            if line.qty_to_receive > line.qty_remaining:
                raise UserError(_("Cannot receive more than remaining quantity for %s") % line.product_id.name)

            self.env['stock.move'].create({
                'name': _('%s - Receive') % req.name,
                'product_id': line.product_id.id,
                'product_uom_qty': line.qty_to_receive,
                'product_uom': line.uom_id.id,
                'picking_id': picking.id,
                'location_id': supplier_location.id,
                'location_dest_id': req.source_location_id.id,
                'origin': req.name,
                'company_id': req.company_id.id,
            })

            # Update qty_received on the requisition line
            line.requisition_line_id.qty_received += line.qty_to_receive

        # Confirm and assign the picking
        picking.action_confirm()
        picking.action_assign()

        # Automatically validate the picking in Odoo 18
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            wiz_model = self.env[result['res_model']]
            wiz = wiz_model.browse(result.get('res_id')) if result.get('res_id') else wiz_model.create({'pick_ids': [(4, picking.id)]})
            wiz.process()

        # Re-compute totals on requisition and transition to 'received' (Received from Store)
        req._compute_totals()
        if req.state in ['dept_approved', 'received']:
            req.write({
                'state': 'received',
                'issue_date': fields.Date.context_today(self) if not req.issue_date else req.issue_date,
            })


class ReceiveWizardLine(models.TransientModel):
    _name = "dsl.general.requisition.receive.wizard.line"
    _description = "Receive from Store Wizard Line"

    wizard_id = fields.Many2one('dsl.general.requisition.receive.wizard', string="Wizard", required=True, ondelete='cascade')
    requisition_line_id = fields.Many2one('dsl.general.requisition.line', string="Requisition Line", required=True)
    product_id = fields.Many2one('product.product', string="Product", readonly=True)
    qty_required = fields.Float(string="Qty Required", readonly=True)
    qty_already_received = fields.Float(string="Already Received", readonly=True)
    qty_remaining = fields.Float(string="Remaining", readonly=True)
    qty_to_receive = fields.Float(string="Qty to Receive", required=True)
    uom_id = fields.Many2one('uom.uom', string="UoM", readonly=True)
