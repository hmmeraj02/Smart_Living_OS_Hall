# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningRegistrationLine(models.Model):
    _name = 'dsl.sl.dining.registration.line'
    _description = 'Dining Registration Line'
    _order = 'id'

    parent_id = fields.Many2one(
        'dsl.sl.dining.registration',
        string='Registration',
        required=True,
        ondelete='cascade',
    )
    active = fields.Boolean(default=True)
    note = fields.Text(string='Note')

    type_id = fields.Many2one(
        'dsl.sl.dining.type',
        string='Dining Type',
        ondelete='restrict',
    )
    session_id = fields.Many2one(
        'dsl.sl.dining.session',
        string='Session',
        ondelete='restrict',
    )
    time_details = fields.Text(
        related='session_id.time_details',
        string='Time',
        readonly=True,
    )
    registration_no = fields.Char(
        related='parent_id.registration_no',
        string='Registration No',
        store=True,
        readonly=True,
    )
    amount = fields.Float(
        string='Meal Rate',
        related='session_id.menu_id.total_meal_rate',
        store=True,
    )
    is_cancelled = fields.Boolean(
        string='Cancelled',
        default=False,
        tracking=True,
        help='Set by portal user to cancel this individual session line.',
    )

    # ── Meal Tracking ──
    total_meal = fields.Integer(
        string='Total Meal', readonly=True,
        help='Working days in the registration month (excluding session off days).',
    )
    used_meal = fields.Integer(
        string='Used Meal', readonly=True,
        help='Meals consumed so far (1 per dining order + guest meals).',
    )
    balance_meal = fields.Integer(
        string='Balance Meal',
        compute='_compute_balance_meal',
        store=True,
        readonly=True,
    )

    @api.depends('total_meal', 'used_meal')
    def _compute_balance_meal(self):
        for rec in self:
            rec.balance_meal = rec.total_meal - rec.used_meal


    # ── Weekly product summary (computed, shown as readable text) ──
    weekly_product_summary = fields.Text(
        string='Weekly Menu Summary',
        compute='_compute_weekly_product_summary',
        store=False,
    )

    @api.depends('session_id', 'session_id.menu_id', 'session_id.menu_id.line_ids',
                 'session_id.menu_id.line_ids.food_line_ids')
    def _compute_weekly_product_summary(self):
        """
        Show a weekly grouped product list (unique products across all days).
        Does NOT show per-day breakdown or quantities — only product names grouped by week.
        """
        for rec in self:
            if not rec.session_id or not rec.session_id.menu_id:
                rec.weekly_product_summary = ''
                continue

            menu = rec.session_id.menu_id
            lines = menu.line_ids.sorted('date_no')
            summary_parts = []

            # Group day lines into weeks (days 1-7, 8-14, 15-21, 22-28, 29-31)
            weeks = [
                ('Week 1', [l for l in lines if 1 <= l.date_no <= 7]),
                ('Week 2', [l for l in lines if 8 <= l.date_no <= 14]),
                ('Week 3', [l for l in lines if 15 <= l.date_no <= 21]),
                ('Week 4', [l for l in lines if 22 <= l.date_no <= 28]),
                ('Week 5', [l for l in lines if 29 <= l.date_no <= 31]),
            ]
            for week_label, week_lines in weeks:
                products = set()
                for day_line in week_lines:
                    for food in day_line.food_line_ids:
                        if food.product_id:
                            products.add(food.product_id.name)
                if products:
                    summary_parts.append(
                        f"{week_label}: {', '.join(sorted(products))}"
                    )

            meal_rate = rec.session_id.menu_id.total_meal_rate
            rate_line = f"Meal Rate: {meal_rate:.2f}"
            rec.weekly_product_summary = '\n'.join(summary_parts) + f'\n{rate_line}'
