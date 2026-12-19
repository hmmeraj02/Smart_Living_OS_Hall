# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

ACTIVE_REQ_STATES = [
    'confirmed', 'dept_approved', 'verified', 'inventory_checked',
    'ci_approved', 'open_pending', 'po_processing', 'rfq_comparison',
    'quotation_approved', 'received',
]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # -------------------------------------------------------------
    # 1. Header KPIs & Kanban (Pages 3 & 4)
    # -------------------------------------------------------------
    total_amount_bdt = fields.Float(
        string="Total Amount (BDT)",
        compute="_compute_inventory_valuation_bdt",
        store=False,
    )
    stock_out_qty = fields.Float(
        string="Stock Out",
        compute="_compute_stock_out_qty",
        store=False,
        help="Total quantity issued / delivered through Store Requisition Forms (SRF) and transfers",
    )
    details_info = fields.Text(string="Details Information of Products")
    product_attachment_file = fields.Binary(string="Attachment", attachment=True)
    product_attachment_filename = fields.Char(string="Attachment Filename")

    @api.depends('qty_available', 'standard_price')
    def _compute_inventory_valuation_bdt(self):
        for tmpl in self:
            tmpl.total_amount_bdt = max(0.0, tmpl.qty_available * tmpl.standard_price)

    def _compute_stock_out_qty(self):
        IssueLine = self.env['dsl.product.issue.line']
        for tmpl in self:
            if not tmpl.id:
                tmpl.stock_out_qty = 0.0
                continue
            lines = IssueLine.search([
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('issue_id.state', 'in', ['issued', 'received']),
            ])
            tmpl.stock_out_qty = sum(lines.mapped('qty_issue'))

    # -------------------------------------------------------------
    # 2. Purchase History Tab (Page 5)
    # -------------------------------------------------------------
    purchase_line_ids = fields.One2many(
        'purchase.order.line',
        'product_tmpl_id',
        string="Purchase History",
        domain=[('state', 'in', ['purchase', 'done'])],
    )
    total_purchase_quantity = fields.Float(
        string="Total Quantity",
        compute="_compute_purchase_totals",
        store=False,
    )
    total_purchase_amount = fields.Float(
        string="Total Amount",
        compute="_compute_purchase_totals",
        store=False,
    )
    total_purchase_qty = fields.Float(
        string="Total Quantity of Purchase",
        compute="_compute_purchase_totals",
        store=False,
    )

    @api.depends('purchase_line_ids.product_qty', 'purchase_line_ids.price_total', 'purchase_line_ids.state')
    def _compute_purchase_totals(self):
        for tmpl in self:
            valid_lines = tmpl.purchase_line_ids.filtered(lambda l: l.state in ('purchase', 'done'))
            qty = sum(valid_lines.mapped('product_qty'))
            amt = sum(valid_lines.mapped('price_total'))
            tmpl.total_purchase_quantity = qty
            tmpl.total_purchase_qty = qty
            tmpl.total_purchase_amount = amt

    # -------------------------------------------------------------
    # 3. Inventory Tab & Movement Lifecycle (Page 6)
    # -------------------------------------------------------------
    total_used_quantity = fields.Float(
        string="Total using/Used Quantity",
        compute="_compute_lifecycle_kpis",
        store=False,
    )
    total_disposal_quantity = fields.Float(
        string="Total Disposal Quantity",
        compute="_compute_lifecycle_kpis",
        store=False,
    )

    filter_department_id = fields.Many2one('hr.department', string="Select Department")
    filter_date_from = fields.Date(string="Date From")
    filter_date_to = fields.Date(string="Date To")

    dept_purchase_quantity = fields.Float(
        string="Department Purchase Quantity",
        compute="_compute_dept_filtered_metrics",
        store=False,
    )
    dept_used_quantity = fields.Float(
        string="Department Using/Used Quantity",
        compute="_compute_dept_filtered_metrics",
        store=False,
    )
    dept_disposal_quantity = fields.Float(
        string="Department Disposal Quantity",
        compute="_compute_dept_filtered_metrics",
        store=False,
    )

    def _compute_lifecycle_kpis(self):
        IssueLine = self.env['dsl.product.issue.line']
        DisposalLine = self.env['disposal.approval.line']
        for tmpl in self:
            if not tmpl.id:
                tmpl.total_used_quantity = 0.0
                tmpl.total_disposal_quantity = 0.0
                continue
            used_lines = IssueLine.search([
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('issue_id.state', 'in', ['issued', 'received']),
            ])
            tmpl.total_used_quantity = sum(used_lines.mapped('qty_issue'))

            disp_lines = DisposalLine.search([
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('disposal_id.state', '=', 'disposed'),
            ])
            tmpl.total_disposal_quantity = sum(disp_lines.mapped('quantity'))

    @api.depends('filter_department_id', 'filter_date_from', 'filter_date_to')
    def _compute_dept_filtered_metrics(self):
        IssueLine = self.env['dsl.product.issue.line']
        DisposalLine = self.env['disposal.approval.line']
        POLine = self.env['purchase.order.line']
        for tmpl in self:
            if not tmpl.id:
                tmpl.dept_used_quantity = 0.0
                tmpl.dept_disposal_quantity = 0.0
                tmpl.dept_purchase_quantity = 0.0
                continue

            # Department Used (SRF Issue)
            domain_used = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('issue_id.state', 'in', ['issued', 'received']),
            ]
            if tmpl.filter_department_id:
                domain_used.append(('issue_id.employee_id.department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                domain_used.append(('issue_id.issue_date', '>=', tmpl.filter_date_from))
            if tmpl.filter_date_to:
                domain_used.append(('issue_id.issue_date', '<=', tmpl.filter_date_to))

            tmpl.dept_used_quantity = sum(IssueLine.search(domain_used).mapped('qty_issue'))

            # Department Disposal
            domain_disp = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('disposal_id.state', '=', 'disposed'),
            ]
            if tmpl.filter_department_id:
                domain_disp.append(('disposal_id.department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                domain_disp.append(('disposal_id.date', '>=', tmpl.filter_date_from))
            if tmpl.filter_date_to:
                domain_disp.append(('disposal_id.date', '<=', tmpl.filter_date_to))

            tmpl.dept_disposal_quantity = sum(DisposalLine.search(domain_disp).mapped('quantity'))

            # Department / Date-range Purchase
            domain_po = [
                ('product_tmpl_id', '=', tmpl.id),
                ('state', 'in', ['purchase', 'done']),
            ]
            if tmpl.filter_department_id:
                domain_po.append('|')
                domain_po.append(('order_id.general_requisition_id.employee_id.department_id', '=', tmpl.filter_department_id.id))
                domain_po.append(('order_id.general_requisition_id.concerned_department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                domain_po.append(('date_order', '>=', fields.Datetime.to_datetime(tmpl.filter_date_from)))
            if tmpl.filter_date_to:
                domain_po.append(('date_order', '<=', fields.Datetime.to_datetime(tmpl.filter_date_to).replace(hour=23, minute=59, second=59)))

            tmpl.dept_purchase_quantity = sum(POLine.search(domain_po).mapped('product_qty'))

    # -------------------------------------------------------------
    # 4. Delivery Tab & Requisition Sync (Page 7)
    # -------------------------------------------------------------
    delivery_search_department_id = fields.Many2one('hr.department', string="Department")
    delivery_search_date_from = fields.Date(string="Date From")
    delivery_search_date_to = fields.Date(string="Date To")

    delivery_search_delivered_qty = fields.Float(
        string="Delivered",
        compute="_compute_delivery_search_report",
        store=False,
    )
    delivery_search_demand_qty = fields.Float(
        string="New Demand",
        compute="_compute_delivery_search_report",
        store=False,
    )
    filtered_delivery_issue_line_ids = fields.Many2many(
        'dsl.product.issue.line',
        string="Delivery Report",
        compute="_compute_delivery_search_report",
        store=False,
    )

    available_for_delivery = fields.Float(
        string="Available for Delivery",
        compute="_compute_delivery_totals",
        store=False,
        help="Available stock in the configured Central Store location ready for SRF delivery.",
    )
    total_delivered_qty = fields.Float(
        string="Delivered",
        compute="_compute_delivery_totals",
        store=False,
    )
    total_new_demand_qty = fields.Float(
        string="New Demand",
        compute="_compute_delivery_totals",
        store=False,
    )

    # Input for Delivery (Quick Issue Fields)
    quick_delivery_requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string="Requisition (Optional)",
        help="Optionally select an approved Main Requisition requesting this product to fulfill its pending demand directly.",
    )
    quick_delivery_allowed_req_ids = fields.Many2many(
        'dsl.general.requisition',
        compute="_compute_quick_delivery_allowed_reqs",
        string="Eligible Requisitions",
    )
    quick_delivery_date = fields.Date(string="Date", default=fields.Date.context_today)
    quick_delivery_details = fields.Char(string="Details (2-4 Words)")
    quick_delivery_qty = fields.Float(string="Quantity", default=1.0)
    quick_delivery_department_id = fields.Many2one('hr.department', string="Department")
    quick_delivery_employee_id = fields.Many2one('hr.employee', string="Recipient Employee")
    quick_delivery_allowed_employee_ids = fields.Many2many(
        'hr.employee',
        compute="_compute_quick_delivery_allowed_employees",
        string="Allowed Recipient Employees",
    )

    delivery_issue_line_ids = fields.One2many(
        'dsl.product.issue.line',
        'product_tmpl_id',
        string="All Delivery Lines",
        domain=[('issue_id.state', 'in', ['issued', 'received'])],
    )

    def _get_central_store_location(self):
        """Return configured Central Store location (same source as SRF dsl.product.issue)."""
        param = self.env['ir.config_parameter'].sudo().get_param(
            'dsl_general_requisition.requisition_source_location_id'
        )
        if param:
            loc = self.env['stock.location'].sudo().browse(int(param))
            if loc.exists():
                return loc
        wh = self.env['stock.warehouse'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
        return wh.lot_stock_id if (wh and wh.lot_stock_id) else False

    def _compute_quick_delivery_allowed_reqs(self):
        ReqLine = self.env['dsl.general.requisition.line']
        for tmpl in self:
            if not tmpl.id:
                tmpl.quick_delivery_allowed_req_ids = False
                continue
            lines = ReqLine.search([
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('requisition_id.state', 'in', ['ci_approved', 'open_pending', 'po_processing', 'received']),
            ]).filtered(lambda l: (l.qty_required - l.qty_issued) > 0)
            tmpl.quick_delivery_allowed_req_ids = lines.mapped('requisition_id')

    @api.depends('quick_delivery_department_id')
    def _compute_quick_delivery_allowed_employees(self):
        Employee = self.env['hr.employee']
        all_emps = Employee.search([])
        for tmpl in self:
            if tmpl.quick_delivery_department_id:
                tmpl.quick_delivery_allowed_employee_ids = Employee.search([
                    ('department_id', '=', tmpl.quick_delivery_department_id.id),
                ])
            else:
                tmpl.quick_delivery_allowed_employee_ids = all_emps

    @api.onchange('quick_delivery_requisition_id')
    def _onchange_quick_delivery_requisition_id(self):
        if self.quick_delivery_requisition_id:
            req = self.quick_delivery_requisition_id
            if req.employee_id:
                self.quick_delivery_employee_id = req.employee_id
                if req.employee_id.department_id:
                    self.quick_delivery_department_id = req.employee_id.department_id
            req_line = req.line_ids.filtered(
                lambda l: l.product_id.product_tmpl_id == self._origin and (l.qty_required - l.qty_issued) > 0
            )[:1]
            if req_line:
                pending = max(0.0, req_line.qty_required - req_line.qty_issued)
                avail = self.available_for_delivery
                self.quick_delivery_qty = min(pending, avail) if avail > 0 else pending
            if not self.quick_delivery_details:
                self.quick_delivery_details = req.reason or req.name

    @api.onchange('quick_delivery_employee_id')
    def _onchange_quick_delivery_employee_id(self):
        if self.quick_delivery_employee_id and self.quick_delivery_employee_id.department_id:
            self.quick_delivery_department_id = self.quick_delivery_employee_id.department_id

    @api.onchange('quick_delivery_department_id')
    def _onchange_quick_delivery_department_id(self):
        if (
            self.quick_delivery_department_id
            and self.quick_delivery_employee_id
            and self.quick_delivery_employee_id.department_id != self.quick_delivery_department_id
        ):
            self.quick_delivery_employee_id = False

    @api.depends('qty_available', 'delivery_issue_line_ids.qty_issue')
    def _compute_delivery_totals(self):
        ReqLine = self.env['dsl.general.requisition.line']
        central_loc = self._get_central_store_location()
        for tmpl in self:
            if central_loc and tmpl.id:
                central_qty = tmpl.sudo().with_context(location=central_loc.id).qty_available
                tmpl.available_for_delivery = max(0.0, central_qty)
            else:
                tmpl.available_for_delivery = max(0.0, tmpl.qty_available)
            if not tmpl.id:
                tmpl.total_delivered_qty = 0.0
                tmpl.total_new_demand_qty = 0.0
                continue
            lines = tmpl.delivery_issue_line_ids.filtered(lambda l: l.issue_id.state in ('issued', 'received'))
            tmpl.total_delivered_qty = sum(lines.mapped('qty_issue'))

            open_req_lines = ReqLine.search([
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('requisition_id.state', 'in', ACTIVE_REQ_STATES),
            ])
            tmpl.total_new_demand_qty = sum(max(0.0, l.qty_required - l.qty_issued) for l in open_req_lines)

    @api.depends('delivery_search_department_id', 'delivery_search_date_from', 'delivery_search_date_to')
    def _compute_delivery_search_report(self):
        IssueLine = self.env['dsl.product.issue.line']
        ReqLine = self.env['dsl.general.requisition.line']
        for tmpl in self:
            if not tmpl.id:
                tmpl.delivery_search_delivered_qty = 0.0
                tmpl.delivery_search_demand_qty = 0.0
                tmpl.filtered_delivery_issue_line_ids = IssueLine
                continue

            # Delivered search (also powers the Delivery Report table!)
            domain_del = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('issue_id.state', 'in', ['issued', 'received']),
            ]
            if tmpl.delivery_search_department_id:
                domain_del.append(('issue_id.employee_id.department_id', '=', tmpl.delivery_search_department_id.id))
            if tmpl.delivery_search_date_from:
                domain_del.append(('issue_id.issue_date', '>=', tmpl.delivery_search_date_from))
            if tmpl.delivery_search_date_to:
                domain_del.append(('issue_id.issue_date', '<=', tmpl.delivery_search_date_to))

            matched_lines = IssueLine.search(domain_del, order='id desc')
            tmpl.filtered_delivery_issue_line_ids = matched_lines
            tmpl.delivery_search_delivered_qty = sum(matched_lines.mapped('qty_issue'))

            # Demand search from active General Requisitions
            domain_dem = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('requisition_id.state', 'in', ACTIVE_REQ_STATES),
            ]
            if tmpl.delivery_search_department_id:
                domain_dem.append('|')
                domain_dem.append(('requisition_id.employee_id.department_id', '=', tmpl.delivery_search_department_id.id))
                domain_dem.append(('requisition_id.concerned_department_id', '=', tmpl.delivery_search_department_id.id))
            if tmpl.delivery_search_date_from:
                domain_dem.append(('requisition_id.requisition_date', '>=', tmpl.delivery_search_date_from))
            if tmpl.delivery_search_date_to:
                domain_dem.append(('requisition_id.requisition_date', '<=', tmpl.delivery_search_date_to))
            req_lines = ReqLine.search(domain_dem)
            tmpl.delivery_search_demand_qty = sum(max(0.0, l.qty_required - l.qty_issued) for l in req_lines)

    def action_quick_deliver(self):
        """Action for 'Input for Delivery' section to quickly create and validate an SRF issue.
        Strictly enforces Store Keeper / Manager permissions, Central Store availability,
        explicit recipient selection, and optional Main Requisition demand fulfillment.
        """
        self.ensure_one()
        user = self.env.user
        if not (
            self.env.is_superuser()
            or self.env.is_admin()
            or user.has_group('dsl_general_requisition.group_requisition_store_keeper')
            or user.has_group('dsl_general_requisition.group_requisition_manager')
        ):
            raise UserError(_("Only a Central Store Keeper or CI Management Approver can issue stock directly."))

        delivered_qty = self.quick_delivery_qty
        if delivered_qty <= 0:
            raise UserError(_("Please specify a valid quantity to deliver."))

        central_loc = self._get_central_store_location()
        available_central = self.available_for_delivery
        if delivered_qty > available_central:
            loc_label = central_loc.display_name if central_loc else _('Central Store')
            raise UserError(
                _("Delivery quantity (%s) exceeds available stock (%s) in %s.")
                % (delivered_qty, available_central, loc_label)
            )

        req = self.quick_delivery_requisition_id
        recipient = self.quick_delivery_employee_id or (req.employee_id if req else False)
        if not recipient:
            raise UserError(_("Please select a Recipient Employee before issuing stock."))

        product = self.product_variant_id or self.product_variant_ids[:1]
        if not product:
            raise UserError(_("No product variant found for this template."))

        # Resolve matching requisition line if linked to a Main Requisition
        req_line = False
        if req:
            req_line = req.line_ids.filtered(
                lambda l: l.product_id.product_tmpl_id == self and (l.qty_required - l.qty_issued) > 0
            )[:1]
            if req_line:
                pending = max(0.0, req_line.qty_required - req_line.qty_issued)
                if delivered_qty > pending:
                    raise UserError(
                        _("Delivery quantity (%s) exceeds pending requisition quantity (%s) on %s.")
                        % (delivered_qty, pending, req.name)
                    )

        dest_loc = (
            (req.destination_location_id if req and req.destination_location_id else False)
            or (recipient.location_id if hasattr(recipient, 'location_id') and recipient.location_id else False)
            or self.env['stock.location'].sudo().search([('usage', '=', 'customer')], limit=1)
        )
        source_loc = (req.source_location_id if req and req.source_location_id else False) or central_loc

        srf_line_vals = {
            'product_id': product.id,
            'qty_issue': delivered_qty,
            'uom_id': self.uom_id.id,
        }
        if req_line:
            srf_line_vals.update({
                'requisition_line_id': req_line.id,
                'qty_requested': req_line.qty_required,
                'qty_previously_issued': req_line.qty_issued,
            })

        issue_vals = {
            'srf_type': ('remaining_po' if req and (req.state == 'received' or req.purchase_order_ids) else 'initial_stock') if req else 'general',
            'requisition_id': req.id if req else False,
            'requisition_team_id': (req.requisition_team_id.id if req and req.requisition_team_id else False) or self.env.user._get_default_requisition_team(),
            'employee_id': recipient.id,
            'issue_date': self.quick_delivery_date or fields.Date.context_today(self),
            'notes': self.quick_delivery_details or (req.name if req else _('Quick delivery from product profile')),
            'line_ids': [(0, 0, srf_line_vals)],
        }
        if source_loc:
            issue_vals['source_location_id'] = source_loc.id
        if dest_loc:
            issue_vals['location_id'] = dest_loc.id

        issue = self.env['dsl.product.issue'].sudo().create(issue_vals)
        issue.action_confirm()
        issue.action_issue()

        self.write({
            'quick_delivery_requisition_id': False,
            'quick_delivery_qty': 1.0,
            'quick_delivery_details': False,
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Delivery Completed'),
                'message': _('Delivery of %s %s to %s recorded successfully under SRF %s.') % (
                    delivered_qty, self.uom_id.name, recipient.name, issue.name
                ),
                'type': 'success',
                'sticky': False,
            },
        }


class ProductIssueLine(models.Model):
    _inherit = 'dsl.product.issue.line'

    product_tmpl_id = fields.Many2one(
        'product.template',
        related='product_id.product_tmpl_id',
        string="Product Template",
        store=True,
        index=True,
    )
    delivery_date = fields.Date(
        related='issue_id.issue_date',
        string="Date",
        readonly=True,
    )
    requisition_no = fields.Char(
        string="Requisition Number",
        compute="_compute_requisition_no",
        store=False,
    )
    employee_id = fields.Many2one(
        related='issue_id.employee_id',
        string="Employee Name",
        readonly=True,
    )
    department_id = fields.Many2one(
        'hr.department',
        related='issue_id.employee_id.department_id',
        string="Department",
        store=True,
        readonly=True,
    )

    @api.depends('issue_id.requisition_id', 'issue_id.name')
    def _compute_requisition_no(self):
        for line in self:
            if line.issue_id.requisition_id:
                line.requisition_no = line.issue_id.requisition_id.name
            else:
                line.requisition_no = line.issue_id.name
