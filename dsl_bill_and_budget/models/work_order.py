# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class WorkOrder(models.Model):
    _name = 'work.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Work Order No'

    name = fields.Char('Work Order Number', required=True)
    work_order_number = fields.Char('Work Order Name')
    cost_center_id = fields.Many2one('job.center', string='Cost Center')
    job_create_id = fields.Many2one(
        'job.create',
        string='Job Name',
        domain="[('job_center_id', '=', cost_center_id)]"
    )
    budget_name = fields.Char(
        string='Budget Name',
        compute='_compute_budget_name',
        store=True,
        readonly=False,
    )
    term_condition = fields.Text('Term And Condition')
    vendor_name = fields.Many2one(
        comodel_name="res.partner",
        string='Vendor Name',
        store=True,
    )
    note = fields.Text('Note')
    attachment_file = fields.Binary('Attachment File')
    attachment_filename = fields.Char('File Name')
    url_link = fields.Char('URL Link', help='Enter a URL to link to a site')
    is_only_unit_price = fields.Boolean(string='Only Unit Price', default=False)
    subtotal = fields.Float('Subtotal', compute='_compute_subtotal', store=True)
    items = fields.One2many('work.order.items', 'summary_id', string='Items')

    @api.depends('job_create_id')
    def _compute_budget_name(self):
        for record in self:
            if record.job_create_id:
                job_summary = self.env['job.summary'].search(
                    [('job_create_id', '=', record.job_create_id.id), ('state', '=', 'approved')],
                    limit=1
                )
                if not job_summary:
                    job_summary = self.env['job.summary'].search(
                        [('job_create_id', '=', record.job_create_id.id)],
                        limit=1
                    )
                if job_summary and job_summary.budget_name:
                    record.budget_name = job_summary.budget_name
                elif job_summary and job_summary.name:
                    record.budget_name = job_summary.name
                else:
                    record.budget_name = False
            else:
                record.budget_name = False

    @api.onchange('cost_center_id')
    def _onchange_cost_center_id(self):
        if self.cost_center_id and self.job_create_id and self.job_create_id.job_center_id != self.cost_center_id:
            self.job_create_id = False
            self.budget_name = False

    @api.onchange('job_create_id')
    def _onchange_job_create_id(self):
        if self.job_create_id:
            if self.job_create_id.job_center_id and not self.cost_center_id:
                self.cost_center_id = self.job_create_id.job_center_id
            job_summary = self.env['job.summary'].search(
                [('job_create_id', '=', self.job_create_id.id), ('state', '=', 'approved')],
                limit=1
            )
            if not job_summary:
                job_summary = self.env['job.summary'].search(
                    [('job_create_id', '=', self.job_create_id.id)],
                    limit=1
                )
            if job_summary and job_summary.budget_name:
                self.budget_name = job_summary.budget_name
            elif job_summary and job_summary.name:
                self.budget_name = job_summary.name
            else:
                self.budget_name = False
        else:
            self.budget_name = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                raise ValidationError(_("Work Order Number is required before saving Work Order."))
        return super().create(vals_list)

    @api.depends('items.total', 'items.unit_price', 'is_only_unit_price')
    def _compute_subtotal(self):
        for record in self:
            if record.is_only_unit_price:
                record.subtotal = sum(record.items.mapped('unit_price'))
            else:
                record.subtotal = sum(record.items.mapped('total'))

    @api.onchange('is_only_unit_price')
    def _onchange_is_only_unit_price(self):
        for item in self.items:
            if self.is_only_unit_price:
                item.total = item.unit_price or 0.0
            else:
                item.total = (item.quantity or 0.0) * (item.unit_price or 0.0)
        self._compute_subtotal()

    def write(self, vals):
        res = super(WorkOrder, self).write(vals)
        if 'is_only_unit_price' in vals:
            for record in self:
                record.items._compute_total()
                record._compute_subtotal()
        return res


class WorkOrderItems(models.Model):
    _name = 'work.order.items'
    _description = 'Work Order Items'
    _rec_name = 'item_name'

    summary_id = fields.Many2one('work.order', string='Work Order Summary')
    name = fields.Char('Name')
    item_name = fields.Char(string='Item Name')
    quantity = fields.Float('Quantity')
    unit_price = fields.Float('Unit Price')
    total = fields.Float('Total', compute='_compute_total', store=True)
    unit = fields.Selection([
        ("bag", "BAG"),
        ("box", "BOX"),
        ("cft", "CFT"),
        ("dollar", "DOLLAR"),
        ("floor", "FLOOR"),
        ("foot", "FOOT"),
        ("gm", "GM"),
        ("inch", "INCH"),
        ("kg", "KG"),
        ("liter", "LITER"),
        ("mbps", "MBPS"),
        ("meter", "METER"),
        ("ml", "ML"),
        ("node", "NODE"),
        ("package", "PACKAGE"),
        ("pair", "PAIR"),
        ("per month", "PER MONTH"),
        ("person", "PERSON"),
        ("pices", "PICES"),
        ("pkt", "PKT"),
        ("ream", "REAM"),
        ("set", "SET"),
        ("sft", "SFT"),
        ("taka", "TAKA"),
        ("ton", "TON"),
        ("yards", "YARDS"),
        ("year", "YEAR"),
    ])

    @api.depends('quantity', 'unit_price', 'summary_id.is_only_unit_price')
    def _compute_total(self):
        for record in self:
            is_only_up = record.summary_id.is_only_unit_price if record.summary_id else self.env.context.get('default_is_only_unit_price', False)
            if is_only_up:
                record.total = record.unit_price or 0.0
            else:
                record.total = (record.quantity or 0.0) * (record.unit_price or 0.0)

    @api.onchange('quantity', 'unit_price')
    def _onchange_quantity_unit_price(self):
        is_only_up = self.summary_id.is_only_unit_price if self.summary_id else self.env.context.get('default_is_only_unit_price', False)
        if is_only_up:
            self.total = self.unit_price or 0.0
        else:
            self.total = (self.quantity or 0.0) * (self.unit_price or 0.0)
