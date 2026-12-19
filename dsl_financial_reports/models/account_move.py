# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    dsl_hall_id = fields.Many2one(
        'dsl.sl', string='Hall', compute='_compute_dsl_hall_id', store=True, readonly=False,
        index='btree_not_null', copy=False,
        help="Hall this entry belongs to for hall-wise financial statements. Derived from the allocation, "
             "billing hall, collection or utility bill; entries without a source stay un-assigned (common/head office). "
             "Set it manually to override.")

    @api.depends('hall_billing_hall_id', 'sl_allocation_id.sl_id', 'sl_allocation_renew_id.sl_id',
                 'origin_payment_id.hall_billing_collection_id.sl_id')
    def _compute_dsl_hall_id(self):
        utility_halls = self._dsl_utility_hall_map()
        for move in self:
            move.dsl_hall_id = move._dsl_find_hall(utility_halls)

    def _dsl_find_hall(self, utility_halls=None):
        self.ensure_one()
        hall = (
            self.hall_billing_hall_id
            or self.sl_allocation_id.sl_id
            or self.sl_allocation_renew_id.sl_id
            or self.origin_payment_id.hall_billing_collection_id.sl_id
        )
        if hall:
            return hall
        hall_id = (utility_halls or {}).get(self.id)
        return self.env['dsl.sl'].browse(hall_id) if hall_id else self.env['dsl.sl']

    def _dsl_utility_hall_map(self):
        """move id -> hall id for utility bills posted to accounting."""
        ids = [i for i in self.ids if i]
        if not ids or 'dsl.sl.utility.bill' not in self.env:
            return {}
        bills = self.env['dsl.sl.utility.bill'].sudo().search_read(
            [('move_id', 'in', ids), ('sl_id', '!=', False)], ['move_id', 'sl_id'])
        return {b['move_id'][0]: b['sl_id'][0] for b in bills}

    @api.model
    def _dsl_backfill_halls(self):
        """Compute the hall of all entries (used after install and by the "Re-sync halls" action)."""
        moves = self.sudo().with_context(active_test=False).search([])
        moves._compute_dsl_hall_id()
        return True


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    dsl_hall_id = fields.Many2one(
        'dsl.sl', string='Hall', related='move_id.dsl_hall_id', store=True, index='btree_not_null',
        precompute=False)
