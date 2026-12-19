# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DisposalApproval(models.Model):
    _name = "disposal.approval"
    _description = "Asset & Inventory Disposal Approval"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True,
    )
    date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    requisition_team_id = fields.Many2one(
        'dsl.requisition.team',
        string="Requisition Team",
        default=lambda self: self.env.user._get_default_requisition_team(),
        tracking=True,
        index=True,
        help="Optional Requisition Team assigned to this disposal request.",
    )
    disposal_type = fields.Selection([
        ('scrap', 'Scrap'),
        ('auction', 'Auction'),
        ('write_off', 'Write-Off'),
        ('donation', 'Donation'),
        ('recycle', 'E-Waste / Recycle'),
        ('damaged', 'Damaged / Lost'),
    ], string="Disposal Type", default='scrap', required=True, tracking=True)

    subject = fields.Char(string="Disposal Subject", required=True, tracking=True)
    department_id = fields.Many2one('hr.department', string="Department", tracking=True)
    committee_id = fields.Many2one('disposal.committee', string="Disposal Committee", tracking=True)
    responsible_id = fields.Many2one(
        'hr.employee',
        string="Responsible",
        default=lambda self: self.env.user.employee_id,
        tracking=True,
    )
    approved_by_id = fields.Many2one('hr.employee', string="Approved By", readonly=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('under_review', 'Under Review'),
        ('approved', 'Approved'),
        ('disposed', 'Disposed'),
        ('cancel', 'Cancelled'),
    ], string="Status", default='draft', readonly=True, copy=False, tracking=True)

    total_value = fields.Float(
        string="Value (BDT)",
        compute="_compute_total_value",
        store=True,
        tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )
    attachment_file = fields.Binary(string="Attach Hardcopy / Survey", attachment=True)
    attachment_filename = fields.Char(string="Attachment Filename")
    notes = fields.Text(string="Justification / Committee Resolution")

    line_ids = fields.One2many(
        'disposal.approval.line',
        'disposal_id',
        string="Disposal Items",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('disposal.approval') or _('New')
        return super().create(vals_list)

    @api.depends('line_ids.estimated_value', 'line_ids.quantity')
    def _compute_total_value(self):
        for rec in self:
            rec.total_value = sum(line.estimated_value for line in rec.line_ids)

    def action_submit(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Please add at least one product line for disposal."))
        self.write({'state': 'under_review'})

    def action_approve(self):
        self.ensure_one()
        user = self.env.user
        is_mgr = (
            self.env.is_superuser()
            or self.env.is_admin()
            or user.has_group('dsl_general_requisition.group_requisition_manager')
            or user.has_group('dsl_general_requisition.group_requisition_dept_manager')
        )
        is_committee_lead = bool(
            self.committee_id
            and user.employee_id
            and user.employee_id.id in (
                (self.committee_id.convenor_id.id if self.committee_id.convenor_id else 0),
                (self.committee_id.co_convenor_id.id if self.committee_id.co_convenor_id else 0),
                (self.committee_id.member_secretary_id.id if self.committee_id.member_secretary_id else 0),
            )
        )
        if not (is_mgr or is_committee_lead):
            raise UserError(_("Only a Management Approver or the assigned Disposal Committee Convenor/Co-Convenor/Secretary can approve disposals."))

        current_emp = user.employee_id
        self.write({
            'state': 'approved',
            'approved_by_id': current_emp.id if current_emp else False,
        })

    def action_dispose(self):
        self.ensure_one()
        user = self.env.user
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or user.has_group('dsl_general_requisition.group_requisition_store_keeper')
            or user.has_group('dsl_general_requisition.group_requisition_manager')
        ):
            raise UserError(_("Only Store Keepers or Management Approvers can execute stock disposal."))

        if not self.line_ids:
            raise UserError(_("No products specified for disposal."))

        scrap_location = self.env['stock.location'].sudo().search([('scrap_location', '=', True)], limit=1)
        if not scrap_location:
            scrap_location = self.env.ref('stock.stock_location_scrapped', raise_if_not_found=False)

        company = self.env.company
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        source_location = warehouse.lot_stock_id if warehouse else False
        if not source_location:
            source_location = self.env['stock.location'].sudo().search([
                ('usage', '=', 'internal'),
                ('company_id', 'in', [company.id, False]),
            ], limit=1)

        for line in self.line_ids:
            if line.quantity <= 0:
                continue
            vals = {
                'product_id': line.product_id.id,
                'scrap_qty': line.quantity,
                'product_uom_id': line.uom_id.id,
                'location_id': source_location.id if source_location else False,
                'scrap_location_id': scrap_location.id if scrap_location else False,
                'origin': f"{self.name} - {self.subject}",
                'company_id': company.id,
            }
            try:
                scrap = self.env['stock.scrap'].sudo().create(vals)
                scrap.action_validate()
            except Exception:
                if source_location and scrap_location:
                    move = self.env['stock.move'].sudo().create({
                        'name': f"{self.name} - {line.product_id.name}",
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.quantity,
                        'product_uom': line.uom_id.id,
                        'location_id': source_location.id,
                        'location_dest_id': scrap_location.id,
                        'origin': self.name,
                        'company_id': company.id,
                    })
                    move._action_confirm()
                    move._action_assign()
                    move.move_line_ids.write({'quantity': line.quantity})
                    move._action_done()

        self.write({'state': 'disposed'})
        self.message_post(body=_("Disposal executed. Stock reduced and moved to scrap."))

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_draft(self):
        self.write({'state': 'draft'})


class DisposalApprovalLine(models.Model):
    _name = "disposal.approval.line"
    _description = "Disposal Approval Line"

    disposal_id = fields.Many2one('disposal.approval', string="Disposal Reference", required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string="Product", required=True)
    description = fields.Char(string="Condition / Remarks")
    quantity = fields.Float(string="Quantity", default=1.0, required=True)
    uom_id = fields.Many2one('uom.uom', string="Unit of Measure", required=True)
    unit_cost = fields.Float(string="Unit Cost", compute="_compute_product_info", store=True, readonly=False)
    estimated_value = fields.Float(string="Estimated / Realized Value (BDT)", default=0.0)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.uom_id = self.product_id.uom_id.id
            self.unit_cost = self.product_id.standard_price

    @api.depends('product_id')
    def _compute_product_info(self):
        for line in self:
            if line.product_id:
                if not line.uom_id:
                    line.uom_id = line.product_id.uom_id.id
                if not line.unit_cost:
                    line.unit_cost = line.product_id.standard_price
