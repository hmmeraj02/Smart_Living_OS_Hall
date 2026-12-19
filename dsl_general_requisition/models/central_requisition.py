# -*- coding: utf-8 -*-
import logging
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CentralRequisition(models.Model):
    _name = "dsl.central.requisition"
    _description = "Central Requisition"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "requisition_date desc, id desc"

    name = fields.Char(
        string='Requisition Reference',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('New')
    )

    requisition_date = fields.Date(
        string="Requisition Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('approved', 'Approved'),
        ('refused', 'Refused'),
        ('received', 'Received from Store'),
        ('done', 'Done'),
    ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)

    source_location_id = fields.Many2one(
        'stock.location',
        string="Source/Central Location",
        required=True,
        help="Central stock location where products are received into",
        tracking=True
    )

    manager_id = fields.Many2one(
        'res.users',
        string="Manager",
        default=lambda self: self.env.user,
        tracking=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    notes = fields.Text(string="Notes")

    # ── O2M link to General Requisitions ───────────────────────────────
    general_requisition_ids = fields.One2many(
        'dsl.general.requisition',
        'central_requisition_id',
        string='General Requisitions',
        readonly=True,
    )
    general_requisition_count = fields.Integer(
        compute='_compute_general_requisition_count',
        string='General Requisitions'
    )

    line_ids = fields.One2many(
        'dsl.central.requisition.line',
        'requisition_id',
        string='Products to Request'
    )

    # ── Computed Counts & Relations ───────────────────────────────────
    purchase_order_count = fields.Integer(
        compute='_compute_purchase_orders',
        string='Purchase Orders'
    )
    picking_count = fields.Integer(
        compute='_compute_picking_count',
        string='Stock Pickings'
    )

    total_qty_required = fields.Float(compute='_compute_totals', string='Total Qty Required')
    total_qty_received = fields.Float(compute='_compute_totals', string='Total Qty Received')

    def _compute_totals(self):
        for req in self:
            for line in req.line_ids:
                if line.purchase_line_id:
                    line.qty_received = line.purchase_line_id.qty_received
                elif line.purchase_order_id:
                    po_lines = line.purchase_order_id.order_line.filtered(
                        lambda pl: pl.product_id == line.product_id
                    )
                    if po_lines:
                        line.qty_received = sum(po_lines.mapped('qty_received'))
                elif line.qty_received_store:
                    line.qty_received = line.qty_received_store

            req.total_qty_required = sum(req.line_ids.mapped('qty_required'))
            req.total_qty_received = sum(req.line_ids.mapped('qty_received'))

    def _compute_general_requisition_count(self):
        for req in self:
            req.general_requisition_count = len(req.general_requisition_ids)

    def _compute_purchase_orders(self):
        for req in self:
            line_pos = req.line_ids.mapped('purchase_order_id')
            origin_pos = self.env['purchase.order'].search([('origin', '=', req.name)])
            all_pos = line_pos | origin_pos
            req.purchase_order_count = len(all_pos)

    def _compute_picking_count(self):
        for req in self:
            po_names = req.line_ids.mapped('purchase_order_id.name')
            domain = ['|', ('origin', 'ilike', req.name), ('origin', 'in', po_names)]
            pickings = self.env['stock.picking'].search(domain)
            req.picking_count = len(pickings)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'source_location_id' in fields_list and not res.get('source_location_id'):
            param = self.env['ir.config_parameter'].sudo().get_param(
                'dsl_general_requisition.requisition_source_location_id'
            )
            if param:
                res['source_location_id'] = int(param)
        return res

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('dsl.central.requisition') or _('New')
        if not vals.get('source_location_id'):
            param = self.env['ir.config_parameter'].sudo().get_param(
                'dsl_general_requisition.requisition_source_location_id'
            )
            if not param:
                raise UserError(
                    _("Requisition Source Location is not set in Configuration -> Settings. Please configure it first.")
                )
            vals['source_location_id'] = int(param)
        return super().create(vals)

    def unlink(self):
        for req in self:
            if req.state not in ('draft', 'refused'):
                raise UserError(_("You can only delete central requisitions in Draft or Refused state."))
            if req.general_requisition_ids:
                req.general_requisition_ids.sudo().write({'central_requisition_id': False})
        return super().unlink()

    def action_generate(self):
        """Combine all dsl.general.requisition records in 'dept_approved' state
        that have not been added to another central requisition into line_ids.
        """
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_("You can only generate lines when the requisition is in Draft state."))

        dept_approved_reqs = self.env['dsl.general.requisition'].sudo().search([
            ('state', '=', 'dept_approved'),
            ('central_requisition_id', 'in', [False, self.id]),
        ])
        if not dept_approved_reqs:
            raise UserError(
                _("No available Department-Approved General Requisitions found. "
                  "All Department-Approved requisitions may already be added to other Central Requisitions.")
            )

        # Aggregate products across all dept_approved general requisitions
        product_map = {}
        for gen_req in dept_approved_reqs:
            for line in gen_req.line_ids:
                if not line.product_id:
                    continue
                pid = line.product_id.id
                qty = line.qty_required or 1.0
                if pid not in product_map:
                    product_map[pid] = {
                        'product_id': pid,
                        'description': line.description or line.product_id.name or '',
                        'qty_required': qty,
                        'uom_id': line.uom_id.id if line.uom_id else line.product_id.uom_id.id,
                    }
                else:
                    product_map[pid]['qty_required'] += qty

        new_lines = [(0, 0, line_val) for line_val in product_map.values()]

        # Release any general requisitions previously linked to self that are no longer part of this generation
        to_remove = self.general_requisition_ids - dept_approved_reqs
        if to_remove:
            to_remove.sudo().write({'central_requisition_id': False})

        # Exclusively link these general requisitions to this central requisition
        dept_approved_reqs.sudo().write({'central_requisition_id': self.id})

        self.write({
            'line_ids': [(5, 0, 0)] + new_lines,
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Generation Complete'),
                'message': _('Combined %d product(s) from %d Department-Approved General Requisition(s).') % (
                    len(product_map), len(dept_approved_reqs)
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                },
            }
        }

    def action_confirm(self):
        for req in self:
            if not req.line_ids:
                raise UserError(_("You cannot confirm a requisition without any products."))
            req.write({'state': 'confirmed'})

    def action_approve(self):
        for req in self:
            req.write({'state': 'approved'})

    def action_refuse(self):
        for req in self:
            req.write({'state': 'refused'})

    def action_reset_draft(self):
        for req in self:
            req.write({'state': 'draft'})

    def action_create_purchase_order(self):
        """Open wizard to create Purchase Order for selected lines."""
        self.ensure_one()
        if self.state not in ('approved', 'received'):
            raise UserError(_("Purchase Orders can only be created when the requisition is in 'Approved' or 'Received from Store' state."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and not l.purchase_order_id)
        if not selected_lines:
            selected_lines = self.line_ids.filtered(lambda l: not l.purchase_order_id)
        if not selected_lines:
            raise UserError(_("All products already have linked Purchase Orders or no products are available."))

        wizard_lines = []
        for line in selected_lines:
            wizard_lines.append((0, 0, {
                'central_line_id': line.id,
                'product_id': line.product_id.id,
                'quantity': line.qty_required,
                'uom_id': line.uom_id.id,
                'price_unit': line.product_id.standard_price,
            }))

        # Optionally pre-populate vendor if configured on products
        default_partner = False
        for line in selected_lines:
            seller = line.product_id.seller_ids[:1]
            if seller and seller.partner_id:
                default_partner = seller.partner_id.id
                break

        wizard_vals = {
            'central_requisition_id': self.id,
            'line_ids': wizard_lines,
        }
        if default_partner:
            wizard_vals['partner_id'] = default_partner

        wizard = self.env['dsl.central.requisition.po.wizard'].create(wizard_vals)

        return {
            'name': _('Create Purchase Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.central.requisition.po.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_receive_from_store(self):
        """Receive products into central source_location_id from store/supplier.
        Products already added to a Purchase Order cannot be received from store.
        """
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_("Products can only be received from store when the requisition is in 'Approved' state."))

        # Check if user explicitly selected lines that have a purchase order
        selected_po_lines = self.line_ids.filtered(lambda l: l.selected and l.purchase_order_id)
        if selected_po_lines:
            po_details = ", ".join(
                f"{line.product_id.name} ({line.purchase_order_id.name})"
                for line in selected_po_lines
            )
            raise UserError(
                _("The following product(s) have been added to Purchase Orders and cannot be received from store:\n%s\n\n"
                  "Products added to a Purchase Order must be received via their respective Purchase Order.")
                % po_details
            )

        # Lines to receive: must NOT have a purchase_order_id
        lines_to_receive = self.line_ids.filtered(
            lambda l: l.selected and not l.purchase_order_id and l.qty_received < l.qty_required
        )
        if not lines_to_receive:
            lines_to_receive = self.line_ids.filtered(
                lambda l: not l.purchase_order_id and l.qty_received < l.qty_required
            )
        if not lines_to_receive:
            has_po_lines = any(l.purchase_order_id for l in self.line_ids)
            if has_po_lines:
                raise UserError(
                    _("No products available to receive from store. "
                      "Lines added to a Purchase Order cannot be received from store and must be received via their Purchase Order.")
                )
            raise UserError(_("No pending products to receive from store."))

        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'incoming'),
            ('warehouse_id.company_id', '=', self.company_id.id)
        ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([('code', '=', 'incoming')], limit=1)
        if not picking_type:
            raise UserError(_("No incoming picking type found. Please configure a Receipt operation type."))

        supplier_location = self.env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
        if not supplier_location:
            supplier_location = self.env['stock.location'].search([('usage', '=', 'supplier')], limit=1)
        if not supplier_location:
            raise UserError(_("No supplier location found. Please configure stock locations."))

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': supplier_location.id,
            'location_dest_id': self.source_location_id.id,
            'origin': self.name,
            'company_id': self.company_id.id,
        })

        for line in lines_to_receive:
            qty = line.qty_required - line.qty_received
            if qty <= 0:
                continue
            self.env['stock.move'].create({
                'name': _('%s - Receive') % self.name,
                'product_id': line.product_id.id,
                'product_uom_qty': qty,
                'product_uom': line.uom_id.id,
                'picking_id': picking.id,
                'location_id': supplier_location.id,
                'location_dest_id': self.source_location_id.id,
                'origin': self.name,
                'company_id': self.company_id.id,
            })
            line.qty_received_store += qty
            line.qty_received += qty
            line.selected = False

        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True

        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            wiz_model = self.env[result['res_model']]
            wiz = wiz_model.browse(result.get('res_id')) if result.get('res_id') else wiz_model.create({'pick_ids': [(4, picking.id)]})
            wiz.process()

        self.write({'state': 'received'})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Products Received'),
                'message': _('Selected products received into %s.') % self.source_location_id.display_name,
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                },
            }
        }


    def action_draft(self):
        for rec in self:
            rec.state = 'draft'
    def _get_internal_picking_type(self, company):
        """Find or unarchive an Internal Transfer picking type for the given company."""
        PickingType = self.env['stock.picking.type'].sudo()
        picking_type = PickingType.search([
            ('code', '=', 'internal'),
            ('warehouse_id.company_id', '=', company.id)
        ], limit=1)
        if not picking_type:
            picking_type = PickingType.search([('code', '=', 'internal')], limit=1)
        if not picking_type:
            warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
            if warehouse and warehouse.int_type_id:
                warehouse.int_type_id.sudo().active = True
                picking_type = warehouse.int_type_id
        if not picking_type:
            archived = PickingType.with_context(active_test=False).search([
                ('code', '=', 'internal'),
                ('warehouse_id.company_id', '=', company.id)
            ], limit=1)
            if not archived:
                archived = PickingType.with_context(active_test=False).search([
                    ('code', '=', 'internal')
                ], limit=1)
            if archived:
                archived.sudo().active = True
                picking_type = archived
        return picking_type

    def _validate_picking_safe(self, picking):
        """Confirm, assign, and validate a stock.picking in Odoo 18, handling backorder/immediate wizards."""
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            wiz_model = self.env[result['res_model']].sudo()
            wiz = wiz_model.browse(result.get('res_id')) if result.get('res_id') else wiz_model.create({'pick_ids': [(4, picking.id)]})
            wiz.process()
        if picking.state != 'done':
            for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                move.quantity = move.product_uom_qty
                move.picked = True
                move._action_done()

    def action_done(self):
        """Mark Central Requisition Done:
        1. Set state to 'done'.
        2. All dsl.general.requisition under this central requisition:
           - Update state to 'received' ('Received from Store').
           - Transfer products from central source_location_id to each general_requisition destination_location_id.
           - Update qty_received and qty_issued on general requisition lines.
        """
        for req in self:
            if not req.source_location_id:
                raise UserError(_("Please set the Source/Central Location before marking as Done."))

            company = req.company_id or self.env.company
            picking_type = req._get_internal_picking_type(company)

            for c_line in req.line_ids:
                if not c_line.qty_received:
                    c_line.qty_received = c_line.qty_required

            for gen_req in req.general_requisition_ids:
                # 1. Update qty_received and qty_issued on all lines of this general requisition
                for g_line in gen_req.line_ids:
                    g_line.sudo().write({
                        'qty_received': g_line.qty_required,
                        'qty_issued': g_line.qty_required,
                    })

                # 2. Update state of General Requisition to 'received'
                if gen_req.state != 'done':
                    gen_req.sudo().write({
                        'state': 'received',
                        'issue_date': fields.Date.context_today(self),
                    })

                # 3. Transfer products from central stock to destination location (if distinct and not already transferred)
                dest_loc = gen_req.destination_location_id
                if dest_loc and dest_loc.id != req.source_location_id.id:
                    existing_transfer = self.env['stock.picking'].sudo().search([
                        ('origin', 'ilike', gen_req.name),
                        ('location_id', '=', req.source_location_id.id),
                        ('location_dest_id', '=', dest_loc.id),
                        ('state', '=', 'done'),
                    ], limit=1)
                    if not existing_transfer:
                        if picking_type:
                            transfer_picking = self.env['stock.picking'].sudo().create({
                                'partner_id': gen_req.employee_id.user_id.partner_id.id if gen_req.employee_id.user_id else False,
                                'picking_type_id': picking_type.id,
                                'location_id': req.source_location_id.id,
                                'location_dest_id': dest_loc.id,
                                'origin': f"{req.name} -> {gen_req.name}",
                                'company_id': company.id,
                            })

                            for g_line in gen_req.line_ids.filtered(lambda l: l.qty_required > 0):
                                self.env['stock.move'].sudo().create({
                                    'name': f"{gen_req.name} - Transfer",
                                    'product_id': g_line.product_id.id,
                                    'product_uom_qty': g_line.qty_required,
                                    'product_uom': g_line.uom_id.id,
                                    'picking_id': transfer_picking.id,
                                    'location_id': req.source_location_id.id,
                                    'location_dest_id': dest_loc.id,
                                    'origin': f"{req.name} -> {gen_req.name}",
                                    'company_id': company.id,
                                })

                            req._validate_picking_safe(transfer_picking)
                        else:
                            # Fallback direct stock.move if no picking_type exists at all
                            for g_line in gen_req.line_ids.filtered(lambda l: l.qty_required > 0):
                                move = self.env['stock.move'].sudo().create({
                                    'name': f"{gen_req.name} - Transfer",
                                    'product_id': g_line.product_id.id,
                                    'product_uom_qty': g_line.qty_required,
                                    'product_uom': g_line.uom_id.id,
                                    'location_id': req.source_location_id.id,
                                    'location_dest_id': dest_loc.id,
                                    'origin': f"{req.name} -> {gen_req.name}",
                                    'company_id': company.id,
                                })
                                move._action_confirm()
                                move._action_assign()
                                move.quantity = g_line.qty_required
                                move.picked = True
                                move._action_done()

            req.write({'state': 'done'})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Central Requisition Completed'),
                'message': _('Central Requisition marked as Done. General Requisitions have been updated to Received from Store and Qty Issued has been updated.'),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                },
            }
        }

    def action_view_purchase_orders(self):
        self.ensure_one()
        for line in self.line_ids.filtered(lambda l: l.purchase_line_id and l.product_id):
            if not line.purchase_line_id.product_id:
                line.purchase_line_id.sudo().write({
                    'product_id': line.product_id.id,
                    'product_uom': (line.uom_id or line.product_id.uom_po_id or line.product_id.uom_id).id,
                })
        line_pos = self.line_ids.mapped('purchase_order_id')
        origin_pos = self.env['purchase.order'].search([('origin', '=', self.name)])
        all_pos = line_pos | origin_pos
        for po in all_pos.filtered(lambda p: p.state in ('purchase', 'done') and not p.picking_ids):
            if any(p.type == 'consu' for p in po.order_line.mapped('product_id')):
                po.sudo()._create_picking()
        action = self.env.ref('purchase.purchase_rfq').sudo().read()[0]
        if len(all_pos) > 1:
            action['domain'] = [('id', 'in', all_pos.ids)]
        elif all_pos:
            action['views'] = [(self.env.ref('purchase.purchase_order_form').id, 'form')]
            action['res_id'] = all_pos.id
        return action

    def action_view_pickings(self):
        self.ensure_one()
        po_names = self.line_ids.mapped('purchase_order_id.name')
        domain = ['|', ('origin', 'ilike', self.name), ('origin', 'in', po_names)]
        pickings = self.env['stock.picking'].search(domain)
        action = self.env.ref('stock.action_picking_tree_all').sudo().read()[0]
        if len(pickings) > 1:
            action['domain'] = [('id', 'in', pickings.ids)]
        elif pickings:
            action['views'] = [(self.env.ref('stock.view_picking_form').id, 'form')]
            action['res_id'] = pickings.id
        return action

    def action_view_general_requisitions(self):
        self.ensure_one()
        action = self.env.ref('dsl_general_requisition.action_dsl_general_requisition').sudo().read()[0]
        action['domain'] = [('id', 'in', self.general_requisition_ids.ids)]
        return action

    def action_print_report(self):
        self.ensure_one()
        return self.env.ref('dsl_general_requisition.action_report_central_requisition').report_action(self)


