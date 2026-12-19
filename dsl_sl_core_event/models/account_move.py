# -*- coding: utf-8 -*-
from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    # ── Hook: auto-confirm SL registrations when invoice becomes paid ──
    def _compute_payment_state(self):
        """Extend payment_state recomputation to auto-confirm SL registrations."""
        super()._compute_payment_state()
        self._auto_confirm_sl_registrations()

    def _auto_confirm_sl_registrations(self):
        """If this invoice is now paid, confirm linked draft SL event registrations."""
        paid = self.filtered(lambda m: m.payment_state in ('paid', 'in_payment'))
        if not paid:
            return
        draft_regs = self.env['event.registration'].sudo().search([
            ('sl_invoice_id', 'in', paid.ids),
            ('state', '=', 'draft'),
        ])
        if draft_regs:
            draft_regs.sudo().action_confirm()


class AccountPayment(models.Model):
    """Fallback hook: when a payment is posted, also check for SL event confirmations.
    Covers the case where action_post() finalises reconciliation in one shot."""
    _inherit = 'account.payment'

    def action_post(self):
        res = super().action_post()
        # Flush so that payment_state computed fields are up to date
        self.env.flush_all()
        # Find invoices reconciled with this payment that are now paid
        reconciled = self.mapped('reconciled_invoice_ids').filtered(
            lambda m: m.payment_state in ('paid', 'in_payment')
        )
        if reconciled:
            draft_regs = self.env['event.registration'].sudo().search([
                ('sl_invoice_id', 'in', reconciled.ids),
                ('state', '=', 'draft'),
            ])
            if draft_regs:
                draft_regs.sudo().action_confirm()
        return res
