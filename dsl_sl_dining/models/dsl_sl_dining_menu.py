# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningMenu(models.Model):
    _name = 'dsl.sl.dining.menu'
    _description = 'Dining Menu'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Menu Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
    ], string='Status', default='draft', tracking=True)

    # ── Lines ──
    line_ids = fields.One2many(
        'dsl.sl.dining.menu.line',
        'parent_id',
        string='Daily Lines',
    )
    menu_product_ids = fields.One2many(
        'dsl.sl.product.amount',
        'parent_id',
        string='Product Amounts',
    )

    # ── Available products (from food lines) — used as domain source ──
    available_food_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_available_food_product_ids',
        string='Available Food Products',
        store=False,
    )

    # ── Costing ──
    total_profit = fields.Float(string='Total Profit')
    total_meal_rate = fields.Float(
        string='Total Meal Rate',
        compute='_compute_total_meal_rate',
        store=True,
        tracking=True,
    )

    # ── Computed ──
    @api.depends('line_ids.food_line_ids.product_id')
    def _compute_available_food_product_ids(self):
        for rec in self:
            rec.available_food_product_ids = rec.line_ids.food_line_ids.mapped('product_id')

    @api.depends('menu_product_ids.sub_total', 'menu_product_ids.profit', 'total_profit')
    def _compute_total_meal_rate(self):
        for rec in self:
            total_sub = sum(rec.menu_product_ids.mapped('sub_total'))
            total_profit_lines = sum(rec.menu_product_ids.mapped('profit'))
            rec.total_meal_rate = total_sub + total_profit_lines + rec.total_profit

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.menu') or 'New')
        return super().create(vals_list)

    # ── Actions ──
    def action_submit(self):
        for rec in self:
            rec.state = 'submit'

    def action_set_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_generate_dates(self):
        """Generate daily lines 1 to 31 if not already present."""
        for rec in self:
            existing_days = rec.line_ids.mapped('date_no')
            to_create = []
            for day in range(1, 32):
                if day not in existing_days:
                    to_create.append({
                        'parent_id': rec.id,
                        'date_no': day,
                        'active': True,
                    })
            if to_create:
                self.env['dsl.sl.dining.menu.line'].create(to_create)

    def action_compute_products(self):
        """Button action — delegates to the shared sync method."""
        self._sync_product_amounts()

    def _sync_product_amounts(self):
        """
        Shared method called both by the button and by food line CRUD hooks.
        - Creates a dsl.sl.product.amount line for every product in food lines.
          Sets amount = product sell price (lst_price) on creation.
        - Updates quantity (computed) automatically via _compute_quantity.
        - Removes lines whose product no longer appears in any food line.
        """
        for rec in self:
            food_product_ids = set(
                rec.line_ids.food_line_ids.mapped('product_id').ids
            )
            existing = {pa.product_id.id: pa for pa in rec.menu_product_ids}

            # Create missing product amount lines
            for pid in food_product_ids:
                if pid not in existing:
                    product = self.env['product.product'].browse(pid)
                    self.env['dsl.sl.product.amount'].create({
                        'parent_id': rec.id,
                        'product_id': pid,
                        'amount': product.standard_price or 0.0,
                    })

            # Remove stale lines whose product is no longer in food lines
            for pid, pa in list(existing.items()):
                if pid not in food_product_ids:
                    pa.unlink()
