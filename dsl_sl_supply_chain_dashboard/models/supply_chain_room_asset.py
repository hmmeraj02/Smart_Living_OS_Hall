# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class DslSlSupplyChainRoomAsset(models.Model):
    _name = 'dsl.sl.supply.chain.room.asset'
    _description = 'Smart Living Room Asset Deployment & Scrap Log'
    _order = 'allocation_date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Asset Tag / Code',
        required=True,
        tracking=True,
        help='Unique campus asset identifier e.g. AST-RASG-304-BED-01',
    )
    hall_id = fields.Many2one(
        'dsl.sl',
        string='Residence Hall',
        required=True,
        tracking=True,
    )
    level_id = fields.Many2one(
        'dsl.level',
        string='Floor / Level',
        tracking=True,
    )
    room_id = fields.Many2one(
        'dsl.room',
        string='Room',
        required=True,
        tracking=True,
    )
    student_id = fields.Many2one(
        'dsl.student',
        string='Allocated Resident',
        tracking=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Asset Item / Product',
        required=True,
        tracking=True,
    )
    serial_number = fields.Char(
        string='Serial No / Manufacturer Batch',
        tracking=True,
    )
    quantity = fields.Float(
        string='Deployed Qty',
        default=1.0,
        required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        related='product_id.uom_id',
        readonly=True,
    )
    allocation_date = fields.Date(
        string='Deployment Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    status = fields.Selection([
        ('in_use', 'Active / In-Use'),
        ('maintenance', 'Under Repair'),
        ('scrap', 'Damaged / Scrapped'),
    ], string='Status', default='in_use', required=True, tracking=True)

    condition = fields.Selection([
        ('good', 'Good / Operational'),
        ('fair', 'Fair / Minor Wear'),
        ('poor', 'Poor / Needs Replacement'),
    ], string='Physical Condition', default='good', tracking=True)

    notes = fields.Text(string='Maintenance & Inspection Log')
    custody_id = fields.Many2one(
        'dsl.sl.supply.chain.custody',
        string='Originating Handover GRN',
        ondelete='set null',
    )

    def action_mark_maintenance(self):
        for rec in self:
            rec.status = 'maintenance'

    def action_mark_scrap(self):
        for rec in self:
            rec.status = 'scrap'

    def action_mark_in_use(self):
        for rec in self:
            rec.status = 'in_use'
