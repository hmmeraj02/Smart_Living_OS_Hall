# -*- coding: utf-8 -*-
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CentralRequisitionPoWizard(models.TransientModel):
    _name = "dsl.central.requisition.po.wizard"
    _description = "Generate PO Number & Prepare Purchase Order from Requisition"

    general_requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string="Main Requisition",
        readonly=True,
    )
    central_requisition_id = fields.Many2one(
        'dsl.central.requisition',
        string="Central Requisition",
        readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string="Vendor",
        help="Select the Vendor to prepare the Purchase Order for.",
    )
    partner_ids = fields.Many2many(
        'res.partner',
        'dsl_req_po_wiz_partner_rel',
        'wizard_id',
        'partner_id',
        string="Additional Vendors (Optional)",
        help="Optional: Select multiple vendors if preparing separate POs.",
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
    )
    line_ids = fields.One2many(
        'dsl.central.requisition.po.wizard.line',
        'wizard_id',
        string="Pending Items to Purchase",
    )

    def action_create_po(self):
        self.ensure_one()
        vendors = self.partner_id | self.partner_ids
        if not vendors:
            raise UserError(_("Please select a Vendor before generating the Purchase Order."))
        if not self.line_ids:
            raise UserError(_("No products selected to prepare a Purchase Order."))

        req = self.general_requisition_id or self.central_requisition_id
        company = (req.company_id if req else False) or self.company_id or self.env.company

        picking_type = False
        if req and req.source_location_id:
            picking_type = self.env['stock.picking.type'].sudo().search([
                ('code', '=', 'incoming'),
                ('default_location_dest_id', '=', req.source_location_id.id),
                ('warehouse_id.company_id', '=', company.id),
            ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].sudo().search([
                ('code', '=', 'incoming'),
                ('warehouse_id.company_id', '=', company.id),
            ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].sudo().search([
                ('code', '=', 'incoming'),
            ], limit=1)

        created_pos = self.env['purchase.order']
        for vendor in vendors:
            po_num = self.env['ir.sequence'].next_by_code('dsl.requisition.po.number') or _('PO/REQ/0001')
            po_vals = {
                'partner_id': vendor.id,
                'origin': req.name if req else _('Requisition'),
                'company_id': company.id,
                'po_official_number': po_num,
                'requisition_po_stage': 'po_prepared',
                'po_prepared_by_id': self.env.user.id,
                'po_prepared_date': fields.Datetime.now(),
            }
            if self.general_requisition_id:
                po_vals['general_requisition_id'] = self.general_requisition_id.id
                if self.general_requisition_id.requisition_team_id:
                    po_vals['requisition_team_id'] = self.general_requisition_id.requisition_team_id.id
            elif self.env.user._get_default_requisition_team():
                po_vals['requisition_team_id'] = self.env.user._get_default_requisition_team()
            if picking_type:
                po_vals['picking_type_id'] = picking_type.id

            po = self.env['purchase.order'].create(po_vals)
            created_pos |= po

            for line in self.line_ids:
                if line.quantity <= 0:
                    continue
                product = (
                    line.product_id
                    or (line.general_line_id.product_id if line.general_line_id else False)
                    or (line.central_line_id.product_id if line.central_line_id else False)
                )
                uom = (
                    line.uom_id
                    or (line.general_line_id.uom_id if line.general_line_id else False)
                    or (line.central_line_id.uom_id if line.central_line_id else False)
                    or product.uom_po_id
                    or product.uom_id
                )
                po_line_vals = {
                    'order_id': po.id,
                    'product_id': product.id,
                    'name': product.display_name or product.name,
                    'product_qty': line.quantity,
                    'product_uom': uom.id,
                    'price_unit': line.price_unit,
                    'date_planned': fields.Datetime.now(),
                }
                if line.general_line_id:
                    po_line_vals['general_requisition_line_id'] = line.general_line_id.id
                po_line = self.env['purchase.order.line'].create(po_line_vals)

                if line.general_line_id:
                    line.general_line_id.sudo().write({
                        'purchase_order_id': po.id,
                        'purchase_line_id': po_line.id,
                    })
                if line.central_line_id:
                    line.central_line_id.write({
                        'purchase_order_id': po.id,
                        'purchase_line_id': po_line.id,
                        'selected': False,
                    })

            po.message_post(
                body=Markup(_(
                    "Official PO Number <b>%s</b> generated and Purchase Order prepared by <b>%s</b>. "
                    "Awaiting PO Approvals (Level 1 → Level 2)."
                )) % (po_num, self.env.user.display_name)
            )

        if self.general_requisition_id:
            if self.general_requisition_id.state in ('ci_approved', 'open_pending', 'rfq_comparison', 'quotation_approved'):
                self.general_requisition_id.sudo().write({'state': 'po_processing'})
            po_summary = ', '.join(f"{p.po_official_number or p.name} ({p.partner_id.display_name})" for p in created_pos)
            self.general_requisition_id.message_post(
                body=Markup(_(
                    "Purchase Order prepared by <b>%s</b>: <b>%s</b>. Awaiting PO Approvals."
                )) % (self.env.user.display_name, po_summary)
            )

        action = self.env.ref('purchase.purchase_rfq').sudo().read()[0]
        if len(created_pos) > 1:
            action['domain'] = [('id', 'in', created_pos.ids)]
            action['name'] = _('Purchase Orders - %s') % (req.name if req else '')
        elif created_pos:
            action['views'] = [(self.env.ref('purchase.purchase_order_form').id, 'form')]
            action['res_id'] = created_pos.id
        return action


class CentralRequisitionPoWizardLine(models.TransientModel):
    _name = "dsl.central.requisition.po.wizard.line"
    _description = "Create Purchase Order Line"

    wizard_id = fields.Many2one(
        'dsl.central.requisition.po.wizard',
        string="Wizard",
        required=True,
        ondelete='cascade',
    )
    general_line_id = fields.Many2one(
        'dsl.general.requisition.line',
        string="Main Requisition Line",
    )
    central_line_id = fields.Many2one(
        'dsl.central.requisition.line',
        string="Central Line",
    )
    product_id = fields.Many2one(
        'product.product',
        string="Product",
        required=True,
    )
    quantity = fields.Float(
        string="Pending Qty to Purchase",
        required=True,
        default=1.0,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string="Unit of Measure",
        required=True,
    )
    price_unit = fields.Float(
        string="Estimated Unit Price",
        default=0.0,
    )