class CentralRequisitionLine(models.Model):
    _name = "dsl.central.requisition.line"
    _description = "Central Requisition Line"

    requisition_id = fields.Many2one(
        'dsl.central.requisition',
        string='Central Requisition',
        required=True,
        ondelete='cascade',
        index=True
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True
    )
    description = fields.Text(string='Description')
    qty_required = fields.Float(string='Qty Required', default=1.0, required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit of Measure', required=True)

    qty_received_store = fields.Float(string='Qty Received from Store', default=0.0)
    qty_received = fields.Float(
        string='Qty Received',
        compute='_compute_qty_received',
        store=True,
        readonly=False,
    )

    @api.depends('purchase_line_id.qty_received', 'purchase_order_id.order_line.qty_received', 'qty_received_store')
    def _compute_qty_received(self):
        for line in self:
            if line.purchase_line_id:
                line.qty_received = line.purchase_line_id.qty_received
            elif line.purchase_order_id:
                po_lines = line.purchase_order_id.order_line.filtered(
                    lambda pl: pl.product_id == line.product_id
                )
                line.qty_received = sum(po_lines.mapped('qty_received')) if po_lines else 0.0
            elif line.qty_received_store:
                line.qty_received = line.qty_received_store
            else:
                line.qty_received = line.qty_received or 0.0
    qty_available = fields.Float(
        string='Qty Available (Stock)',
        compute='_compute_qty_available'
    )
    selected = fields.Boolean(string="Select", default=False)

    purchase_order_id = fields.Many2one(
        'purchase.order',
        string="Purchase Order",
        readonly=True,
        copy=False
    )
    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string="PO Line",
        readonly=True,
        copy=False
    )

    @api.onchange('selected')
    def _onchange_selected(self):
        if self.selected and self.purchase_order_id:
            self.selected = False
            return {
                'warning': {
                    'title': _('Cannot Select'),
                    'message': _('Product "%s" has already been added to Purchase Order %s and cannot be received from store.')
                               % (self.product_id.name or '', self.purchase_order_id.name),
                }
            }

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.description = self.product_id.name
            self.uom_id = self.product_id.uom_id.id

    def _compute_qty_available(self):
        for line in self:
            if line.product_id and line.requisition_id.source_location_id:
                line.qty_available = line.product_id.with_context(
                    location=line.requisition_id.source_location_id.id
                ).qty_available
            elif line.product_id:
                line.qty_available = line.product_id.qty_available
            else:
                line.qty_available = 0.0


