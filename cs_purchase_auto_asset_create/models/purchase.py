# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    purchase_type = fields.Selection(
        selection=[
            ('general', 'General'),
            ('asset', 'Asset'),
        ],
        string='Purchase Type',
        default='general',
        required=True,
    )
    asset_ids = fields.One2many(
        'account.asset.asset',
        'purchase_order_id',
        string='Assets',
        readonly=True,
    )
    asset_count = fields.Integer(compute='_compute_asset_count', string='Assets')

    @api.depends('asset_ids')
    def _compute_asset_count(self):
        for order in self:
            order.asset_count = len(order.asset_ids)

    @api.onchange('purchase_type')
    def onchange_purchase_type(self):
        res = super().onchange_purchase_type() if hasattr(super(), 'onchange_purchase_type') else {}
        if hasattr(self, 'delivery_to_branch') and self.purchase_type == 'asset':
            self.delivery_to_branch = False
        for line in self.order_line:
            if self.purchase_type == 'asset' and line.product_id and not line.product_id.product_tmpl_id.is_asset_purchase:
                line.product_id = False
            line._onchange_asset_purchase_domain()
        return res

    def _prepare_picking(self):
        values = super()._prepare_picking()
        if self.purchase_type == 'asset':
            if hasattr(self, 'delivery_to_branch') and self.delivery_to_branch:
                values['branch_id'] = self.delivery_to_branch.id
                values['location_dest_id'] = self.delivery_to_branch.location_id.id
            elif hasattr(self, 'branch_id') and self.branch_id:
                values['branch_id'] = self.branch_id.id
                values['location_dest_id'] = self.picking_type_id.default_location_dest_id.id
            else:
                if 'branch_id' in values:
                    values['branch_id'] = False
                values['location_dest_id'] = self.picking_type_id.default_location_dest_id.id

            picking_fields = self.env['stock.picking']._fields
            if 'qurantine_receive_status' in picking_fields:
                values['qurantine_receive_status'] = False
            if 'is_quarantine_picking' in picking_fields:
                values['is_quarantine_picking'] = False
        return values

    def button_confirm(self):
        res = super().button_confirm()
        self.filtered(
            lambda order: order.purchase_type == 'asset' and order.state in ('purchase', 'done')
        )._create_purchase_assets()
        return res

    def button_approve(self, force=False):
        res = super().button_approve(force=force)
        self.filtered(
            lambda order: order.purchase_type == 'asset' and order.state in ('purchase', 'done')
        )._create_purchase_assets()
        return res

    def _create_purchase_assets(self):
        Asset = self.env['account.asset.asset']
        for order in self:
            for line in order.order_line.filtered(lambda l: l.product_id and not l.display_type):
                if line.purchase_asset_id:
                    continue
                existing_asset = Asset.search([('purchase_line_id', '=', line.id)], limit=1)
                if existing_asset:
                    line.purchase_asset_id = existing_asset.id
                    continue
                product = line.product_id
                template = product.product_tmpl_id
                if not template.is_asset_purchase:
                    raise UserError(_(
                        'Only asset purchase products are allowed on asset purchase order %s.'
                    ) % order.name)
                category = template.asset_category_id
                if not category:
                    raise UserError(_(
                        'Please set an Asset Type on product "%s" before confirming asset purchase order %s.'
                    ) % (product.display_name, order.name))

                values = line._prepare_purchase_asset_values(category)
                if hasattr(Asset, 'onchange_category_id_values'):
                    changed_values = Asset.onchange_category_id_values(category.id)
                    if changed_values:
                        values.update(changed_values.get('value', {}))
                asset = Asset.create(values)
                line.purchase_asset_id = asset.id
        return True

    def action_view_purchase_assets(self):
        self.ensure_one()
        action = self.env.ref('om_account_asset.action_account_asset_asset_form').read()[0]
        action['domain'] = [('purchase_order_id', '=', self.id)]
        action['context'] = {
            'default_purchase_order_id': self.id,
            'default_partner_id': self.partner_id.id,
            'default_type': 'purchase',
        }
        if self.asset_count == 1:
            action.update({
                'views': [(False, 'form')],
                'res_id': self.asset_ids.id,
            })
        return action


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    purchase_asset_id = fields.Many2one(
        'account.asset.asset',
        string='Asset',
        copy=False,
        readonly=True,
    )
    allowed_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_allowed_product_ids',
        string='Allowed Products',
    )

    @api.depends('order_id.purchase_type')
    def _compute_allowed_product_ids(self):
        Product = self.env['product.product']
        for line in self:
            domain = [('purchase_ok', '=', True)]
            if hasattr(line, 'product_group_id') and line.product_group_id:
                domain.append(('product_group_id', '=', line.product_group_id.id))
            if line.order_id.purchase_type == 'asset':
                domain.append(('product_tmpl_id.is_asset_purchase', '=', True))
            line.allowed_product_ids = Product.search(domain)

    @api.onchange('order_id.purchase_type')
    def _onchange_asset_purchase_domain(self):
        domain = [('purchase_ok', '=', True)]
        if hasattr(self, 'product_group_id') and self.product_group_id:
            domain.append(('product_group_id', '=', self.product_group_id.id))
        if self.order_id.purchase_type == 'asset':
            domain.append(('product_tmpl_id.is_asset_purchase', '=', True))
            if self.product_id and not self.product_id.product_tmpl_id.is_asset_purchase:
                self.product_id = False
        return {'domain': {'product_id': domain}}

    def onchange_group_id(self):
        return self._onchange_asset_purchase_domain()

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        values = super()._prepare_stock_move_vals(picking, price_unit, product_uom_qty, product_uom)
        if self.order_id.purchase_type == 'asset':
            if hasattr(self.order_id, 'delivery_to_branch') and self.order_id.delivery_to_branch:
                values['branch_id'] = self.order_id.delivery_to_branch.id
                values['location_dest_id'] = self.order_id.delivery_to_branch.location_id.id
            elif hasattr(self.order_id, 'branch_id') and self.order_id.branch_id:
                values['branch_id'] = self.order_id.branch_id.id
                values['location_dest_id'] = self.order_id.picking_type_id.default_location_dest_id.id
            else:
                if 'branch_id' in values:
                    values['branch_id'] = False
                values['location_dest_id'] = self.order_id.picking_type_id.default_location_dest_id.id
        return values

    def _prepare_purchase_asset_values(self, category):
        self.ensure_one()
        order = self.order_id
        name = self.name or self.product_id.display_name
        asset_date = fields.Date.to_date(order.date_approve) if order.date_approve else fields.Date.context_today(self)
        company_currency = order.company_id.currency_id
        value = order.currency_id._convert(
            self.price_subtotal,
            company_currency,
            order.company_id,
            asset_date,
        )
        return {
            'name': name,
            'code': '%s / %s' % (order.name, self.product_id.default_code or self.product_id.display_name),
            'category_id': category.id,
            'value': value,
            'partner_id': order.partner_id.id,
            'company_id': order.company_id.id,
            'currency_id': company_currency.id,
            'date': asset_date,
            'purchase_order_id': order.id,
            'purchase_order_number': order.name,
            'purchase_line_id': self.id,
        }
