# -*- coding: utf-8 -*-
import logging
import re
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class GeneralRequisition(models.Model):
    _name = "dsl.general.requisition"
    _description = "Main Requisition"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "requisition_date desc, id desc"

    name = fields.Char(
        string='Requisition No.',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('New'),
        tracking=True,
    )

    employee_id = fields.Many2one(
        'hr.employee',
        string="Requested By",
        required=True,
        default=lambda self: self.env.user.employee_id.id,
        tracking=True,
    )

    hall_location_id = fields.Many2one(
        'stock.location',
        string="Hall / Unit",
        related='destination_location_id',
        store=True,
        readonly=False,
        help="Hall or Department Unit submitting the Main Requisition.",
    )

    concerned_department_id = fields.Many2one(
        'hr.department',
        string="Concerned Department",
        tracking=True,
        help="Technical or Concerned Department responsible for verification (e.g., IT, Maintenance, Electrical).",
    )
    requisition_team_id = fields.Many2one(
        'dsl.requisition.team',
        string="Requisition Team",
        tracking=True,
        help="Configurable Requisition Team (with team members) to whom this requisition will be forwarded after Departmental Approval.",
    )
    team_leader_id = fields.Many2one(
        'res.users',
        related='requisition_team_id.leader_id',
        string="Team Leader (Legacy)",
        readonly=True,
    )
    team_member_ids = fields.Many2many(
        'res.users',
        related='requisition_team_id.member_ids',
        string="Team Members",
        readonly=True,
    )
    is_team_member = fields.Boolean(
        compute='_compute_is_team_member',
        string="Is Team Member",
    )
    reason = fields.Char(
        string="Reason",
        tracking=True,
        help="Reason or purpose for this requisition provided by the requester.",
    )
    requisition_purpose = fields.Selection([
        ('hall_issue', 'Hall / Unit Issue'),
        ('store_stock', 'Central Store Stock (Purchase)'),
    ], string="Requisition Type", default='hall_issue', required=True, tracking=True,
       help="Select 'Hall / Unit Issue' when requesting items for a Hall/Department, or 'Central Store Stock (Purchase)' when buying from a Vendor to replenish Central Store (WH/Stock).")

    requisition_date = fields.Date(
        string="Requisition Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    issue_date = fields.Date(string="Last Issue Date", tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Submitted'),
        ('dept_approved', 'Dept. Approved'),
        ('verified', 'Verified'),
        ('inventory_checked', 'Inventory Checked'),
        ('ci_approved', 'CI Approved'),
        ('open_pending', 'Partially Issued'),
        ('po_processing', 'PO in Progress'),
        ('rfq_comparison', 'RFQ Comparison'),
        ('quotation_approved', 'Quotation Approved'),
        ('received', 'PO Received'),
        ('done', 'Closed'),
        ('rejected', 'Rejected'),
    ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)

    ci_approval_type = fields.Selection([
        ('store', 'Store Approval'),
        ('purchase', 'Purchase Approval'),
        ('both', 'Store & Purchase Approval'),
    ], string='CI Approval Type', readonly=True, copy=False, tracking=True)

    line_ids = fields.One2many(
        'dsl.general.requisition.line',
        'requisition_id',
        string='Requested Items',
    )

    destination_location_id = fields.Many2one(
        'stock.location',
        string="Hall / Destination Location",
        help="Hall stock location where products will be issued TO",
        tracking=True,
    )
    source_location_id = fields.Many2one(
        'stock.location',
        string="Central Store Location",
        help="Central store location where inventory is checked, received into, and issued FROM",
        tracking=True,
    )

    # ── O2M link to Hall Room Requisitions ─────────────────────────────
    core_requisition_ids = fields.One2many(
        'dsl.sl.core.requisition',
        'general_requisition_id',
        string='Hall Room Requisitions',
        readonly=True,
    )
    core_requisition_count = fields.Integer(
        compute='_compute_core_requisition_count',
        string='Room Requests',
    )

    # ── Link to Legacy Central Requisition (kept for DB compatibility) ─
    central_requisition_id = fields.Many2one(
        'dsl.central.requisition',
        string='Central Requisition (Legacy)',
        copy=False,
        readonly=True,
        index=True,
        ondelete='set null',
    )

    # ── O2M links to Store Requisition Forms (SRF) & Quotations/POs ────
    issue_ids = fields.One2many(
        'dsl.product.issue',
        'requisition_id',
        string='Store Requisition Forms (SRF)',
    )
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'general_requisition_id',
        string='Quotations & Purchase Orders',
    )

    # ── Approval, Verification & Inventory Check Audit Trail ───────────
    confirmed_by_id = fields.Many2one('res.users', string="Submitted By", copy=False, readonly=True, tracking=True)
    confirmed_date = fields.Date(string="Submitted Date", copy=False, readonly=True)

    dept_manager_id = fields.Many2one('res.users', string="Dept. Approved By", copy=False, readonly=True, tracking=True)
    dept_approval_date = fields.Date(string="Dept. Approval Date", copy=False, readonly=True)

    verified_by_id = fields.Many2one('res.users', string="Verified By", copy=False, readonly=True, tracking=True)
    verified_date = fields.Date(string="Verification Date", copy=False, readonly=True)
    verification_note = fields.Text(string="Verification Remarks")

    inventory_checked_by_id = fields.Many2one('res.users', string="Inventory Checked By", copy=False, readonly=True, tracking=True)
    inventory_checked_date = fields.Date(string="Inventory Check Date", copy=False, readonly=True)

    approved_by_id = fields.Many2one('res.users', string="CI Approved By", copy=False, readonly=True, tracking=True)
    approved_date = fields.Date(string="CI Approval Date", copy=False, readonly=True)

    closed_by_id = fields.Many2one('res.users', string="Closed By", copy=False, readonly=True)
    closed_date = fields.Date(string="Closed Date", copy=False, readonly=True)

    rejected_by_id = fields.Many2one('res.users', string="Rejected By", copy=False, readonly=True)
    rejected_date = fields.Date(string="Rejected Date", copy=False, readonly=True)
    rejection_reason = fields.Text(string="Rejection Reason", copy=False)

    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    notes = fields.Text(string="Notes / Remarks")

    # ── Smart Button Counts & Booleans ─────────────────────────────────
    picking_count = fields.Integer(compute='_compute_picking_count', string='Stock Pickings', default=0)
    has_pending_po_receipt = fields.Boolean(compute='_compute_picking_count', string='Has Pending PO Receipt', default=False)
    issue_count = fields.Integer(compute='_compute_issue_count', string='Store Req. Forms', default=0)
    purchase_order_count = fields.Integer(compute='_compute_purchase_counts', string='Purchase Orders', default=0)
    rfq_count = fields.Integer(compute='_compute_purchase_counts', string='Quotations', default=0)
    po_count = fields.Integer(compute='_compute_purchase_counts', string='Purchase Orders', default=0)

    has_pending_receipt = fields.Boolean(compute='_compute_has_pending_receipt', string='Has Pending User Receipt')
    is_requester = fields.Boolean(compute='_compute_is_requester', string='Is Requester')
    is_manager = fields.Boolean(compute='_compute_is_manager', string='Is Manager')

    # ── Inventory Check & Quantity Summary Fields ──────────────────────
    stock_check_status = fields.Selection([
        ('full', 'In Stock'),
        ('partial', 'Partial Stock'),
        ('none', 'Out of Stock'),
        ('fulfilled', 'Fulfilled'),
    ], compute='_compute_totals', string='Stock Availability')

    total_qty_required = fields.Float(compute='_compute_totals', string='Total Qty Required')
    total_qty_available = fields.Float(compute='_compute_totals', string='Total Available in Store')
    total_qty_received = fields.Float(compute='_compute_totals', string='Total Qty Received (PO)')
    total_qty_issued = fields.Float(compute='_compute_totals', string='Total Qty Issued to Hall')
    total_qty_pending = fields.Float(compute='_compute_totals', string='Total Pending Qty')
    total_qty_issuable_now = fields.Float(compute='_compute_totals', string='Qty Issuable Now')
    total_qty_shortage = fields.Float(compute='_compute_totals', string='Net Shortage Qty')

    def _compute_is_manager(self):
        is_mgr = self.env.user.has_group('dsl_general_requisition.group_requisition_manager') or self.env.is_admin()
        for req in self:
            req.is_manager = is_mgr

    def _compute_core_requisition_count(self):
        for req in self:
            req.core_requisition_count = len(req.core_requisition_ids)

    def _compute_purchase_counts(self):
        for req in self:
            pos = req.purchase_order_ids
            req.purchase_order_count = len(pos)
            req.rfq_count = len(pos)
            req.po_count = len(pos.filtered(lambda p: p.state in ('purchase', 'done') or p.requisition_po_stage in ('po_prepared', 'po_level_1', 'po_level_2', 'po_signed', 'po_emailed')))

    def _compute_stock_check_status(self):
        return self._compute_totals()

    def action_view_core_requisitions(self):
        self.ensure_one()
        action = self.env.ref('dsl_sl_core_requisition.action_dsl_sl_core_requisition').sudo().read()[0]
        action['domain'] = [('id', 'in', self.core_requisition_ids.ids)]
        return action

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = self.env.ref('purchase.purchase_rfq').sudo().read()[0]
        pos = self.purchase_order_ids
        action['domain'] = [('id', 'in', pos.ids)]
        action['context'] = {'default_general_requisition_id': self.id}
        if len(pos) == 1:
            action['views'] = [(self.env.ref('purchase.purchase_order_form').id, 'form')]
            action['res_id'] = pos.id
        return action

    @api.depends(
        'requisition_purpose',
        'line_ids.qty_required',
        'line_ids.qty_received',
        'line_ids.qty_issued',
        'line_ids.product_id',
        'source_location_id',
        'purchase_order_ids.order_line.qty_received',
    )
    def _compute_totals(self):
        for req in self:
            # Sync qty_received from any linked confirmed PO lines
            for line in req.line_ids:
                po_lines = req.purchase_order_ids.filtered(lambda p: p.state in ('purchase', 'done')).mapped('order_line').filtered(
                    lambda pl: pl.general_requisition_line_id.id == line.id or pl.product_id.id == line.product_id.id
                )
                if po_lines:
                    po_recv = sum(po_lines.mapped('qty_received'))
                    if po_recv > line.qty_received:
                        line.sudo().qty_received = po_recv

            req.line_ids._compute_qty_available()

            req.total_qty_required = sum(req.line_ids.mapped('qty_required'))
            req.total_qty_available = sum(req.line_ids.mapped('qty_available'))
            req.total_qty_received = sum(req.line_ids.mapped('qty_received'))
            req.total_qty_issued = sum(req.line_ids.mapped('qty_issued'))
            req.total_qty_pending = sum(req.line_ids.mapped('qty_pending'))
            req.total_qty_issuable_now = sum(req.line_ids.mapped('qty_issuable_now'))
            req.total_qty_shortage = sum(req.line_ids.mapped('qty_shortage'))

            if not req.line_ids or req.total_qty_pending <= 0:
                req.stock_check_status = 'fulfilled'
            elif req.requisition_purpose == 'store_stock':
                req.stock_check_status = 'none'
            elif all(l.qty_available >= l.qty_pending for l in req.line_ids if l.qty_pending > 0):
                req.stock_check_status = 'full'
            elif any(l.qty_available > 0 for l in req.line_ids if l.qty_pending > 0):
                req.stock_check_status = 'partial'
            else:
                req.stock_check_status = 'none'

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # 1. Source location from settings or fallback to main WH/Stock
        if 'source_location_id' in fields_list and not res.get('source_location_id'):
            param = self.env['ir.config_parameter'].sudo().get_param(
                'dsl_general_requisition.requisition_source_location_id'
            )
            if param:
                res['source_location_id'] = int(param)
            else:
                wh = self.env['stock.warehouse'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
                if wh and wh.lot_stock_id:
                    res['source_location_id'] = wh.lot_stock_id.id

        # 2. Default requisition_purpose to 'store_stock' if user is Concerned Dept. Verifier (and not Hall Officer)
        is_verifier = self.env.user.has_group('dsl_general_requisition.group_requisition_verifier')
        is_hall_user = self.env.user.has_group('dsl_general_requisition.group_requisition_user')
        if 'requisition_purpose' in fields_list and not res.get('requisition_purpose'):
            if is_verifier and not is_hall_user:
                res['requisition_purpose'] = 'store_stock'

        # 3. Destination location from employee location_id (or source_location_id for store_stock)
        if res.get('requisition_purpose') == 'store_stock' and res.get('source_location_id'):
            res['destination_location_id'] = res['source_location_id']
        else:
            emp_id = res.get('employee_id') or self.env.user.employee_id.id
            if emp_id and 'destination_location_id' in fields_list and not res.get('destination_location_id'):
                emp = self.env['hr.employee'].browse(emp_id)
                if emp.location_id:
                    res['destination_location_id'] = emp.location_id.id
        return res

    @api.onchange('requisition_purpose', 'source_location_id')
    def _onchange_requisition_purpose(self):
        if self.requisition_purpose == 'store_stock' and self.source_location_id:
            self.destination_location_id = self.source_location_id
        elif self.requisition_purpose == 'hall_issue' and self.employee_id and self.employee_id.location_id:
            self.destination_location_id = self.employee_id.location_id.id

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.requisition_purpose != 'store_stock' and self.employee_id and self.employee_id.location_id:
            self.destination_location_id = self.employee_id.location_id.id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.general.requisition') or _('New')

            # Set source_location_id from settings or fallback to company warehouse stock location
            if not vals.get('source_location_id'):
                param = self.env['ir.config_parameter'].sudo().get_param(
                    'dsl_general_requisition.requisition_source_location_id'
                )
                if param:
                    vals['source_location_id'] = int(param)
                else:
                    wh = self.env['stock.warehouse'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
                    if wh and wh.lot_stock_id:
                        vals['source_location_id'] = wh.lot_stock_id.id

            # Set destination_location_id from employee profile (or source_location_id for store_stock)
            if vals.get('requisition_purpose') == 'store_stock' and vals.get('source_location_id'):
                vals['destination_location_id'] = vals['source_location_id']
            elif not vals.get('destination_location_id'):
                emp_id = vals.get('employee_id') or self.env.user.employee_id.id
                if emp_id:
                    emp = self.env['hr.employee'].browse(emp_id)
                    if emp.location_id:
                        vals['destination_location_id'] = emp.location_id.id
                    elif vals.get('source_location_id'):
                        vals['destination_location_id'] = vals['source_location_id']

        return super().create(vals_list)

    def write(self, vals):
        if 'central_requisition_id' in vals and vals['central_requisition_id']:
            for rec in self:
                if rec.central_requisition_id and rec.central_requisition_id.id != vals['central_requisition_id']:
                    raise UserError(
                        _("Main Requisition '%s' is already added to Central Requisition '%s'.")
                        % (rec.name, rec.central_requisition_id.name)
                    )
        return super().write(vals)

    def unlink(self):
        for req in self:
            if req.state not in ('draft', 'rejected'):
                raise UserError(_("You can only delete requisitions in Draft or Rejected state."))
            if req.core_requisition_ids:
                req.core_requisition_ids.sudo().write({'general_requisition_id': False})
        return super().unlink()

    def action_generate_from_core(self):
        """Combine all dsl.sl.core.requisition records in 'in_progress' state
        that are not already added to another general requisition into line_ids.
        """
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_("You can only generate lines when the requisition is in Draft state."))

        in_progress_core_reqs = self.env['dsl.sl.core.requisition'].sudo().search([
            ('state', '=', 'in_progress'),
            ('general_requisition_id', 'in', [False, self.id]),
        ])
        if not in_progress_core_reqs:
            raise UserError(
                _("No available Hall Room Requisitions found in 'In Progress' state. "
                  "You can also add product lines directly in the Items table below.")
            )

        product_map = {}
        for core_req in in_progress_core_reqs:
            for line in core_req.requisition_line_ids:
                if not line.product_id:
                    continue
                pid = line.product_id.id
                qty = line.quantity or 1.0
                if pid not in product_map:
                    product_map[pid] = {
                        'product_id': pid,
                        'description': line.product_id.name or '',
                        'qty_required': qty,
                        'uom_id': line.product_id.uom_id.id if line.product_id.uom_id else False,
                    }
                else:
                    product_map[pid]['qty_required'] += qty

        new_lines = [(0, 0, line_val) for line_val in product_map.values()]

        to_remove = self.core_requisition_ids - in_progress_core_reqs
        if to_remove:
            to_remove.sudo().write({'general_requisition_id': False})

        in_progress_core_reqs.sudo().write({'general_requisition_id': self.id})

        self.with_context(bypass_line_create_check=True).write({
            'line_ids': [(5, 0, 0)] + new_lines,
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Generation Complete'),
                'message': _('Combined %d product(s) from %d in-progress Hall Requisition(s).') % (
                    len(product_map), len(in_progress_core_reqs)
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                },
            }
        }

    def _compute_picking_count(self):
        for req in self:
            srf_names = req.issue_ids.mapped('name')
            po_names = req.purchase_order_ids.mapped('name')
            origins = [req.name] + [n for n in (srf_names + po_names) if n]
            pickings = self.env['stock.picking'].sudo().search([
                '|',
                ('origin', 'ilike', req.name),
                ('origin', 'in', origins),
            ])
            req.picking_count = len(pickings)
            incoming_open = pickings.filtered(
                lambda p: p.picking_type_code == 'incoming' and p.state not in ('done', 'cancel')
            )
            req.has_pending_po_receipt = bool(incoming_open)

    def action_receive_po_products(self):
        """Step 9 of Flowchart: Open pending incoming PO receipt(s) so Store Keeper can Receive & Verify Items."""
        self.ensure_one()
        po_names = self.purchase_order_ids.mapped('name')
        origins = [self.name] + [n for n in po_names if n]
        incoming_pickings = self.env['stock.picking'].sudo().search([
            ('picking_type_code', '=', 'incoming'),
            ('state', 'not in', ('done', 'cancel')),
            '|',
            ('origin', 'ilike', self.name),
            ('origin', 'in', origins),
        ])
        if not incoming_pickings:
            incoming_pickings = self.purchase_order_ids.mapped('picking_ids').filtered(
                lambda p: p.picking_type_code == 'incoming' and p.state not in ('done', 'cancel')
            )
        if not incoming_pickings:
            raise UserError(_("No pending incoming Purchase Order receipts found to receive."))
        action = self.env.ref('stock.action_picking_tree_all').sudo().read()[0]
        if len(incoming_pickings) > 1:
            action['domain'] = [('id', 'in', incoming_pickings.ids)]
        else:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            action['views'] = form_view
            action['res_id'] = incoming_pickings.id
        return action

    def action_view_pickings(self):
        self.ensure_one()
        srf_names = self.issue_ids.mapped('name')
        po_names = self.purchase_order_ids.mapped('name')
        origins = [self.name] + [n for n in (srf_names + po_names) if n]
        pickings = self.env['stock.picking'].sudo().search([
            '|',
            ('origin', 'ilike', self.name),
            ('origin', 'in', origins),
        ])
        action = self.env.ref('stock.action_picking_tree_all').sudo().read()[0]
        if len(pickings) > 1:
            action['domain'] = [('id', 'in', pickings.ids)]
        elif pickings:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = pickings.id
        return action

    def _compute_issue_count(self):
        for req in self:
            req.issue_count = len(req.issue_ids)

    def action_view_issues(self):
        self.ensure_one()
        issues = self.issue_ids
        action = self.env.ref('dsl_general_requisition.action_dsl_product_issue').sudo().read()[0]
        action['context'] = {
            'default_requisition_id': self.id,
            'default_employee_id': self.employee_id.id,
            'default_location_id': self.destination_location_id.id if self.destination_location_id else False,
        }
        if len(issues) > 1:
            action['domain'] = [('requisition_id', '=', self.id)]
        elif issues:
            form_view = [(self.env.ref('dsl_general_requisition.view_dsl_product_issue_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = issues.id
        else:
            action['views'] = [(self.env.ref('dsl_general_requisition.view_dsl_product_issue_form').id, 'form')]
        return action

    def _compute_has_pending_receipt(self):
        for req in self:
            issues = self.env['dsl.product.issue'].search([
                ('requisition_id', '=', req.id),
                ('state', '=', 'issued')
            ])
            req.has_pending_receipt = bool(issues)

    def _compute_is_requester(self):
        for req in self:
            req.is_requester = (req.employee_id.user_id.id == self.env.uid) or self.env.is_admin()

    @api.depends('requisition_team_id', 'requisition_team_id.member_ids')
    def _compute_is_team_member(self):
        uid = self.env.uid
        is_mgr = (
            self.env.is_superuser()
            or self.env.is_admin()
            or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
        )
        for req in self:
            if is_mgr:
                req.is_team_member = True
            elif req.requisition_team_id:
                req.is_team_member = bool(uid in req.requisition_team_id.member_ids.ids)
            else:
                req.is_team_member = self.env.user.has_group('dsl_general_requisition.group_requisition_verifier')

    def action_confirm_receipt(self):
        self.ensure_one()
        issues = self.env['dsl.product.issue'].search([
            ('requisition_id', '=', self.id),
            ('state', '=', 'issued')
        ])
        if not issues:
            raise UserError(_("No pending issued items found to acknowledge."))
        for issue in issues:
            issue.action_receive_by_user()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Receipt Confirmed'),
                'message': _('You have successfully confirmed receipt of the issued items.'),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'soft_reload',
                },
            }
        }

    # =========================================================================
    # STEPS 1 TO 5: SUBMISSION, DEPT APPROVAL, VERIFICATION, CHECK INVENTORY & CI APPROVAL
    # =========================================================================

    def action_confirm(self):
        """Submit Main Requisition and auto-generate Requisition No.
        If submitted as a Central Store Stock requisition (or by a Concerned Dept. Verifier),
        it transitions directly to 'verified'.
        """
        is_verifier = self.env.user.has_group('dsl_general_requisition.group_requisition_verifier')
        for req in self:
            if not req.line_ids:
                raise UserError(_("You cannot submit a Main Requisition without any products."))
            direct_verify = (req.requisition_purpose == 'store_stock') or is_verifier
            today = fields.Date.context_today(self)
            vals = {
                'state': 'verified' if direct_verify else 'confirmed',
                'confirmed_by_id': self.env.user.id,
                'confirmed_date': today,
            }
            if direct_verify:
                vals['verified_by_id'] = self.env.user.id
                vals['verified_date'] = today
            if req.requisition_purpose == 'store_stock' and req.source_location_id and not req.destination_location_id:
                vals['destination_location_id'] = req.source_location_id.id
            if not req.name or req.name == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.general.requisition') or _('New')
            req.write(vals)
            if direct_verify:
                req.message_post(
                    body=Markup(_(
                        "Main Requisition <b>%s</b> submitted and directly <b>Verified</b> by <b>%s</b>."
                    )) % (req.name, self.env.user.name)
                )
            else:
                req.message_post(
                    body=Markup(_("Main Requisition <b>%s</b> submitted by <b>%s</b> for Departmental Approval."))
                    % (req.name, self.env.user.name)
                )

    def action_dept_approve(self):
        """Departmental Approval. If Requisition Team is selected, forwards the requisition to that team's members."""
        for req in self:
            req.write({
                'state': 'dept_approved',
                'dept_manager_id': self.env.user.id,
                'dept_approval_date': fields.Date.context_today(self),
            })
            if req.requisition_team_id:
                team = req.requisition_team_id
                members = team.member_ids
                member_names = ', '.join(members.mapped('name')) if members else _('No members assigned')
                partner_ids = members.mapped('partner_id').ids
                if partner_ids:
                    req.sudo().message_subscribe(partner_ids=partner_ids)
                req.message_post(
                    body=Markup(_(
                        "<b>Departmental Approval</b> completed by <b>%s</b>.<br/>"
                        "Forwarded to Requisition Team <b>%s</b> (Team Members: <b>%s</b>) for Verification."
                    )) % (self.env.user.name, team.name, member_names),
                    partner_ids=partner_ids,
                )
            else:
                req.message_post(
                    body=Markup(_("<b>Departmental Approval</b> completed by <b>%s</b>. Forwarded for Concerned Department Verification."))
                    % self.env.user.name
                )

    def action_verify(self):
        """Concerned Departmental / Requisition Team Verification."""
        for req in self:
            if req.requisition_team_id:
                team = req.requisition_team_id
                allowed_users = team.member_ids
                if not (
                    self.env.is_superuser()
                    or self.env.is_admin()
                    or self.env.user.has_group('dsl_general_requisition.group_requisition_manager')
                    or self.env.user in allowed_users
                ):
                    member_names = ', '.join(allowed_users.mapped('name')) or team.name
                    raise UserError(
                        _("Access Denied: This requisition is forwarded to Requisition Team '%s'. "
                          "Only team members (%s) or CI Management can verify it.")
                        % (team.name, member_names)
                    )
            req.write({
                'state': 'verified',
                'verified_by_id': self.env.user.id,
                'verified_date': fields.Date.context_today(self),
            })
            if req.requisition_team_id:
                team_info = f" ({req.requisition_team_id.name})"
            elif req.concerned_department_id:
                team_info = f" ({req.concerned_department_id.name})"
            else:
                team_info = ""
            req.message_post(
                body=Markup(_("<b>Verification</b>%s completed by <b>%s</b>. Forwarded to Central Store for Inventory Check."))
                % (team_info, self.env.user.name)
            )

    def action_check_inventory(self):
        """Check Central Store Inventory before CI Management Approval."""
        self.ensure_one()
        self._compute_totals()
        store_name = self.source_location_id.display_name or _('Central Store')

        if self.state == 'verified':
            self.write({
                'state': 'inventory_checked',
                'inventory_checked_by_id': self.env.user.id,
                'inventory_checked_date': fields.Date.context_today(self),
            })

        if self.requisition_purpose == 'store_stock':
            if self.total_qty_pending > 0:
                msg = _(
                    "Central Store Stock Requisition: %s unit(s) requested to purchase for %s (Current Store Stock: %s). Ready for CI Purchase Approval."
                ) % (self.total_qty_pending, store_name, self.total_qty_available)
                notif_type = 'info'
            else:
                msg = _("All requested items have already been received into %s.") % store_name
                notif_type = 'success'
        elif self.stock_check_status == 'full':
            msg = _(
                "All %s requested unit(s) are available in %s. Ready for CI Store Approval."
            ) % (self.total_qty_pending, store_name)
            notif_type = 'success'
        elif self.stock_check_status == 'partial':
            msg = _(
                "Partial stock available: %s unit(s) available in %s and %s unit(s) out of stock (requiring Purchase Order)."
            ) % (self.total_qty_issuable_now, store_name, self.total_qty_shortage)
            notif_type = 'warning'
        elif self.stock_check_status == 'none':
            msg = _(
                "No stock available in %s. %s unit(s) require Purchase Approval."
            ) % (store_name, self.total_qty_pending)
            notif_type = 'danger'
        else:
            msg = _("All requested items have already been issued to the Hall.")
            notif_type = 'info'

        self.message_post(
            body=Markup(_("<b>Inventory Check</b> completed by <b>%s</b>.<br/>%s"))
            % (self.env.user.name, msg)
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Inventory Check Completed'),
                'message': msg,
                'type': notif_type,
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'soft_reload',
                },
            }
        }

    def _do_ci_approval(self, approval_type):
        """Internal helper for CI Management Approval (Store / Purchase / Both)."""
        for req in self:
            req._compute_totals()
            effective_type = approval_type
            if req.ci_approval_type == 'store' and approval_type == 'purchase':
                effective_type = 'both'
            elif req.ci_approval_type == 'purchase' and approval_type == 'store':
                effective_type = 'both'

            next_state = 'open_pending' if (req.state in ('open_pending', 'done') and req.total_qty_issued > 0) else 'ci_approved'
            vals = {
                'state': next_state,
                'ci_approval_type': effective_type,
                'approved_by_id': self.env.user.id,
                'approved_date': fields.Date.context_today(self),
            }
            if not req.inventory_checked_by_id:
                vals['inventory_checked_by_id'] = self.env.user.id
                vals['inventory_checked_date'] = fields.Date.context_today(self)
            req.write(vals)

            type_labels = {
                'store': _('Store Approval'),
                'purchase': _('Purchase Approval'),
                'both': _('Store & Purchase Approval'),
            }
            req.message_post(
                body=Markup(_(
                    "<b>CI Management Approval</b> granted by <b>%s</b>.<br/>"
                    "<b>Approval Type:</b> %s"
                )) % (self.env.user.name, type_labels.get(effective_type, effective_type))
            )

    def action_reopen_pending(self):
        """Reopen a requisition that still has pending items so PO can be generated for remaining items."""
        for req in self:
            req._compute_totals()
            vals = {'state': 'open_pending'}
            if req.ci_approval_type == 'store':
                vals['ci_approval_type'] = 'both'
            req.write(vals)
            req.message_post(
                body=Markup(_(
                    "Main Requisition <b>%s</b> reopened for remaining <b>%s</b> pending unit(s)."
                )) % (req.name, req.total_qty_pending)
            )

    @api.model
    def _normalize_legacy_states(self):
        """Normalize any legacy/discarded state values in DB (e.g., 'forwarded', 'approved')
        to valid selection values so views and QWeb reports never raise KeyError.
        """
        try:
            self.env.cr.execute("""
                UPDATE dsl_general_requisition
                   SET state = CASE
                       WHEN state = 'forwarded' THEN 'confirmed'
                       WHEN state = 'approved' THEN 'ci_approved'
                       ELSE 'draft'
                   END
                 WHERE state NOT IN (
                     'draft', 'confirmed', 'dept_approved', 'verified',
                     'inventory_checked', 'ci_approved', 'open_pending',
                     'po_processing', 'rfq_comparison', 'quotation_approved',
                     'received', 'done', 'rejected'
                 )
            """)
        except Exception as e:
            _logger.warning("Could not normalize legacy states: %s", e)

    def init(self):
        super().init()
        self._normalize_legacy_states()

    @api.model
    def _fix_prematurely_closed_partial_requisitions(self):
        """Auto-reopen any partial-stock requisition that was closed while Pending Qty > 0,
        and clean up any escaped HTML tags or flowchart step numbers in existing chatter messages.
        """
        try:
            self._normalize_legacy_states()
            closed_reqs = self.sudo().search([('state', '=', 'done')])
            for req in closed_reqs:
                req._compute_totals()
                if req.total_qty_pending > 0 and req.total_qty_issued > 0 and not req.purchase_order_ids:
                    req.sudo().write({
                        'state': 'open_pending',
                        'ci_approval_type': 'both' if req.ci_approval_type == 'store' else (req.ci_approval_type or 'both'),
                    })

            # Clean up existing mail.message records with escaped <b> / <br/> or 'Step X:' prefixes
            messages = self.env['mail.message'].sudo().search([
                ('model', 'in', ('dsl.general.requisition', 'purchase.order', 'dsl.product.issue')),
                '|', '|',
                ('body', 'ilike', '&lt;b&gt;'),
                ('body', 'ilike', '&lt;br'),
                ('body', 'ilike', 'Step '),
            ])
            for msg in messages:
                body = str(msg.body or '')
                cleaned = (
                    body.replace('&lt;b&gt;', '<b>')
                    .replace('&lt;/b&gt;', '</b>')
                    .replace('&lt;br/&gt;', '<br/>')
                    .replace('&lt;br&gt;', '<br/>')
                )
                cleaned = re.sub(r'<b>Step\s+\d+\s*:\s*</b>\s*', '', cleaned)
                cleaned = re.sub(r'<b>Step\s+\d+\s*:\s*', '<b>', cleaned)
                cleaned = re.sub(r'\s*\(Step\s+\d+\)', '', cleaned)
                cleaned = cleaned.replace('Items in Stock? YES (All / Available). ', '')
                cleaned = cleaned.replace('Items in Stock? PARTIAL. ', '')
                cleaned = cleaned.replace('Items in Stock? NO (Not in Stock). ', '')
                cleaned = cleaned.replace(' (after all items were received &amp; issued)', '')
                cleaned = cleaned.replace(' (after all items were received & issued)', '')
                cleaned = cleaned.replace(' (as per stock)', '')
                if cleaned != body:
                    msg.sudo().write({'body': Markup(cleaned)})

            # Clean up existing mail.tracking.value records that had numbered stage labels
            label_map = {
                '1. Submitted': 'Submitted',
                '2. Dept Approved': 'Dept. Approved',
                '3. Verified': 'Verified',
                '4. Inventory Checked': 'Inventory Checked',
                '5. CI Approved': 'CI Approved',
                'Open for Pending Items': 'Partially Issued',
                '7-8. PO Processing': 'PO in Progress',
                '9. PO Stock Received': 'PO Received',
                'Yes (All / Available in Stock)': 'In Stock',
                'Partial (Available + Pending for PO)': 'Partial Stock',
                'No (Not in Stock — Purchase Required)': 'Out of Stock',
                'All Items Issued to Hall': 'Fulfilled',
            }
            if 'mail.tracking.value' in self.env:
                trackings = self.env['mail.tracking.value'].sudo().search([
                    '|',
                    ('old_value_char', 'in', list(label_map.keys())),
                    ('new_value_char', 'in', list(label_map.keys())),
                ])
                for tr in trackings:
                    vals = {}
                    if tr.old_value_char in label_map:
                        vals['old_value_char'] = label_map[tr.old_value_char]
                    if tr.new_value_char in label_map:
                        vals['new_value_char'] = label_map[tr.new_value_char]
                    if vals:
                        tr.sudo().write(vals)
        except Exception as e:
            _logger.warning("Skipping post-upgrade requisition data cleanup: %s", e)

    def action_ci_store_approve(self):
        """Step 5 & 6 (Left Track): CI Management Store Approval (for available items)."""
        return self._do_ci_approval('store')

    def action_ci_purchase_approve(self):
        """Step 5 & 6 (Right Track): CI Management Purchase Approval (for pending items)."""
        return self._do_ci_approval('purchase')

    def action_ci_both_approve(self):
        """Step 5 & 6 (Both Tracks): CI Management Store Approval (available) + Purchase Approval (pending)."""
        return self._do_ci_approval('both')

    def action_ci_approve(self):
        """Step 5 of Flowchart: CI Management Approval (auto-selects Store / Purchase / Both based on stock)."""
        for req in self:
            req._compute_totals()
            if req.stock_check_status in ('full', 'fulfilled'):
                req._do_ci_approval('store')
            elif req.stock_check_status == 'partial':
                req._do_ci_approval('both')
            else:
                req._do_ci_approval('purchase')

    def action_approve(self):
        """Backward-compatible alias for CI Management Approval."""
        return self.action_ci_approve()

    # =========================================================================
    # STEP 7 (LEFT) & STEP 9 (RIGHT): PREPARE STORE REQUISITION FORM (SRF) & ISSUE STOCK
    # =========================================================================

    def action_prepare_srf(self):
        """Step 7 (Left Track) & Step 9 (Right Track):
        Prepare Store Requisition Form (dsl.product.issue), Issue Stock & Update Inventory.
        """
        self.ensure_one()
        if not self.source_location_id or not self.destination_location_id:
            raise UserError(_("Central Store (Source) and Hall (Destination) locations must be configured before preparing a Store Requisition Form."))

        self._compute_totals()
        issuable_lines = []
        for line in self.line_ids:
            qty_to_issue = min(line.qty_pending, line.qty_available)
            if qty_to_issue > 0:
                issuable_lines.append((0, 0, {
                    'requisition_line_id': line.id,
                    'product_id': line.product_id.id,
                    'qty_requested': line.qty_required,
                    'qty_previously_issued': line.qty_issued,
                    'qty_issue': qty_to_issue,
                    'uom_id': line.uom_id.id,
                }))

        if not issuable_lines:
            raise UserError(
                _("No available stock in Central Store (%s) for the pending items. "
                  "Please generate a Purchase Order and receive the items into Central Store first.")
                % self.source_location_id.display_name
            )

        srf_type = 'remaining_po' if self.state == 'received' or self.purchase_order_ids else 'initial_stock'
        srf_vals = {
            'requisition_id': self.id,
            'employee_id': self.employee_id.id,
            'location_id': self.destination_location_id.id,
            'srf_type': srf_type,
            'line_ids': issuable_lines,
        }
        if self.requisition_team_id:
            srf_vals['requisition_team_id'] = self.requisition_team_id.id
        srf = self.env['dsl.product.issue'].create(srf_vals)

        return {
            'name': _('Store Requisition Form (SRF)'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.product.issue',
            'view_mode': 'form',
            'res_id': srf.id,
            'target': 'current',
        }

    def action_allocate(self):
        """Alias for Prepare Store Requisition Form / Issue Stock."""
        return self.action_prepare_srf()

    # =========================================================================
    # STEP 7 (RIGHT TRACK): GENERATE PO NUMBER, PREPARE PO & OBTAIN REQUIRED PO APPROVALS
    # =========================================================================

    def action_prepare_po_wizard(self):
        """Open wizard to create Purchase Order for pending items."""
        self.ensure_one()
        if self.state not in ('ci_approved', 'open_pending', 'po_processing', 'rfq_comparison', 'quotation_approved', 'done'):
            raise UserError(_("Purchase Orders can only be prepared after CI Management Approval."))

        self._compute_totals()
        if self.state == 'done' and self.total_qty_pending > 0:
            self.sudo().write({'state': 'open_pending'})
        if self.ci_approval_type == 'store' and self.total_qty_pending > 0:
            self.sudo().write({'ci_approval_type': 'both'})

        wizard_lines = []
        for line in self.line_ids:
            if line.qty_pending <= 0:
                continue
            if self.state == 'ci_approved' and line.qty_available > 0:
                qty_to_buy = line.qty_shortage
            else:
                qty_to_buy = line.qty_pending

            if qty_to_buy > 0:
                wizard_lines.append((0, 0, {
                    'general_line_id': line.id,
                    'product_id': line.product_id.id,
                    'quantity': qty_to_buy,
                    'uom_id': line.uom_id.id,
                    'price_unit': line.product_id.standard_price,
                }))

        if not wizard_lines:
            raise UserError(
                _("All requested items are currently available in Central Store! "
                  "Please create a Store Requisition Form (SRF) to issue stock instead of purchasing.")
            )

        default_partner = False
        for line in self.line_ids:
            seller = line.product_id.seller_ids[:1]
            if seller and seller.partner_id:
                default_partner = seller.partner_id.id
                break

        wizard_vals = {
            'general_requisition_id': self.id,
            'line_ids': wizard_lines,
        }
        if default_partner:
            wizard_vals['partner_id'] = default_partner
            wizard_vals['partner_ids'] = [(6, 0, [default_partner])]

        wizard = self.env['dsl.central.requisition.po.wizard'].create(wizard_vals)

        return {
            'name': _('Create Purchase Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.central.requisition.po.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_collect_quotations(self):
        """Backward-compatible alias for creating Purchase Order."""
        return self.action_prepare_po_wizard()

    def action_receive(self):
        """Open the Receive Wizard to manually receive products into Central Store if needed."""
        self.ensure_one()
        if not self.source_location_id:
            raise UserError(_("Please set the Central Store Location before receiving products."))
        return {
            'name': _('Receive into Central Store'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.general.requisition.receive.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_requisition_id': self.id,
            }
        }

    # =========================================================================
    # CLOSE MAIN REQUISITION
    # =========================================================================

    def action_done(self):
        """Close Main Requisition and mark linked Hall Room Requisitions as completed."""
        for req in self:
            req._compute_totals()
            req.write({
                'state': 'done',
                'closed_by_id': self.env.user.id,
                'closed_date': fields.Date.context_today(self),
            })

            if req.core_requisition_ids:
                req.core_requisition_ids.sudo().write({
                    'state': 'completed',
                    'response_user_id': self.env.user.id,
                    'response_date': fields.Date.today(),
                })

            req.message_post(
                body=Markup(_("Main Requisition <b>%s</b> has been officially <b>Closed</b>.")) % req.name
            )

    def action_reject(self):
        for req in self:
            req.write({
                'state': 'rejected',
                'rejected_by_id': self.env.user.id,
                'rejected_date': fields.Date.context_today(self),
            })

    def action_reset_draft(self):
        for req in self:
            req.write({'state': 'draft'})

    def _get_application_form_subject(self):
        """Return smart auto-formatted subject for the Official Requisition Application Form:
        - 1 item: '<Product 1>'
        - 2 items: '<Product 1> & <Product 2>'
        - >2 items: '<Product 1>, <Product 2> & other required items for <Location>'
        """
        self.ensure_one()
        product_names = []
        for line in self.line_ids:
            pname = line.product_id.name if line.product_id else (line.description or '')
            if pname and pname not in product_names:
                product_names.append(pname)

        if self.requisition_purpose == 'store_stock':
            loc_name = self.source_location_id.name or _('Central Store')
        else:
            loc_name = (
                self.destination_location_id.name
                or (self.employee_id.department_id.name if self.employee_id and self.employee_id.department_id else '')
            )

        if len(product_names) == 1:
            return f"{product_names[0]} for {loc_name}" if loc_name else product_names[0]
        elif len(product_names) == 2:
            joined = f"{product_names[0]} & {product_names[1]}"
            return f"{joined} for {loc_name}" if loc_name else joined
        elif len(product_names) > 2:
            if loc_name:
                return f"{product_names[0]}, {product_names[1]} & other required items for {loc_name}"
            return f"{product_names[0]}, {product_names[1]} & other required items"
        else:
            if self.reason:
                return self.reason
            return f"required items for {loc_name}" if loc_name else _("required items")

    def _get_application_form_department(self):
        """Return formatted Department / Campus / Building / Floor string for the Official Application Form."""
        self.ensure_one()
        dept_name = self.employee_id.department_id.name if (self.employee_id and self.employee_id.department_id) else ''
        if self.requisition_purpose == 'store_stock':
            store_loc = self.source_location_id.display_name or _('Central Store (WH/Stock)')
            return f"{dept_name} — {store_loc}" if dept_name else store_loc

        dest_loc = self.destination_location_id.display_name or ''
        if self.core_requisition_ids:
            buildings = []
            for creq in self.core_requisition_ids:
                bname = creq.sl_id.name if getattr(creq, 'sl_id', False) else ''
                rname = creq.room_id.name if getattr(creq, 'room_id', False) else ''
                label = f"{bname} ({rname})" if (bname and rname) else (bname or rname)
                if label and label not in buildings:
                    buildings.append(label)
            if buildings:
                building_str = ", ".join(buildings[:3])
                return f"{dest_loc} — {building_str}" if dest_loc else building_str

        if dest_loc and dept_name and dept_name.lower() not in dest_loc.lower():
            return f"{dest_loc} ({dept_name})"
        return dest_loc or dept_name or '-'

    def action_print_report(self):
        self.ensure_one()
        self.sudo()._normalize_legacy_states()
        return self.env.ref('dsl_general_requisition.action_report_requisition').report_action(self)

    def action_print_requisition_form(self):
        self.ensure_one()
        self.sudo()._normalize_legacy_states()
        return self.env.ref('dsl_general_requisition.action_report_requisition_form').report_action(self)

    def action_print_purchase_report(self):
        self.ensure_one()
        if not self.purchase_order_ids:
            raise UserError(_("No Purchase Orders are linked to this Main Requisition yet."))
        return self.env.ref(
            'dsl_general_requisition.action_report_requisition_purchase_order'
        ).report_action(self.purchase_order_ids)



class GeneralRequisitionLine(models.Model):
    _name = "dsl.general.requisition.line"
    _description = "Main Requisition Line"

    requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string='Requisition Reference',
        required=True,
        ondelete='cascade',
        index=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        domain=[('type', '=', 'consu')],
    )
    description = fields.Text(string='Description', required=True)
    qty_required = fields.Float(string='Qty Required', default=1.0, required=True)
    uom_id = fields.Many2one('uom.uom', string='Unit of Measure', required=True)

    qty_available = fields.Float(
        string='Available in Store',
        compute='_compute_qty_available',
        help="Current on-hand stock in the Central Store location",
    )
    qty_received = fields.Float(
        string='Qty Received (PO)',
        default=0.0,
        copy=False,
        help="Units received into Central Store from Purchase Orders / Store",
    )
    qty_issued = fields.Float(
        string='Qty Issued to Hall',
        default=0.0,
        copy=False,
        help="Units issued to the Hall via Store Requisition Forms (SRF)",
    )
    qty_pending = fields.Float(
        string='Pending Qty',
        compute='_compute_qty_available',
        help="Remaining units still needed by the Hall (Qty Required - Qty Issued)",
    )
    qty_issuable_now = fields.Float(
        string='Issuable Now',
        compute='_compute_qty_available',
        help="Units that can be immediately issued from Central Store stock",
    )
    qty_shortage = fields.Float(
        string='Shortage (To Buy)',
        compute='_compute_qty_available',
        help="Units missing from Central Store that require Quotation & Purchase Order",
    )
    stock_status = fields.Selection([
        ('fulfilled', 'Fulfilled'),
        ('available', 'In Stock'),
        ('partial', 'Partial Stock'),
        ('unavailable', 'Out of Stock'),
    ], string='Stock Status', compute='_compute_qty_available')

    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Winning PO / RFQ',
        readonly=True,
        copy=False,
    )
    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string='PO Line',
        readonly=True,
        copy=False,
    )

    @api.constrains('qty_issued', 'qty_required')
    def _check_qty_issued(self):
        for line in self:
            if line.qty_issued > line.qty_required:
                raise UserError(
                    _("Qty Issued (%s) cannot be greater than Qty Required (%s) for product '%s'.")
                    % (line.qty_issued, line.qty_required, line.product_id.name)
                )

    @api.onchange('qty_issued')
    def _onchange_qty_issued(self):
        if self.qty_issued > self.qty_required:
            self.qty_issued = self.qty_required
            return {
                'warning': {
                    'title': _('Quantity Exceeded'),
                    'message': _('Qty Issued cannot be greater than Qty Required (%s).') % self.qty_required,
                }
            }

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.description = self.product_id.name
            self.uom_id = self.product_id.uom_id.id

    @api.depends('product_id', 'qty_required', 'qty_issued', 'qty_received', 'requisition_id.source_location_id', 'requisition_id.requisition_purpose')
    def _compute_qty_available(self):
        for line in self:
            is_store_stock = line.requisition_id.requisition_purpose == 'store_stock'
            if is_store_stock:
                pending = max(0.0, (line.qty_required or 0.0) - (line.qty_received or 0.0))
            else:
                pending = max(0.0, (line.qty_required or 0.0) - (line.qty_issued or 0.0))
            line.qty_pending = pending

            if line.product_id:
                line.product_id.invalidate_recordset(['qty_available', 'free_qty'])
                src_loc = line.requisition_id.source_location_id
                if src_loc:
                    avail = line.product_id.sudo().with_context(location=src_loc.id).qty_available
                else:
                    avail = line.product_id.sudo().qty_available
                # If non-storable consumable was received via PO, ensure received qty is issuable
                if avail <= 0 and line.qty_received > 0 and not getattr(line.product_id, 'is_storable', True):
                    avail = min(pending, line.qty_received)
                line.qty_available = max(0.0, avail)
            else:
                line.qty_available = 0.0

            if is_store_stock:
                line.qty_issuable_now = 0.0
                line.qty_shortage = pending
                line.stock_status = 'fulfilled' if pending <= 0 else 'unavailable'
            else:
                line.qty_issuable_now = min(pending, line.qty_available)
                line.qty_shortage = max(0.0, pending - line.qty_available)

                if pending <= 0:
                    line.stock_status = 'fulfilled'
                elif line.qty_available >= pending:
                    line.stock_status = 'available'
                elif line.qty_available > 0:
                    line.stock_status = 'partial'
                else:
                    line.stock_status = 'unavailable'
