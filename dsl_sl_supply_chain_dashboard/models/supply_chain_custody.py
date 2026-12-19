# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class DslSlSupplyChainCustody(models.Model):
    _name = 'dsl.sl.supply.chain.custody'
    _description = 'Smart Living Supply Chain Handover & Custody Receipt'
    _order = 'handover_date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Receipt / GRN No',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True,
    )
    requisition_id = fields.Many2one(
        'dsl.sl.core.requisition',
        string='Requisition Ref',
        tracking=True,
        ondelete='set null',
    )
    picking_id = fields.Many2one(
        'stock.picking',
        string='Stock Transfer / Challan',
        tracking=True,
        ondelete='set null',
    )
    hall_id = fields.Many2one(
        'dsl.sl',
        string='Destination Hall',
        required=True,
        tracking=True,
    )
    room_id = fields.Many2one(
        'dsl.room',
        string='Destination Room',
        tracking=True,
    )
    receiver_name = fields.Char(
        string='Recipient Full Name',
        required=True,
        tracking=True,
        help='Full legal or staff name of the person physically receiving the goods.',
    )
    receiver_id_card = fields.Char(
        string='Staff / Student ID',
        required=True,
        tracking=True,
        help='University employee ID (e.g. EMP-9402) or resident student ID.',
    )
    receiver_designation = fields.Char(
        string='Designation / Role',
        default='Hall Supervisor',
        tracking=True,
    )
    receiver_phone = fields.Char(
        string='Recipient Phone',
        tracking=True,
    )
    handover_date = fields.Datetime(
        string='Handover Date & Time',
        default=fields.Datetime.now,
        required=True,
        tracking=True,
    )
    goods_condition = fields.Selection([
        ('intact', '100% Intact / Verified'),
        ('minor_defect', 'Minor Cosmetic Flaw / Accepted'),
        ('damaged', 'Damaged / Discrepancy Flagged'),
    ], string='Goods Condition', default='intact', required=True, tracking=True)

    verification_method = fields.Selection([
        ('signature', 'Digital Signature Acknowledgment'),
        ('digital_pin', 'PIN / OTP Verified'),
        ('physical_challan', 'Signed Delivery Challan Scan'),
    ], string='Verification Method', default='signature', required=True, tracking=True)

    notes = fields.Text(string='Handover Inspection Remarks')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_transit', 'In-Transit'),
        ('verified', 'Verified & Received'),
        ('rejected', 'Rejected / Returned'),
    ], string='Receipt Status', default='verified', tracking=True)

    received_by_user_id = fields.Many2one(
        'res.users',
        string='Verified By User',
        default=lambda self: self.env.user,
        tracking=True,
    )
    line_ids = fields.One2many(
        'dsl.sl.supply.chain.custody.line',
        'custody_id',
        string='Handover Items',
    )
    total_qty_received = fields.Float(
        string='Total Qty Received',
        compute='_compute_total_qty',
        store=True,
    )

    @api.depends('line_ids.qty_received')
    def _compute_total_qty(self):
        for rec in self:
            rec.total_qty_received = sum(rec.line_ids.mapped('qty_received'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                seq = self.env['ir.sequence'].next_by_code('dsl.sl.supply.chain.custody')
                vals['name'] = seq or f"GRN-{fields.Date.today().strftime('%Y%m')}-{self.env['dsl.sl.supply.chain.custody'].search_count([]) + 1:04d}"
        return super().create(vals_list)

    def action_confirm_receipt(self):
        for rec in self:
            rec.state = 'verified'
            if rec.requisition_id:
                rec.requisition_id.supply_status = 'delivered'


class DslSlSupplyChainCustodyLine(models.Model):
    _name = 'dsl.sl.supply.chain.custody.line'
    _description = 'Smart Living Supply Chain Handover Item Line'

    custody_id = fields.Many2one(
        'dsl.sl.supply.chain.custody',
        string='Custody Receipt',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
    )
    qty_requested = fields.Float(string='Requested Qty', default=0.0)
    qty_dispatched = fields.Float(string='Dispatched Qty', default=0.0)
    qty_received = fields.Float(string='Received Qty', default=1.0, required=True)
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        related='product_id.uom_id',
        readonly=True,
    )
    condition_note = fields.Char(string='Condition / Serial #')
