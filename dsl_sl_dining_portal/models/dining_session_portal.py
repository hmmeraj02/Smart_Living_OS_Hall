# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlDiningSessionPortal(models.Model):
    _inherit = 'dsl.sl.dining.session'

    # ── Portal ──
    portal_open = fields.Boolean(
        string='Portal Registration Open',
        default=False,
        tracking=True,
        help='When enabled, portal users can register for this session.',
    )

    # ── Portal Menu Summary (same format as backend weekly_product_summary) ──
    portal_menu_summary = fields.Text(
        string='Portal Menu Summary',
        compute='_compute_portal_menu_summary',
        store=False,
    )

    @api.depends('menu_id', 'menu_id.line_ids', 'menu_id.line_ids.food_line_ids',
                 'menu_id.total_meal_rate')
    def _compute_portal_menu_summary(self):
        """
        Groups menu day lines into weeks and lists unique product names per week,
        followed by the Meal Rate — matching the backend weekly_product_summary format.
        """
        for rec in self:
            if not rec.menu_id or not rec.menu_id.line_ids:
                rec.portal_menu_summary = ''
                continue

            lines = rec.menu_id.line_ids.sorted('date_no')
            weeks = [
                ('Week 1', [l for l in lines if 1 <= l.date_no <= 7]),
                ('Week 2', [l for l in lines if 8 <= l.date_no <= 14]),
                ('Week 3', [l for l in lines if 15 <= l.date_no <= 21]),
                ('Week 4', [l for l in lines if 22 <= l.date_no <= 28]),
                ('Week 5', [l for l in lines if 29 <= l.date_no <= 31]),
            ]
            parts = []
            for label, week_lines in weeks:
                products = set()
                for day in week_lines:
                    for food in day.food_line_ids:
                        if food.product_id:
                            products.add(food.product_id.name)
                if products:
                    parts.append(f"{label}: {', '.join(sorted(products))}")

            rate = rec.menu_id.total_meal_rate
            rec.portal_menu_summary = '\n'.join(parts) + (
                f'\nMeal Rate: {rate:.2f}' if rate else ''
            )

    # ── Portal Actions ──
    def action_toggle_portal_open(self):
        for rec in self:
            rec.portal_open = not rec.portal_open

    def action_view_applications(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Registrations',
            'res_model': 'dsl.sl.dining.registration.line',
            'view_mode': 'list,form',
            'domain': [('session_id', '=', self.id)],
            'context': {'default_session_id': self.id},
        }