class PurchaseOrderRequisitionInherit(models.Model):
    _inherit = 'purchase.order'

    general_requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string="Main Requisition",
        index=True,
        copy=False,
        tracking=True,
    )
    requisition_team_id = fields.Many2one(
        'dsl.requisition.team',
        string="Requisition Team",
        compute='_compute_requisition_team_id',
        store=True,
        readonly=False,
        tracking=True,
        index=True,
        help="Requisition Team associated with this Purchase Order (auto-inherited from Main Requisition).",
    )

    @api.depends('general_requisition_id.requisition_team_id')
    def _compute_requisition_team_id(self):
        for order in self:
            if order.general_requisition_id and order.general_requisition_id.requisition_team_id:
                order.requisition_team_id = order.general_requisition_id.requisition_team_id
            elif not order.requisition_team_id:
                order.requisition_team_id = self.env.user._get_default_requisition_team()
    po_official_number = fields.Char(
        string="Official PO Number",
        readonly=True,
        copy=False,
        tracking=True,
        help="Generated Official PO Number once Quotation is approved and PO is prepared.",
    )
    po_ref_number = fields.Char(
        string="Ref",
        copy=False,
        tracking=True,
        help="Custom Work Order / Purchase Order Reference number printed on the official report (e.g. CI/P&P/2026/WO - 049).",
    )
    requisition_po_stage = fields.Selection([
        ('rfq', 'Draft RFQ'),
        ('quotation_approved', 'Quotation Approved'),
        ('po_prepared', 'PO Prepared'),
        ('po_level_1', 'Level 1 Approved'),
        ('po_level_2', 'Level 2 Approved'),
        ('po_signed', 'Approved & Confirmed'),
        ('po_emailed', 'Sent to Vendor'),
        ('rejected', 'Rejected'),
    ], string="PO Approval Stage", default='rfq', copy=False, tracking=True)
    requires_po_approval = fields.Boolean(
        string="Requires PO Approval",
        compute='_compute_requires_po_approval',
        default=True,
        help="Multi-level PO approval workflow applies to all Purchase Orders except Dining Orders.",
    )
    purchase_reason = fields.Text(
        string="Reason",
        compute='_compute_purchase_reason',
        store=True,
        readonly=False,
        tracking=True,
        help="Reason or purpose for creating this Purchase Order.",
    )

    # ── VAT & AIT (Bill & Budget Style: Included vs + Add Extra) ─────
    vat_rate = fields.Float(
        string="VAT (%)",
        default=0.0,
        tracking=True,
        help="VAT percentage applied to the Purchase Order subtotal.",
    )
    vat_type = fields.Selection([
        ('included', 'Included'),
        ('excluded', '+ Add Extra'),
    ], string="VAT Type", default='included', tracking=True)
    vat_amount = fields.Monetary(
        string="VAT Amount",
        compute='_compute_vat_ait_amounts',
        store=True,
        currency_field='currency_id',
    )
    ait_rate = fields.Float(
        string="AIT (%)",
        default=0.0,
        tracking=True,
        help="AIT (Advance Income Tax) percentage applied to the Purchase Order subtotal.",
    )
    ait_type = fields.Selection([
        ('included', 'Included'),
        ('excluded', '+ Add Extra'),
    ], string="AIT Type", default='included', tracking=True)
    ait_amount = fields.Monetary(
        string="AIT Amount",
        compute='_compute_vat_ait_amounts',
        store=True,
        currency_field='currency_id',
    )
    vat_ait_extra_amount = fields.Monetary(
        string="Extra VAT & AIT",
        compute='_compute_vat_ait_amounts',
        store=True,
        currency_field='currency_id',
    )
    vat_ait_summary_html = fields.Html(
        string="VAT & AIT Totals Summary",
        compute='_compute_vat_ait_summary_html',
        sanitize=False,
    )

    @api.depends('partner_id', 'general_requisition_id')
    def _compute_requires_po_approval(self):
        has_dining = 'dining_order_id' in self._fields
        for order in self:
            order.requires_po_approval = not (has_dining and order.dining_order_id)

    @api.depends('general_requisition_id.reason')
    def _compute_purchase_reason(self):
        for order in self:
            if not order.purchase_reason and order.general_requisition_id and order.general_requisition_id.reason:
                order.purchase_reason = order.general_requisition_id.reason

    @staticmethod
    def _fmt_tax_rate(rate):
        rate = float(rate or 0.0)
        return f"{int(rate)}%" if rate.is_integer() else f"{rate:g}%"

    @api.depends(
        'order_line.price_subtotal',
        'vat_rate', 'vat_type',
        'ait_rate', 'ait_type',
        'currency_id', 'company_id',
    )
    def _compute_vat_ait_amounts(self):
        for order in self:
            currency = order.currency_id or order.company_id.currency_id
            base_sub = sum(
                order.order_line.filtered(lambda l: not l.display_type).mapped('price_subtotal')
            )
            v_rate = max(0.0, order.vat_rate or 0.0)
            a_rate = max(0.0, order.ait_rate or 0.0)
            vat_amt = currency.round(base_sub * (v_rate / 100.0)) if (v_rate and currency) else round(base_sub * (v_rate / 100.0), 2)
            ait_amt = currency.round(base_sub * (a_rate / 100.0)) if (a_rate and currency) else round(base_sub * (a_rate / 100.0), 2)
            order.vat_amount = vat_amt
            order.ait_amount = ait_amt
            extra = 0.0
            if v_rate > 0 and order.vat_type == 'excluded':
                extra += vat_amt
            if a_rate > 0 and order.ait_type == 'excluded':
                extra += ait_amt
            order.vat_ait_extra_amount = currency.round(extra) if currency else round(extra, 2)

    @api.depends(
        'order_line.price_subtotal', 'company_id', 'currency_id',
        'vat_rate', 'vat_type', 'ait_rate', 'ait_type',
    )
    def _amount_all(self):
        super()._amount_all()
        for order in self:
            extra = order.vat_ait_extra_amount or 0.0
            if extra:
                currency = order.currency_id or order.company_id.currency_id
                order.amount_tax = currency.round((order.amount_tax or 0.0) + extra) if currency else round((order.amount_tax or 0.0) + extra, 2)
                order.amount_total = currency.round((order.amount_untaxed or 0.0) + order.amount_tax) if currency else round((order.amount_untaxed or 0.0) + order.amount_tax, 2)
                if order.currency_id and order.company_currency_id and order.currency_id != order.company_currency_id:
                    order.amount_total_cc = order.currency_id._convert(
                        order.amount_total,
                        order.company_currency_id,
                        order.company_id,
                        order.date_order or fields.Date.context_today(order),
                    )
                else:
                    order.amount_total_cc = order.amount_total

    @api.depends(
        'amount_untaxed', 'amount_tax', 'amount_total',
        'vat_rate', 'vat_type', 'vat_amount',
        'ait_rate', 'ait_type', 'ait_amount',
        'vat_ait_extra_amount', 'currency_id',
    )
    def _compute_vat_ait_summary_html(self):
        for order in self:
            v_rate = order.vat_rate or 0.0
            a_rate = order.ait_rate or 0.0
            if v_rate <= 0 and a_rate <= 0:
                order.vat_ait_summary_html = False
                continue

            symbol = (order.currency_id.symbol if order.currency_id else '') or ''
            pos = order.currency_id.position if order.currency_id else 'after'

            def fmt_money(val):
                num = f"{float(val or 0.0):,.2f}"
                if not symbol:
                    return num
                return f"{symbol} {num}" if pos == 'before' else f"{num} {symbol}"

            included_parts = []
            if v_rate > 0 and order.vat_type == 'included':
                included_parts.append(f"VAT {self._fmt_tax_rate(v_rate)}")
            if a_rate > 0 and order.ait_type == 'included':
                included_parts.append(f"AIT {self._fmt_tax_rate(a_rate)}")

            if included_parts:
                sub_label = f"Subtotal (Including {' &amp; '.join(included_parts)}):"
            else:
                sub_label = "Untaxed Subtotal:"

            rows = [
                f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                        {sub_label}
                    </td>
                    <td style="text-align: right; padding: 5px 0; min-width: 135px; white-space: nowrap; font-weight: 600; color: #212529;">
                        {fmt_money(order.amount_untaxed)}
                    </td>
                </tr>
                """
            ]

            line_tax_only = round((order.amount_tax or 0.0) - (order.vat_ait_extra_amount or 0.0), 2)
            if abs(line_tax_only) >= 0.01:
                rows.append(f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                        Line Taxes:
                    </td>
                    <td style="text-align: right; padding: 5px 0; min-width: 135px; white-space: nowrap; color: #212529;">
                        {fmt_money(line_tax_only)}
                    </td>
                </tr>
                """)

            if v_rate > 0 and order.vat_type == 'excluded':
                rows.append(f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                        + VAT ({self._fmt_tax_rate(v_rate)}):
                    </td>
                    <td style="text-align: right; padding: 5px 0; min-width: 135px; white-space: nowrap; color: #212529;">
                        {fmt_money(order.vat_amount)}
                    </td>
                </tr>
                """)

            if a_rate > 0 and order.ait_type == 'excluded':
                rows.append(f"""
                <tr style="border-bottom: 1px solid #dee2e6;">
                    <td style="text-align: right; padding: 5px 16px 5px 0; color: #495057; white-space: nowrap; font-weight: 500;">
                        + AIT ({self._fmt_tax_rate(a_rate)}):
                    </td>
                    <td style="text-align: right; padding: 5px 0; min-width: 135px; white-space: nowrap; color: #212529;">
                        {fmt_money(order.ait_amount)}
                    </td>
                </tr>
                """)

            rows.append(f"""
                <tr style="border-top: 2px solid #212529;">
                    <td style="text-align: right; padding: 9px 16px 5px 0; font-size: 15px; font-weight: 700; color: #212529; white-space: nowrap;">
                        Total:
                    </td>
                    <td style="text-align: right; padding: 9px 0 5px 0; min-width: 135px; font-size: 16px; font-weight: 700; color: #0d6efd; white-space: nowrap;">
                        {fmt_money(order.amount_total)}
                    </td>
                </tr>
            """)

            order.vat_ait_summary_html = f"""
                <div style="display: flex; justify-content: flex-end; width: 100%;">
                    <table style="min-width: 340px; border-collapse: collapse; font-size: 13.5px; font-family: inherit;">
                        <tbody>{''.join(rows)}</tbody>
                    </table>
                </div>
            """

    # ── Audit & Signatory Fields ─────────────────────────────────────
    quotation_approved_by_id = fields.Many2one(
        'res.users', string="Quotation Approved By", readonly=True, copy=False, tracking=True
    )
    quotation_approved_date = fields.Datetime(
        string="Quotation Approved Date", readonly=True, copy=False
    )
    po_prepared_by_id = fields.Many2one(
        'res.users', string="PO Prepared By", readonly=True, copy=False, tracking=True
    )
    po_prepared_date = fields.Datetime(
        string="PO Prepared Date", readonly=True, copy=False
    )
    po_level1_approver_id = fields.Many2one(
        'res.users', string="PO Level 1 Approver", readonly=True, copy=False, tracking=True
    )
    po_level1_approval_date = fields.Datetime(
        string="PO Level 1 Approval Date", readonly=True, copy=False
    )
    po_level2_approver_id = fields.Many2one(
        'res.users', string="PO Level 2 Approver", readonly=True, copy=False, tracking=True
    )
    po_level2_approval_date = fields.Datetime(
        string="PO Level 2 Approval Date", readonly=True, copy=False
    )
    authorized_signatory_id = fields.Many2one(
        'res.users', string="Authorized Signatory", readonly=True, copy=False, tracking=True
    )
    po_signed_date = fields.Datetime(
        string="Signed Date", readonly=True, copy=False
    )
    signatory_signature = fields.Binary(
        string="Authorized Signatory Signature", copy=False, attachment=True
    )
    po_emailed_date = fields.Datetime(
        string="Sent to Vendor Date", readonly=True, copy=False
    )

    def _check_po_group(self, group_xml_id, role_label):
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or self.env.user.has_group(group_xml_id)
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        ):
            raise UserError(
                _("Access Denied: Only users with the '%s' role can perform this action.") % role_label
            )

    def _sync_picking_dest_location(self):
        """Ensure incoming pickings for a Requisition PO deliver directly into the Requisition's Central Store."""
        for order in self.filtered(lambda po: isinstance(po.id, int) and po.general_requisition_id and po.general_requisition_id.source_location_id):
            central_loc = order.general_requisition_id.source_location_id
            for picking in order.picking_ids.filtered(lambda p: isinstance(p.id, int) and p.state not in ('done', 'cancel')):
                if picking.location_dest_id != central_loc:
                    picking.sudo().write({'location_dest_id': central_loc.id})
                for move in picking.move_ids.filtered(lambda m: isinstance(m.id, int) and m.state not in ('done', 'cancel')):
                    if move.location_dest_id != central_loc:
                        move.sudo().write({'location_dest_id': central_loc.id})
                for ml in picking.move_line_ids.filtered(lambda m: isinstance(m.id, int) and m.state not in ('done', 'cancel')):
                    if ml.location_dest_id != central_loc:
                        ml.sudo().write({'location_dest_id': central_loc.id})

    # ── Legacy Quotation Methods (Kept for backward compatibility) ───
    def action_approve_quotation(self):
        self._check_po_group(
            'dsl_general_requisition.group_requisition_po_approver_1',
            'PO Approver (Level 1)'
        )
        for order in self:
            order.write({
                'requisition_po_stage': 'quotation_approved',
                'quotation_approved_by_id': self.env.user.id,
                'quotation_approved_date': fields.Datetime.now(),
            })
            if order.general_requisition_id:
                gen_req = order.general_requisition_id
                for po_line in order.order_line.filtered(lambda l: not l.display_type):
                    req_line = po_line.general_requisition_line_id
                    if not req_line:
                        req_line = gen_req.line_ids.filtered(
                            lambda rl: rl.product_id == po_line.product_id
                        )[:1]
                        if req_line:
                            po_line.sudo().write({'general_requisition_line_id': req_line.id})
                    if req_line:
                        req_line.sudo().write({
                            'purchase_order_id': order.id,
                            'purchase_line_id': po_line.id,
                        })
                if gen_req.state in ('rfq_comparison', 'open_pending', 'ci_approved'):
                    gen_req.sudo().write({'state': 'po_processing'})

    def action_reject_quotation(self):
        self._check_po_group(
            'dsl_general_requisition.group_requisition_po_approver_1',
            'PO Approver (Level 1)'
        )
        for order in self:
            order.write({'requisition_po_stage': 'rejected'})
            if order.state in ('draft', 'sent'):
                order.button_cancel()
            if order.general_requisition_id:
                order.general_requisition_id.message_post(
                    body=Markup(_(
                        "Purchase Order / Draft <b>%s</b> (Vendor: <b>%s</b>) was rejected by <b>%s</b>."
                    )) % (order.name, order.partner_id.display_name, self.env.user.display_name)
                )

    # ── Generate PO Number & Prepare PO ──────────────────────────────
    def action_generate_and_prepare_po(self):
        self._check_po_group(
            'dsl_general_requisition.group_requisition_purchase_officer',
            'Procurement Officer'
        )
        for order in self:
            if not order.order_line.filtered(lambda l: not l.display_type):
                raise UserError(_("Please add at least one product line before preparing the Purchase Order."))
            if order.requisition_po_stage not in ('rfq', 'quotation_approved', False):
                raise UserError(_("Official PO Number is already generated for this Purchase Order."))
            po_num = order.po_official_number
            if not po_num:
                po_num = self.env['ir.sequence'].next_by_code('dsl.requisition.po.number') or _('PO/REQ/0001')
            order.write({
                'po_official_number': po_num,
                'requisition_po_stage': 'po_prepared',
                'po_prepared_by_id': self.env.user.id,
                'po_prepared_date': fields.Datetime.now(),
            })
            order.message_post(
                body=Markup(_("Official PO Number <b>%s</b> generated and PO prepared by <b>%s</b>.")) % (
                    po_num, self.env.user.display_name
                )
            )
            if order.general_requisition_id:
                gen_req = order.general_requisition_id
                if gen_req.state in ('ci_approved', 'open_pending', 'rfq_comparison', 'quotation_approved'):
                    gen_req.sudo().write({'state': 'po_processing'})
                gen_req.message_post(
                    body=Markup(_("Official PO Number <b>%s</b> generated for PO <b>%s</b> by <b>%s</b>.")) % (
                        po_num, order.name, self.env.user.display_name
                    )
                )

    # ── PO Approval Level 1 ──────────────────────────────────────────
    def action_po_approve_level_1(self):
        self._check_po_group(
            'dsl_general_requisition.group_requisition_po_approver_1',
            'PO Approver (Level 1)'
        )
        for order in self:
            if order.requisition_po_stage not in ('po_prepared', 'rfq', 'quotation_approved'):
                raise UserError(_("PO must be in 'PO Prepared' stage for Level 1 Approval."))
            vals = {
                'requisition_po_stage': 'po_level_1',
                'po_level1_approver_id': self.env.user.id,
                'po_level1_approval_date': fields.Datetime.now(),
            }
            if not order.po_official_number:
                vals['po_official_number'] = self.env['ir.sequence'].next_by_code('dsl.requisition.po.number') or _('PO/REQ/0001')
                vals['po_prepared_by_id'] = self.env.user.id
                vals['po_prepared_date'] = fields.Datetime.now()
            order.write(vals)
            order.message_post(
                body=Markup(_("Purchase Order <b>%s</b> approved at <b>Level 1</b> by <b>%s</b>.")) % (
                    order.po_official_number or order.name, self.env.user.display_name
                )
            )

    # ── PO Approval Level 2 (Final Approval & Auto-Confirm PO) ───────
    def action_po_approve_level_2(self):
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or self.env.user.has_group('dsl_general_requisition.group_requisition_po_approver_2')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_po_signatory')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        ):
            raise UserError(
                _("Access Denied: Only users with the 'PO Approver (Level 2)' role can perform this action.")
            )
        for order in self:
            if order.requisition_po_stage not in ('po_level_1', 'po_level_2'):
                raise UserError(_("PO must complete Level 1 Approval before Level 2 Approval."))
            now = fields.Datetime.now()
            order.write({
                'requisition_po_stage': 'po_signed',
                'po_level2_approver_id': self.env.user.id,
                'po_level2_approval_date': now,
                'authorized_signatory_id': self.env.user.id,
                'po_signed_date': now,
            })
            if order.state in ('draft', 'sent'):
                order.sudo().button_confirm()
            if order.state == 'to approve':
                order.sudo().button_approve()
            order._sync_picking_dest_location()

            order.message_post(
                body=Markup(_("Purchase Order <b>%s</b> approved (Level 2) and confirmed by <b>%s</b>.")) % (
                    order.po_ref_number or order.po_official_number or order.name, self.env.user.display_name
                )
            )
            if order.general_requisition_id:
                order.general_requisition_id.message_post(
                    body=Markup(_("Purchase Order <b>%s</b> (%s) approved (Level 2) and confirmed by <b>%s</b>.")) % (
                        order.po_ref_number or order.po_official_number or order.name, order.name, self.env.user.display_name
                    )
                )

    # ── Legacy Sign-Off Method (Delegates cleanly to Level 2 Approval) ─
    def action_sign_po(self):
        return self.action_po_approve_level_2()

    # ── Send Approved PO to Vendor ───────────────────────────────────
    def action_email_signed_po(self):
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or self.env.user.has_group('dsl_general_requisition.group_requisition_purchase_officer')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_po_approver_2')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_po_signatory')
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        ):
            raise UserError(
                _("Access Denied: Only Procurement Officer, PO Approver (Level 2), or CI Manager can send the approved PO to the Vendor.")
            )
        for order in self:
            if order.requisition_po_stage not in ('po_signed', 'po_emailed'):
                raise UserError(_("The Purchase Order must complete Level 2 Approval before sending to the Vendor."))
            order.write({
                'requisition_po_stage': 'po_emailed',
                'po_emailed_date': fields.Datetime.now(),
            })
            order.message_post(
                body=Markup(_("Signed Purchase Order <b>%s</b> sent to vendor <b>%s</b> by <b>%s</b>.")) % (
                    order.po_official_number or order.name,
                    order.partner_id.display_name,
                    self.env.user.display_name,
                )
            )
            if order.general_requisition_id:
                order.general_requisition_id.message_post(
                    body=Markup(_("Signed Purchase Order <b>%s</b> sent to vendor <b>%s</b>.")) % (
                        order.po_official_number or order.name,
                        order.partner_id.display_name,
                    )
                )
        if len(self) == 1 and not self.env.context.get('skip_email_wizard'):
            return self.action_rfq_send()
        return True

    def _ensure_requisition_po_lines_valid(self):
        ReqLine = self.env['dsl.central.requisition.line'].sudo()
        GenReqLine = self.env['dsl.general.requisition.line'].sudo()
        Product = self.env['product.product'].sudo()
        for order in self.filtered(lambda po: isinstance(po.id, int)):
            for line in order.order_line.filtered(lambda l: isinstance(l.id, int) and not l.display_type and not l.product_id):
                req_line = ReqLine.search([('purchase_line_id', '=', line.id)], limit=1)
                if not req_line and order.origin:
                    req_line = ReqLine.search([
                        ('requisition_id.name', '=', order.origin),
                        ('product_id.name', '=', line.name),
                    ], limit=1)
                if req_line and req_line.product_id:
                    product = req_line.product_id
                    uom = req_line.uom_id or product.uom_po_id or product.uom_id
                    line.sudo().write({
                        'product_id': product.id,
                        'product_uom': uom.id,
                    })
                    continue
                gen_line = line.general_requisition_line_id or GenReqLine.search([('purchase_line_id', '=', line.id)], limit=1)
                if gen_line and gen_line.product_id:
                    product = gen_line.product_id
                    uom = gen_line.uom_id or product.uom_po_id or product.uom_id
                    line.sudo().write({
                        'product_id': product.id,
                        'product_uom': uom.id,
                    })
                    continue
                if line.name:
                    product = Product.search([('name', '=', line.name.strip())], limit=1)
                    if product:
                        line.sudo().write({
                            'product_id': product.id,
                            'product_uom': (line.product_uom or product.uom_po_id or product.uom_id).id,
                        })

    def _compute_incoming_picking_count(self):
        # Never perform DB writes or create pickings on virtual (NewId) records during onchange:
        # doing so injects real integer DB IDs into virtual x2many caches and crashes
        # RecordSnapshot.diff() with "AttributeError: 'int' object has no attribute 'origin'".
        for order in self.filtered(
            lambda po: isinstance(po.id, int)
            and po.state in ('purchase', 'done')
            and po.general_requisition_id
            and all(isinstance(l.id, int) for l in po.order_line)
        ):
            if any(not l.display_type and not l.product_id for l in order.order_line):
                order._ensure_requisition_po_lines_valid()
            if not order.picking_ids and any(p.type == 'consu' for p in order.order_line.mapped('product_id')):
                order.sudo()._create_picking()
            order._sync_picking_dest_location()
        return super()._compute_incoming_picking_count()

    def button_confirm(self):
        for order in self:
            if order.requires_po_approval and order.requisition_po_stage not in ('po_signed', 'po_emailed'):
                raise UserError(_(
                    "Purchase Order %s must complete the PO Approval workflow "
                    "(Prepare PO → Level 1 Approval → Level 2 Approval) "
                    "before it can be confirmed."
                ) % order.name)
        self._ensure_requisition_po_lines_valid()
        res = super().button_confirm()
        self._sync_picking_dest_location()
        return res

    def button_draft(self):
        res = super().button_draft()
        for order in self.filtered(lambda po: po.requires_po_approval):
            order.write({'requisition_po_stage': 'rfq'})
        return res

    def action_create_invoice(self):
        """
        Extend Vendor Bill creation so PO-level '+ Add Extra' VAT & AIT lines are
        automatically added to the created draft Vendor Bill(s), keeping PO Total
        and Vendor Bill Total aligned (matching dsl_bill_and_budget behavior).
        """
        action = super().action_create_invoice()
        move_ids = []
        if isinstance(action, dict):
            if action.get('res_id'):
                move_ids = [action['res_id']]
            elif action.get('domain'):
                for cond in action['domain']:
                    if isinstance(cond, (list, tuple)) and len(cond) == 3 and cond[0] == 'id' and cond[1] == 'in':
                        move_ids = list(cond[2])
                        break

        if move_ids:
            moves = self.env['account.move'].browse(move_ids).filtered(lambda m: m.state == 'draft')
            for move in moves:
                extra_lines = []
                linked_pos = move.invoice_line_ids.mapped('purchase_line_id.order_id')
                seq = max(move.invoice_line_ids.mapped('sequence') or [10]) + 10
                for po in linked_pos:
                    po_lines = move.invoice_line_ids.filtered(
                        lambda l, p=po: l.purchase_line_id.order_id == p and l.display_type == 'product'
                    )
                    billed_sub = sum(po_lines.mapped('price_subtotal'))
                    if billed_sub <= 0:
                        continue
                    po_ref = po.po_official_number or po.name
                    if po.vat_rate > 0 and po.vat_type == 'excluded':
                        vat_amt = move.currency_id.round(billed_sub * (po.vat_rate / 100.0))
                        if vat_amt:
                            extra_lines.append((0, 0, {
                                'name': f"VAT ({self._fmt_tax_rate(po.vat_rate)}) - {po_ref}",
                                'quantity': 1.0,
                                'price_unit': vat_amt,
                                'tax_ids': [(5, 0, 0)],
                                'sequence': seq,
                            }))
                            seq += 1
                    if po.ait_rate > 0 and po.ait_type == 'excluded':
                        ait_amt = move.currency_id.round(billed_sub * (po.ait_rate / 100.0))
                        if ait_amt:
                            extra_lines.append((0, 0, {
                                'name': f"AIT ({self._fmt_tax_rate(po.ait_rate)}) - {po_ref}",
                                'quantity': 1.0,
                                'price_unit': ait_amt,
                                'tax_ids': [(5, 0, 0)],
                                'sequence': seq,
                            }))
                            seq += 1
                if extra_lines:
                    move.write({'invoice_line_ids': extra_lines})
        return action

    def button_approve(self, force=False):
        self._ensure_requisition_po_lines_valid()
        res = super().button_approve(force=force)
        self._sync_picking_dest_location()
        return res

    def action_print_requisition_po_report(self):
        self.ensure_one()
        return self.env.ref(
            'dsl_general_requisition.action_report_requisition_purchase_order'
        ).report_action(self)

    def action_print_requisition_po_digital_report(self):
        self.ensure_one()
        return self.env.ref(
            'dsl_general_requisition.action_report_requisition_purchase_order_digital'
        ).report_action(self)

    def _get_user_designation(self, user):
        """Safely resolve a user's HR job title / designation for PO PDF signatures."""
        if not user:
            return ''
        emp = self.env['hr.employee'].sudo().search([
            ('user_id', '=', user.id),
            '|', ('company_id', '=', self.company_id.id), ('company_id', '=', False),
        ], limit=1)
        if emp:
            return emp.job_title or (emp.job_id.name if emp.job_id else '') or ''
        return user.partner_id.function or ''

    def _get_line_display_parts(self, line):
        """Return (product_title, description_text) without repeating the product name."""
        product_name = (line.product_id.name or '').strip() if line.product_id else ''
        product_disp = (line.product_id.display_name or '').strip() if line.product_id else ''
        raw_desc = (line.name or '').strip()
        if not product_name:
            return (raw_desc or '-', '')
        if not raw_desc or raw_desc in (product_name, product_disp):
            return (product_name, '')
        # Strip leading product name / [code] product name if Odoo prepended it
        desc = raw_desc
        for prefix in (product_disp, product_name):
            if prefix and desc.startswith(prefix):
                desc = desc[len(prefix):].lstrip(' \t\r\n-:')
                break
        return (product_name, desc)

    def _get_vendor_recipient_lines(self):
        """Return clean recipient lines (contact, designation, company, address) for the To block."""
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            return []
        lines = []
        if not partner.is_company:
            lines.append(partner.name)
            if partner.function:
                lines.append(partner.function)
            if partner.parent_id:
                lines.append(partner.parent_id.name)
        else:
            # If vendor is a company, check for a primary contact person if available
            contact = partner.child_ids.filtered(lambda c: c.type == 'contact')[:1]
            if contact:
                lines.append(contact.name)
                if contact.function:
                    lines.append(contact.function)
            lines.append(partner.name)
        addr_parts = [p for p in [partner.street, partner.street2, partner.city] if p]
        if addr_parts:
            lines.append(', '.join(addr_parts))
        if partner.phone or partner.mobile:
            lines.append(f"Phone: {partner.phone or partner.mobile}")
        return lines

    def _get_salutation_name(self):
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            return 'Sir / Concern'
        if not partner.is_company and partner.name:
            return partner.name
        contact = partner.child_ids.filtered(lambda c: c.type == 'contact')[:1]
        if contact and contact.name:
            return contact.name
        return 'Sir / Concern'

    def _has_terms_notes(self):
        self.ensure_one()
        from odoo.tools import is_html_empty
        return bool(self.notes and not is_html_empty(self.notes))

    def _get_amount_in_words(self, amount=None):
        """Return human-readable amount in words ending with 'Only.' (e.g. Six Thousand Twenty Nine Taka Only.)."""
        self.ensure_one()
        val = self.amount_total if amount is None else amount
        currency = self.currency_id or self.company_id.currency_id
        try:
            words = currency.amount_to_text(round(val or 0.0, 2))
            if words:
                words = words.strip()
                if not words.lower().endswith('only') and not words.lower().endswith('only.'):
                    words = f"{words} Only."
                elif words.lower().endswith('only'):
                    words = f"{words}."
                return words
        except Exception:
            pass
        return f"{val:,.2f} Only."

    @staticmethod
    def _fmt_wo_amount(val):
        """Format numbers cleanly like WO - 049.pdf: 5,481/- for whole numbers, 27,640.30/- for decimals."""
        val = float(val or 0.0)
        if abs(val - round(val)) < 0.005:
            return f"{int(round(val)):,}/-"
        return f"{val:,.2f}/-"

    @staticmethod
    def _fmt_wo_qty(qty, uom_name=''):
        qty = float(qty or 0.0)
        if abs(qty - round(qty)) < 0.005:
            q_int = int(round(qty))
            q_str = f"{q_int:02d}" if 0 < q_int < 10 else f"{q_int}"
        else:
            q_str = f"{qty:g}"
        return f"{q_str} {uom_name}".strip()

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'form':
            # Safely move optional project_id (from project_purchase if installed) into Other Information
            other_info = arch.xpath("//group[@name='other_info']")
            if other_info:
                for proj_field in arch.xpath("./sheet/group/group[2]/field[@name='project_id']"):
                    other_info[0].append(proj_field)
        return arch, view



