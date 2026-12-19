# -*- coding: utf-8 -*-
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ProductIssue(models.Model):
    _name = "dsl.product.issue"
    _description = "Store Requisition Form (SRF)"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "issue_date desc, id desc"

    name = fields.Char(
        string='SRF No.',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('New'),
        tracking=True,
    )

    srf_type = fields.Selection([
        ('initial_stock', 'Store Stock Issue'),
        ('remaining_po', 'PO Received Stock Issue'),
        ('general', 'General Store Issue'),
    ], string="Issue Type", default='initial_stock', required=True, tracking=True)

    employee_id = fields.Many2one('hr.employee', string="Requested By / Recipient", required=True, tracking=True)
    location_id = fields.Many2one('stock.location', string="Hall Destination Location", tracking=True)
    source_location_id = fields.Many2one(
        'stock.location',
        string="Central Store Location",
        compute='_compute_source_location_id',
        store=True,
        readonly=False,
        tracking=True,
    )
    allowed_employee_ids = fields.Many2many('hr.employee', compute='_compute_allowed_employees')

    requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string="Main Requisition",
        tracking=True,
        domain="[('state', 'in', ['ci_approved', 'open_pending', 'po_processing', 'rfq_comparison', 'quotation_approved', 'received', 'dept_approved'])]",
    )
    requisition_team_id = fields.Many2one(
        'dsl.requisition.team',
        string="Requisition Team",
        compute='_compute_requisition_team_id',
        store=True,
        readonly=False,
        tracking=True,
        index=True,
        help="Requisition Team responsible for this Store Requisition Form (auto-inherited from Main Requisition).",
    )

    @api.depends('requisition_id.requisition_team_id')
    def _compute_requisition_team_id(self):
        for rec in self:
            if rec.requisition_id and rec.requisition_id.requisition_team_id:
                rec.requisition_team_id = rec.requisition_id.requisition_team_id
            elif not rec.requisition_team_id:
                rec.requisition_team_id = self.env.user._get_default_requisition_team()

    picking_id = fields.Many2one(
        'stock.picking',
        string="Stock Transfer Reference",
        readonly=True,
        copy=False,
        tracking=True,
    )

    issued_by_id = fields.Many2one('res.users', string="Issued By (Store Keeper)", readonly=True, copy=False, tracking=True)
    issue_date = fields.Date(string="Issue Date", default=fields.Date.context_today, required=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Verified'),
        ('issued', 'Issued'),
        ('received', 'Received'),
    ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)

    line_ids = fields.One2many('dsl.product.issue.line', 'issue_id', string='Items to Issue')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    notes = fields.Text(string="Store Issue Remarks")
    is_recipient = fields.Boolean(compute='_compute_is_recipient', string='Is Recipient')

    @api.depends('requisition_id.source_location_id')
    def _compute_source_location_id(self):
        for rec in self:
            if rec.requisition_id and rec.requisition_id.source_location_id:
                rec.source_location_id = rec.requisition_id.source_location_id
            elif not rec.source_location_id:
                param = self.env['ir.config_parameter'].sudo().get_param(
                    'dsl_general_requisition.requisition_source_location_id'
                )
                if param:
                    rec.source_location_id = int(param)
                else:
                    wh = self.env['stock.warehouse'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
                    rec.source_location_id = wh.lot_stock_id.id if (wh and wh.lot_stock_id) else False

    def _compute_is_recipient(self):
        for rec in self:
            rec.is_recipient = (rec.employee_id.user_id.id == self.env.uid) or self.env.is_admin()

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        req_id = self.env.context.get('default_requisition_id')
        if req_id and 'line_ids' in fields_list and not res.get('line_ids'):
            req = self.env['dsl.general.requisition'].browse(req_id)
            lines = []
            for req_line in req.line_ids:
                pending = max(0.0, req_line.qty_required - req_line.qty_issued)
                if pending > 0:
                    qty_to_issue = min(pending, req_line.qty_available) if req_line.qty_available > 0 else pending
                    lines.append((0, 0, {
                        'requisition_line_id': req_line.id,
                        'product_id': req_line.product_id.id,
                        'qty_requested': req_line.qty_required,
                        'qty_previously_issued': req_line.qty_issued,
                        'qty_issue': qty_to_issue,
                        'uom_id': req_line.uom_id.id,
                    }))
            res['line_ids'] = lines
        return res

    @api.depends('location_id')
    def _compute_allowed_employees(self):
        for rec in self:
            if rec.location_id:
                emps = self.env['hr.employee'].search([('location_id', '=', rec.location_id.id)])
                rec.allowed_employee_ids = emps if emps else self.env['hr.employee'].search([])
            else:
                rec.allowed_employee_ids = self.env['hr.employee'].search([])

    @api.onchange('employee_id')
    def _onchange_employee_id_for_location(self):
        if self.employee_id and self.employee_id.location_id:
            self.location_id = self.employee_id.location_id.id

    @api.onchange('location_id')
    def _onchange_location_id_for_employee(self):
        pass

    @api.onchange('requisition_id')
    def _onchange_requisition_id(self):
        if self.requisition_id:
            self.employee_id = self.requisition_id.employee_id
            self.location_id = self.requisition_id.destination_location_id
            self.source_location_id = self.requisition_id.source_location_id
            lines = []
            for req_line in self.requisition_id.line_ids:
                pending = max(0.0, req_line.qty_required - req_line.qty_issued)
                if pending > 0:
                    qty_to_issue = min(pending, req_line.qty_available) if req_line.qty_available > 0 else pending
                    lines.append((0, 0, {
                        'requisition_line_id': req_line.id,
                        'product_id': req_line.product_id.id,
                        'qty_requested': req_line.qty_required,
                        'qty_previously_issued': req_line.qty_issued,
                        'qty_issue': qty_to_issue,
                        'uom_id': req_line.uom_id.id,
                    }))
            self.line_ids = False
            self.line_ids = lines

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.product.issue') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def _validate_picking(self, picking):
        """Helper to validate a picking in Odoo 18."""
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True

        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            wiz_model = self.env[result['res_model']].sudo()
            wiz = wiz_model.browse(result.get('res_id')) if result.get('res_id') else wiz_model.create({'pick_ids': [(4, picking.id)]})
            wiz.process()
        if picking.state != 'done':
            for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                move.quantity = move.product_uom_qty
                move.picked = True
                move._action_done()

    def action_issue(self):
        """Issue Stock & Update Inventory Automatically:
        1. Validates an internal stock.picking (Central Store -> Hall Location).
        2. Updates qty_issued on Main Requisition lines.
        3. If Pending Items remain -> Sets Main Requisition to 'open_pending' (Keep Main Requisition Open for Pending Items).
        4. If 100% of items are issued -> Closes Main Requisition ('done').
        """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No items to issue."))

        company = self.company_id or self.env.company

        # Search for Internal Transfer picking type
        picking_type = self.env['stock.picking.type'].sudo().search([
            ('code', '=', 'internal'),
            ('warehouse_id.company_id', '=', company.id)
        ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].sudo().search([
                ('code', '=', 'internal')
            ], limit=1)
        if not picking_type:
            warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
            if warehouse and warehouse.int_type_id:
                warehouse.int_type_id.sudo().active = True
                picking_type = warehouse.int_type_id
        if not picking_type:
            archived = self.env['stock.picking.type'].sudo().with_context(active_test=False).search([
                ('code', '=', 'internal'),
                ('warehouse_id.company_id', '=', company.id)
            ], limit=1)
            if not archived:
                archived = self.env['stock.picking.type'].sudo().with_context(active_test=False).search([
                    ('code', '=', 'internal')
                ], limit=1)
            if archived:
                archived.sudo().active = True
                picking_type = archived

        if not picking_type:
            raise UserError(_("No internal picking type found. Please configure an 'Internal Transfer' operation type."))

        if self.requisition_id:
            source_loc = self.source_location_id or self.requisition_id.source_location_id
            dest_loc = self.location_id or self.requisition_id.destination_location_id
        else:
            source_loc = self.source_location_id or picking_type.default_location_src_id or picking_type.warehouse_id.lot_stock_id
            dest_loc = self.location_id or picking_type.default_location_dest_id

        if not source_loc or not dest_loc:
            raise UserError(_("Please configure Central Store (Source) and Hall (Destination) locations."))

        picking_vals = {
            'partner_id': self.employee_id.user_id.partner_id.id if self.employee_id.user_id else False,
            'picking_type_id': picking_type.id,
            'location_id': source_loc.id,
            'location_dest_id': dest_loc.id,
            'origin': f"{self.requisition_id.name} / {self.name}" if self.requisition_id else self.name,
            'company_id': company.id,
        }
        picking = self.env['stock.picking'].sudo().create(picking_vals)

        issued_summary = []
        for line in self.line_ids.filtered(lambda l: l.qty_issue > 0):
            if line.qty_issue > line.qty_available:
                raise UserError(
                    _("You are trying to issue %s of '%s', but only %s is currently available in Central Store (%s).")
                    % (line.qty_issue, line.product_id.name, line.qty_available, source_loc.display_name)
                )

            self.env['stock.move'].sudo().create({
                'name': _('%s - SRF Issue') % self.name,
                'product_id': line.product_id.id,
                'product_uom_qty': line.qty_issue,
                'product_uom': line.uom_id.id,
                'picking_id': picking.id,
                'location_id': source_loc.id,
                'location_dest_id': dest_loc.id,
                'origin': f"{self.requisition_id.name} / {self.name}" if self.requisition_id else self.name,
                'company_id': company.id,
            })

            if line.requisition_line_id:
                line.requisition_line_id.sudo().write({
                    'qty_issued': line.requisition_line_id.qty_issued + line.qty_issue,
                })
            issued_summary.append(f"{line.product_id.display_name}: {line.qty_issue} {line.uom_id.name}")

        picking.action_confirm()
        picking.action_assign()
        self._validate_picking(picking)

        self.write({
            'state': 'issued',
            'picking_id': picking.id,
            'issued_by_id': self.env.user.id,
        })

        # Update Main Requisition state automatically
        if self.requisition_id:
            req = self.requisition_id
            req.sudo().write({'issue_date': fields.Date.context_today(self)})
            req._compute_totals()
            all_issued = all(l.qty_issued >= l.qty_required for l in req.line_ids)
            if all_issued:
                req.sudo().message_post(
                    body=Markup(_("Store Requisition Form <b>%s</b> issued (%s).<br/>"
                                  "All requested items have been issued. Closing Main Requisition."))
                    % (self.name, ", ".join(issued_summary))
                )
                req.sudo().action_done()
            else:
                if req.state in ('ci_approved', 'received', 'done'):
                    req.sudo().write({'state': 'open_pending'})
                req.sudo().message_post(
                    body=Markup(_("Store Requisition Form <b>%s</b> issued available stock (%s).<br/>"
                                  "<b>%s</b> unit(s) remain pending for Purchase Order."))
                    % (self.name, ", ".join(issued_summary), req.total_qty_pending)
                )

    def action_receive_by_user(self):
        self.sudo().write({'state': 'received'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_print_srf(self):
        self.ensure_one()
        return self.env.ref('dsl_general_requisition.action_report_srf').report_action(self)


class ProductIssueLine(models.Model):
    _name = "dsl.product.issue.line"
    _description = "Store Requisition Form Line"

    issue_id = fields.Many2one('dsl.product.issue', string="SRF Reference", required=True, ondelete='cascade')
    requisition_line_id = fields.Many2one('dsl.general.requisition.line', string="Main Requisition Line")
    product_id = fields.Many2one('product.product', string="Product", required=True, domain=[('type', '=', 'consu')])

    qty_requested = fields.Float(string="Total Requested", readonly=True)
    qty_previously_issued = fields.Float(string="Previously Issued", readonly=True)
    qty_available = fields.Float(string="Available in Store", compute='_compute_qty_available')
    qty_issue = fields.Float(string="Qty to Issue Now", required=True)
    uom_id = fields.Many2one('uom.uom', string="UoM", required=True)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.uom_id:
            self.uom_id = self.product_id.uom_id.id

    @api.depends('product_id', 'issue_id.source_location_id', 'issue_id.requisition_id.source_location_id')
    def _compute_qty_available(self):
        for line in self:
            if line.product_id:
                src_loc = line.issue_id.source_location_id or (line.issue_id.requisition_id and line.issue_id.requisition_id.source_location_id)
                if src_loc:
                    line.qty_available = max(0.0, line.product_id.sudo().with_context(location=src_loc.id).qty_available)
                else:
                    line.qty_available = max(0.0, line.product_id.sudo().qty_available)
            else:
                line.qty_available = 0.0
