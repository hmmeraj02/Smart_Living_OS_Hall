# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api, Command
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class DslSlDiningOrder(models.Model):
    _name = 'dsl.sl.dining.order'
    _description = 'Dining Daily Order'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Date & Counts ──
    date = fields.Datetime(
        string='Order Date',
        default=fields.Datetime.now,
        required=True,
        tracking=True,
    )
    total_meal = fields.Integer(string='Total Meals', tracking=True)
    meal_cost = fields.Float(
        string='Per Meal Cost',
        compute='_compute_meal_cost',
        store=True,
        digits=(12, 2),
        help='Total Raw Cost ÷ Total Meals',
    )

    # ── Relations ──
    type_id = fields.Many2one(
        'dsl.sl.dining.type',
        string='Dining Type',
        tracking=True,
    )
    session_id = fields.Many2one(
        'dsl.sl.dining.session',
        string='Session',
        tracking=True,
    )

    # ── State ──
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
        ('ready', 'Ready'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    # ── Menu display (related from session) ──
    menu_id = fields.Many2one(
        related='session_id.menu_id',
        string='Menu',
        store=False,
    )

    # ── Menu Item Lines (replaces the old related menu_product_ids) ──
    line_ids = fields.One2many(
        'dsl.sl.dining.order.line',
        'order_id',
        string='Menu Items',
    )

    # ── MRP Productions ──
    production_ids = fields.One2many(
        'mrp.production',
        'dining_order_id',
        string='Productions',
    )
    production_count = fields.Integer(
        string='Productions',
        compute='_compute_production_count',
        store=False,
    )

    # ── Purchase Orders ──
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'dining_order_id',
        string='Purchase Orders',
        copy=False,
    )
    purchase_count = fields.Integer(
        string='Purchase Orders',
        compute='_compute_purchase_count',
        store=False,
    )

    # ── Registered Users (with guest count) ──
    registered_user_line_ids = fields.Many2many(
        'dsl.sl.dining.order.user',
        'dsl_sl_dining_order_user_line_rel',
        'order_id',
        'user_line_id',
        string='Registered Users',
        copy=False,
    )

    # ── Raw Material Costing ──
    costing_ids = fields.One2many(
        'dsl.sl.dining.order.costing',
        'parent_id',
        string='Raw Materials',
    )
    total_raw_cost = fields.Float(
        string='Total Raw Cost',
        compute='_compute_total_raw_cost',
        store=True,
    )

    # ── Computed ──
    @api.depends('total_raw_cost', 'total_meal')
    def _compute_meal_cost(self):
        for rec in self:
            rec.meal_cost = (
                rec.total_raw_cost / rec.total_meal
                if rec.total_meal else 0.0
            )

    @api.depends('production_ids')
    def _compute_production_count(self):
        for rec in self:
            rec.production_count = len(rec.production_ids)

    @api.depends('purchase_order_ids')
    def _compute_purchase_count(self):
        for rec in self:
            rec.purchase_count = len(rec.purchase_order_ids)

    @api.depends('costing_ids.sub_total')
    def _compute_total_raw_cost(self):
        for rec in self:
            rec.total_raw_cost = sum(rec.costing_ids.mapped('sub_total'))

    # ── Onchange: populate Menu Items from session ──
    @api.onchange('session_id', 'total_meal')
    def _onchange_session_id(self):
        """Auto-fill line_ids from the session menu's daily food items.

        Looks up the menu's daily line whose date_no matches today's calendar
        day (e.g. day 5 on the 5th of any month) and adds those food items
        to line_ids.  Falls back to clearing lines when no match is found.
        """
        self.line_ids = [Command.clear()]
        self.costing_ids = [Command.clear()]

        if not (self.session_id and self.session_id.menu_id):
            return

        today_day = fields.Date.today().day  # e.g. 5 for the 5th

        # Find the menu line whose day number matches today
        matching_line = self.session_id.menu_id.line_ids.filtered(
            lambda l: l.date_no == today_day
        )

        if not matching_line:
            return

        # Use the first matching line (date_no should be unique per menu)
        food_items = matching_line[0].food_line_ids
        total_meal = self.total_meal or 0

        self.line_ids = [Command.clear()] + [
            Command.create({
                'product_id': food.product_id.id,
                'quantity': (food.quantity or 1.0) * total_meal if total_meal else (food.quantity or 1.0),
                'cost_price': food.product_id.standard_price,
            })
            for food in food_items if food.product_id
        ]

    # ── Onchange: populate Raw Materials from BoM ──
    @api.onchange('line_ids')
    def _onchange_line_ids(self):
        """
        Rebuild costing_ids whenever line_ids changes.
        If any menu item is missing a BoM, return a warning (no UserError in onchange).
        """
        costing_data = {}
        warnings = []

        for line in self.line_ids:
            if not line.product_id:
                continue
            bom = self.env['mrp.bom'].search([
                '|',
                ('product_id', '=', line.product_id.id),
                ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
            ], limit=1)
            if not bom:
                warnings.append(line.product_id.display_name)
                continue
            qty = line.quantity or 1.0
            bom_output_qty = bom.product_qty or 1.0
            for bom_line in bom.bom_line_ids:
                pid = bom_line.product_id.id
                comp_qty = (bom_line.product_qty / bom_output_qty) * qty
                if pid in costing_data:
                    costing_data[pid]['qty'] += comp_qty
                else:
                    costing_data[pid] = {
                        'product_id': pid,
                        'qty': comp_qty,
                        'uom_id': bom_line.product_uom_id.id,
                        'cost': bom_line.product_id.standard_price,
                    }

        # Rebuild costing lines
        new_costing = [Command.clear()]
        for data in costing_data.values():
            new_costing.append(Command.create({
                'product_id': data['product_id'],
                'quantity': data['qty'],
                'uom_id': data['uom_id'],
                'amount': data['cost'],
            }))
        self.costing_ids = new_costing

        # Also update cost_price on each line_id from BoM
        self._compute_line_cost_prices_from_bom()

        if warnings:
            return {
                'warning': {
                    'title': 'Missing Bill of Materials',
                    'message': (
                        'The following menu items have no Bill of Materials and were '
                        'skipped in costing:\n' + '\n'.join(f'  • {w}' for w in warnings)
                    ),
                }
            }

    def _compute_line_cost_prices_from_bom(self):
        """
        Set cost_price on each line_id = sum(bom_line.product_qty × component.standard_price).
        Uses the costing_ids amounts (which may have been updated from PO receipt).
        """
        for rec in self:
            costing_by_product = {c.product_id.id: c.amount for c in rec.costing_ids}
            for line in rec.line_ids:
                if not line.product_id:
                    continue
                bom = self.env['mrp.bom'].search([
                    '|',
                    ('product_id', '=', line.product_id.id),
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                ], limit=1)
                if not bom:
                    continue
                line.cost_price = sum(
                    bom_line.product_qty * costing_by_product.get(
                        bom_line.product_id.id,
                        bom_line.product_id.standard_price,
                    )
                    for bom_line in bom.bom_line_ids
                )

    def _recompute_menu_item_costs(self):
        """
        Called after PO receipt to recalculate menu item cost_price
        from updated costing_ids.amount values.
        """
        for rec in self:
            costing_by_product = {c.product_id.id: c.amount for c in rec.costing_ids}
            for line in rec.line_ids:
                if not line.product_id:
                    continue
                bom = self.env['mrp.bom'].search([
                    '|',
                    ('product_id', '=', line.product_id.id),
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                ], limit=1)
                if not bom:
                    continue
                line.cost_price = sum(
                    bom_line.product_qty * costing_by_product.get(
                        bom_line.product_id.id,
                        bom_line.product_id.standard_price,
                    )
                    for bom_line in bom.bom_line_ids
                )

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.order') or 'New')
        res = super().create(vals_list)
        for order in res:
            # 1. Compute total_meal, registered_user_ids, and link to registrations
            order._compute_and_link_registered_users()
            # 2. Populate line_ids from session menu using the now-correct total_meal
            order._onchange_session_id()
            # Flush line_ids written by the onchange to DB so that
            # _onchange_line_ids() reads real persisted records (not NewId stubs)
            # whose product_id / BoM lookups work correctly.
            order.env.flush_all()
            order.invalidate_recordset(['line_ids', 'costing_ids'])
            # 3. Rebuild costing from the now-persisted line_ids
            order._onchange_line_ids()
            # Flush costing_ids to DB as well
            order.env.flush_all()
        return res


    def _compute_and_link_registered_users(self):
        """
        Called on every new order:
        1. Compute total_meal = registered users - approved meal-offs + approved guest meals.
        2. Populate registered_user_ids from the session's registered applications.
        3. Link this order into each matching registration's dining_order_ids.
        """
        Registration = self.env['dsl.sl.dining.registration']

        for order in self:
            if not order.session_id:
                continue

            session = order.session_id
            order_date = order.date.date() if order.date else fields.Date.today()

            # ── Registered users for this session ──
            registered_lines = session.application_ids.filtered(
                lambda l: l.parent_id.state == 'register' and l.parent_id.active
            )
            registered_users = registered_lines.mapped('parent_id.user_id')
            total_meal = len(registered_users)

            # ── Subtract approved meal-offs + collect meal-off user IDs ──
            meal_offs = self.env['dsl.sl.dining.meal.off'].search([
                ('session_id', '=', session.id),
                ('date', '=', order_date),
                ('state', '=', 'approve'),
            ])
            meal_off_user_ids = set(meal_offs.mapped('user_id').ids)
            total_meal -= len(meal_offs)

            # ── Add approved guest meals ──
            guest_meals = self.env['dsl.sl.dining.guest.meal'].search([
                ('session_id', '=', session.id),
                ('date', '=', order_date),
                ('state', '=', 'approve'),
            ])
            total_meal += sum(guest_meals.mapped('no_of_guest'))

            # ── Build registered user lines (exclude meal-off users) ──
            OrderUser = self.env['dsl.sl.dining.order.user']
            guest_meal_by_user = {}
            for gm in guest_meals:
                uid = gm.user_id.id
                guest_meal_by_user[uid] = guest_meal_by_user.get(uid, 0) + gm.no_of_guest

            # Unlink old records then create fresh ones
            old_lines = order.registered_user_line_ids
            order.write({'registered_user_line_ids': [(5, 0, 0)]})
            old_lines.unlink()

            # Build a map: user_id → registration_no
            reg_by_user = {}
            for reg_line in registered_lines:
                reg_by_user[reg_line.parent_id.user_id.id] = reg_line.parent_id.registration_no

            # Only include users who did NOT take meal off today
            active_users = registered_users.filtered(
                lambda u: u.id not in meal_off_user_ids
            )

            new_line_ids = []
            for u in active_users:
                line = OrderUser.create({
                    'user_id': u.id,
                    'registration_no': reg_by_user.get(u.id, ''),
                    'no_of_guest': guest_meal_by_user.get(u.id, 0),
                })
                new_line_ids.append(line.id)

            order.write({
                'total_meal': max(total_meal, 0),
                'registered_user_line_ids': [(6, 0, new_line_ids)],
            })

            # ── Link order only to registrations of active (non-meal-off) users ──
            registrations = Registration.search([
                ('state', '=', 'register'),
                ('user_id', 'in', active_users.ids),
                ('line_ids.session_id', '=', session.id),
            ])
            if registrations:
                registrations.write({
                    'dining_order_ids': [(4, order.id)],
                })

            # ── Increment used_meal on each registration line ──
            for reg in registrations:
                reg_line = reg.line_ids.filtered(
                    lambda l: l.session_id.id == session.id
                )
                if not reg_line:
                    continue
                reg_line = reg_line[0]
                guests = guest_meal_by_user.get(reg.user_id.id, 0)
                reg_line.sudo().write({
                    'used_meal': reg_line.used_meal + 1 + guests,
                })


    # ── State Actions ──
    def action_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_submit(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError('This order has no menu item lines. Please add Menu Items first.')

            # ── Validate: all products must have a BoM ──
            missing_bom = []
            for line in rec.line_ids:
                bom = self.env['mrp.bom'].search([
                    '|',
                    ('product_id', '=', line.product_id.id),
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                ], limit=1)
                if not bom:
                    missing_bom.append(line.product_id.display_name)

            if missing_bom:
                raise UserError(
                    'The following menu items have no Bill of Materials:\n'
                    + '\n'.join(f'  • {name}' for name in missing_bom)
                )

            # ── Clear old productions ──
            rec.production_ids.unlink()

            # ── Ensure costing is fresh ──
            rec._onchange_line_ids()

            # ── Determine Kitchen Order qty per line based on stock availability ──
            #
            #   • available   → product qty_available >= ordered qty
            #                   No Kitchen Order needed (stock is sufficient).
            #
            #   • low         → 0 < product qty_available < ordered qty
            #                   Create Kitchen Order for the available on-hand qty only.
            #
            #   • unavailable → product qty_available == 0
            #                   Create Kitchen Order for the full ordered qty
            #                   (everything must be produced).
            #
            costing_data = {}
            for line in rec.line_ids:
                if not line.product_id:
                    continue

                on_hand = line.product_id.qty_available
                ordered_qty = line.quantity or 1.0

                if on_hand >= ordered_qty:
                    # Fully available — no Kitchen Order needed
                    kitchen_qty = 0.0
                elif on_hand > 0:
                    # Partially available — Kitchen Order for the available portion
                    kitchen_qty = on_hand
                else:
                    # Completely unavailable — Kitchen Order for the full ordered qty
                    kitchen_qty = ordered_qty

                bom = self.env['mrp.bom'].search([
                    '|',
                    ('product_id', '=', line.product_id.id),
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                ], limit=1)

                if kitchen_qty > 0 and bom:
                    # ── Create MRP / Kitchen Order for the capped qty ──
                    self.env['mrp.production'].create({
                        'product_id': line.product_id.id,
                        'product_qty': kitchen_qty,
                        'bom_id': bom.id,
                        'dining_order_id': rec.id,
                        'is_dining': True,
                        'origin': rec.name,
                    })

                # ── Always aggregate costing for the full ordered qty ──
                if bom:
                    bom_output_qty = bom.product_qty or 1.0
                    for bom_line in bom.bom_line_ids:
                        pid = bom_line.product_id.id
                        component_qty = (bom_line.product_qty / bom_output_qty) * ordered_qty
                        if pid in costing_data:
                            costing_data[pid]['qty'] += component_qty
                        else:
                            costing_data[pid] = {
                                'product_id': pid,
                                'qty': component_qty,
                                'uom_id': bom_line.product_uom_id.id,
                                'cost': bom_line.product_id.standard_price,
                            }

            # ── Recreate costing lines ──
            rec.costing_ids.unlink()
            for data in costing_data.values():
                self.env['dsl.sl.dining.order.costing'].create({
                    'parent_id': rec.id,
                    'product_id': data['product_id'],
                    'quantity': data['qty'],
                    'uom_id': data['uom_id'],
                    'amount': data['cost'],
                })

            # ── Recompute menu item cost prices ──
            rec._recompute_menu_item_costs()

            rec.state = 'submit'

    def action_ready(self):
        for rec in self:
            rec.state = 'ready'

    def action_cancel(self):
        for rec in self:
            rec.state = 'cancel'

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_done(self):
        """Mark order as Done and zero-out the menu item products' on-hand stock.

        For each menu item line, any remaining on-hand quantity of that product
        is consumed (moved to Virtual Locations/Production) so the product
        qty_available goes to 0, reflecting that all food has been served.
        """
        stock_location = self.env.ref('stock.stock_location_stock', raise_if_not_found=False)
        if not stock_location:
            stock_location = self.env['stock.location'].search(
                [('usage', '=', 'internal'), ('complete_name', 'ilike', 'WH/Stock')], limit=1
            )
        if not stock_location:
            raise UserError(
                'Internal stock location (WH/Stock) not found. '
                'Please ensure the Inventory module is properly configured.'
            )

        virtual_location = self.env.ref('stock.location_production', raise_if_not_found=False)
        if not virtual_location:
            virtual_location = self.env['stock.location'].search(
                [('usage', '=', 'production')], limit=1
            )
        if not virtual_location:
            raise UserError(
                'Production virtual location not found. '
                'Please ensure the Inventory module is properly installed.'
            )
        for rec in self:
            if rec.state != 'ready':
                raise UserError('Only orders in Ready state can be marked as Done.')

            served_summary = []

            for line in rec.line_ids:
                if not line.product_id:
                    continue

                ordered_qty = line.quantity or 0.0

                # Get actual on-hand across all child locations of stock_location
                quants = self.env['stock.quant'].sudo().search([
                    ('product_id', '=', line.product_id.id),
                    ('location_id', 'child_of', stock_location.id),
                    ('quantity', '>', 0),
                ])
                on_hand = sum(quants.mapped('quantity'))

                # Served qty = what's physically available, capped to ordered qty
                served = min(on_hand, ordered_qty) if on_hand > 0 else 0.0

                # ── Always update the line regardless of stock availability ──
                line.sudo().write({
                    'quantity': served,
                    'served_qty': served,
                })

                # ── Consume stock directly via quant update ──
                if served > 0:
                    remaining = served
                    for quant in quants:
                        if remaining <= 0:
                            break
                        consume = min(quant.quantity, remaining)
                        self.env['stock.quant'].sudo()._update_available_quantity(
                            line.product_id,
                            quant.location_id,
                            -consume,
                        )
                        remaining -= consume

                served_summary.append(
                    f'  • {line.product_id.display_name}: '
                    f'{served:.2f} served (ordered {ordered_qty:.2f}, on hand {on_hand:.2f})'
                )

            rec.state = 'done'

            # ── Post chatter summary ──
            if served_summary:
                rec.message_post(
                    body='<b>Done — Served Summary:</b><br/>' + '<br/>'.join(served_summary),
                    message_type='notification',
                )

    # ── Create PO Button (draft only) ──
    def action_create_po(self):
        self.ensure_one()
        if not self.costing_ids:
            raise UserError(
                'No raw material lines found. Please submit the order first to generate costing.'
            )
        # Check if dining vendors exist
        vendors = self.env['dsl.sl.dining.vendor'].search([])
        if not vendors:
            raise UserError(
                'No Dining Vendors configured. Please add vendors in Dining Management → Vendors first.'
            )
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Purchase Order',
            'res_model': 'dsl.sl.dining.create.po.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_order_id': self.id,
            },
        }

    # ── Smart Button Actions ──
    def action_view_productions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Orders',
            'res_model': 'mrp.production',
            'view_mode': 'list,form',
            'domain': [('dining_order_id', '=', self.id)],
            'context': {'default_dining_order_id': self.id},
        }

    def action_view_purchase_orders(self):
        self.ensure_one()
        po_ids = self.purchase_order_ids.ids
        if len(po_ids) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Purchase Order',
                'res_model': 'purchase.order',
                'res_id': po_ids[0],
                'view_mode': 'form',
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Orders',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', po_ids)],
            'target': 'current',
        }
