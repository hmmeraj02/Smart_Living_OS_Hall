# -*- coding: utf-8 -*-
from odoo import models, fields
from odoo.exceptions import UserError


class MrpProductionDining(models.Model):
    _inherit = 'mrp.production'

    dining_order_id = fields.Many2one(
        'dsl.sl.dining.order',
        string='Dining Order',
        ondelete='set null',
        index=True,
    )

    is_dining = fields.Boolean(
        string='Is Dining',
        default=False,
        help='If enabled, this Manufacturing Order will be visible in the Kitchen menu.',
    )

    def write(self, vals):
        result = super().write(vals)
        if 'state' in vals:
            dining_orders = self.mapped('dining_order_id').filtered(lambda o: o)
            for order in dining_orders:
                if order.state == 'submit':
                    all_done = all(
                        p.state == 'done'
                        for p in order.production_ids
                    )
                    if all_done and order.production_ids:
                        order.state = 'ready'
        return result

    def action_order_complete(self):
        """Confirm + immediately produce all selected Manufacturing Orders.

        Directly calls _post_inventory() — the Odoo 18 internal method that
        processes all stock moves and updates on-hand quants — bypassing all
        wizard checks (backorder, consumption, quantity produced).
        """
        errors = []
        for production in self:
            if production.state == 'done':
                continue
            if production.state == 'cancel':
                errors.append(
                    f'{production.name}: cannot complete a cancelled order.'
                )
                continue
            try:
                # Step 1 – confirm if still draft
                if production.state == 'draft':
                    production.action_confirm()

                # Step 2 – set full qty to produce
                production.qty_producing = production.product_qty

                # Step 3 – auto-fill all raw move quantities from qty_producing
                production._set_qty_producing()

                # Step 4 – mark raw moves as picked (required before _post_inventory)
                production.move_raw_ids.filtered(
                    lambda m: m.state not in ('done', 'cancel')
                ).picked = True

                # Step 5 – post inventory: processes stock moves, updates quants
                # This is exactly what button_mark_done() calls after wizard checks
                production.with_context(no_procurement=True)._post_inventory(
                    cancel_backorder=True
                )

                # Step 6 – write done state (mirrors button_mark_done final write)
                production.write({
                    'state': 'done',
                    'date_finished': fields.Datetime.now(),
                    'priority': '0',
                    'is_locked': True,
                })

            except Exception as exc:
                errors.append(f'{production.name}: {exc}')

        if errors:
            raise UserError(
                'The following orders could not be completed:\n'
                + '\n'.join(f'  • {e}' for e in errors)
            )
