# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlCoreRequisitionExtension(models.Model):
    _inherit = 'dsl.sl.core.requisition'

    supply_status = fields.Selection([
        ('demand', 'Demand Raised'),
        ('approved', 'Store Approved'),
        ('dispatched', 'In-Transit'),
        ('delivered', 'Delivered & Handed Over'),
        ('partial', 'Partially Delivered'),
        ('cancelled', 'Cancelled'),
    ], string='Supply Chain Status', default='demand', tracking=True)

    dispatch_challan_no = fields.Char(
        string='Dispatch Challan No',
        copy=False,
        tracking=True,
    )
    driver_info = fields.Char(
        string='Driver / Logistics Details',
        tracking=True,
        help='Driver name, phone, or campus delivery van registration.',
    )
    dispatch_date = fields.Datetime(
        string='Dispatch Time',
        tracking=True,
    )
    custody_ids = fields.One2many(
        'dsl.sl.supply.chain.custody',
        'requisition_id',
        string='Custody Handover Receipts',
    )
    total_requested_qty = fields.Float(
        string='Total Requested Qty',
        compute='_compute_supply_chain_totals',
        store=True,
    )
    total_dispatched_qty = fields.Float(
        string='Total Dispatched Qty',
        compute='_compute_supply_chain_totals',
        store=True,
    )
    total_received_qty = fields.Float(
        string='Total Received Qty',
        compute='_compute_supply_chain_totals',
        store=True,
    )
    total_pending_qty = fields.Float(
        string='Total Pending Qty',
        compute='_compute_supply_chain_totals',
        store=True,
    )
    latest_receiver_name = fields.Char(
        string='Latest Recipient',
        compute='_compute_latest_receiver',
        store=True,
    )

    @api.depends('requisition_line_ids.quantity', 'requisition_line_ids.dispatched_qty', 'requisition_line_ids.received_qty')
    def _compute_supply_chain_totals(self):
        for rec in self:
            req_qty = sum(rec.requisition_line_ids.mapped('quantity'))
            disp_qty = sum(rec.requisition_line_ids.mapped('dispatched_qty'))
            recv_qty = sum(rec.requisition_line_ids.mapped('received_qty'))
            rec.total_requested_qty = req_qty
            rec.total_dispatched_qty = disp_qty
            rec.total_received_qty = recv_qty
            rec.total_pending_qty = max(0.0, req_qty - recv_qty)

    @api.depends('custody_ids.receiver_name', 'custody_ids.handover_date')
    def _compute_latest_receiver(self):
        for rec in self:
            if rec.custody_ids:
                latest = rec.custody_ids.sorted('handover_date', reverse=True)[0]
                rec.latest_receiver_name = f"{latest.receiver_name} ({latest.receiver_id_card})"
            else:
                rec.latest_receiver_name = ""


class DslSlCoreRequisitionLineExtension(models.Model):
    _inherit = 'dsl.sl.core.requisition.line'

    dispatched_qty = fields.Float(
        string='Dispatched Qty',
        default=0.0,
    )
    received_qty = fields.Float(
        string='Received Qty',
        default=0.0,
    )
    pending_qty = fields.Float(
        string='Pending Qty',
        compute='_compute_pending_qty',
        store=True,
    )

    @api.depends('quantity', 'received_qty')
    def _compute_pending_qty(self):
        for line in self:
            line.pending_qty = max(0.0, (line.quantity or 0.0) - (line.received_qty or 0.0))