class PurchaseOrderLineRequisitionInherit(models.Model):
    _inherit = 'purchase.order.line'

    general_requisition_line_id = fields.Many2one(
        'dsl.general.requisition.line',
        string="Main Requisition Line",
        index=True,
        copy=False,
    )


class StockPickingRequisitionInherit(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        # Ensure any incoming PO picking for a Main Requisition delivers into the Requisition's Central Store
        for picking in self:
            po = picking.purchase_id or picking.move_ids.mapped('purchase_line_id.order_id')[:1]
            if po and po.general_requisition_id and po.general_requisition_id.source_location_id:
                if picking.picking_type_code == 'incoming':
                    central_loc = po.general_requisition_id.source_location_id
                    if picking.location_dest_id != central_loc:
                        picking.sudo().write({'location_dest_id': central_loc.id})
                    for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                        if move.location_dest_id != central_loc:
                            move.sudo().write({'location_dest_id': central_loc.id})
                    for ml in picking.move_line_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                        if ml.location_dest_id != central_loc:
                            ml.sudo().write({'location_dest_id': central_loc.id})

        res = super().button_validate()

        # When incoming PO goods are received, update Main Requisition inventory & state
        for picking in self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'incoming'):
            pos = picking.purchase_id | picking.move_ids.mapped('purchase_line_id.order_id')
            gen_reqs = pos.mapped('general_requisition_id')
            if not gen_reqs and picking.origin:
                gen_reqs = self.env['dsl.general.requisition'].sudo().search([
                    ('name', '=', picking.origin)
                ])
            for gen_req in gen_reqs:
                gen_req.sudo()._compute_totals()
                gen_req.sudo()._compute_stock_check_status()
                if gen_req.state in ('po_processing', 'rfq_comparison', 'quotation_approved', 'open_pending', 'ci_approved'):
                    gen_req.sudo().write({'state': 'received'})
                if gen_req.requisition_purpose == 'store_stock':
                    gen_req.message_post(
                        body=Markup(_(
                            "Incoming PO Receipt <b>%s</b> validated into Central Store (<b>%s</b>). "
                            "Central Store inventory updated."
                        )) % (picking.name, gen_req.source_location_id.display_name)
                    )
                else:
                    gen_req.message_post(
                        body=Markup(_(
                            "Incoming PO Receipt <b>%s</b> validated into Central Store (<b>%s</b>). "
                            "Central Store inventory updated; ready to issue remaining items via Store Requisition Form (SRF)."
                        )) % (picking.name, gen_req.source_location_id.display_name)
                    )
        return res



