# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DslSmartBillingCollectionAllocation(models.Model):
    _name = "dsl.smart.billing.collection.allocation"
    _description = "Hall Collection Invoice Allocation"

    collection_id = fields.Many2one(
        "dsl.smart.billing.collection", required=True, ondelete="cascade", index=True,
    )
    fee_id = fields.Many2one("dsl.smart.billing.fee", required=False, readonly=True)
    invoice_id = fields.Many2one("account.move", required=True, readonly=True)
    sl_id = fields.Many2one("dsl.sl", string="Hall", compute="_compute_sl_id", store=True, index=True)
    currency_id = fields.Many2one(related="collection_id.currency_id")
    amount = fields.Monetary(string="Applied Amount", required=True, readonly=True)

    @api.depends("fee_id.sl_id", "invoice_id", "collection_id.sl_id")
    def _compute_sl_id(self):
        for rec in self:
            hall = rec.fee_id.sl_id if rec.fee_id else False
            if not hall and rec.invoice_id and hasattr(rec.collection_id, "_resolve_hall_for_invoice"):
                hall = rec.collection_id._resolve_hall_for_invoice(rec.invoice_id)
            if not hall and rec.collection_id.sl_id:
                hall = rec.collection_id.sl_id
            rec.sl_id = hall
