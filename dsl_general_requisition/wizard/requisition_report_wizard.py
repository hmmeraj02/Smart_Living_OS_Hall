# -*- coding: utf-8 -*-
from datetime import datetime, time
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslGeneralRequisitionReportWizard(models.TransientModel):
    _name = 'dsl.general.requisition.report.wizard'
    _description = 'Main Requisition PDF Report Wizard'

    from_date = fields.Date(
        string='From Date',
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    to_date = fields.Date(
        string='To Date',
        required=True,
        default=fields.Date.context_today,
    )
    report_style = fields.Selection([
        ('detailed', 'Detailed (With Item Lines)'),
        ('summary', 'Summary Only'),
    ], string='Report Format', default='detailed', required=True)

    employee_ids = fields.Many2many(
        'hr.employee',
        'dsl_gen_req_rep_wiz_emp_rel',
        'wizard_id',
        'employee_id',
        string='Requested By',
    )
    destination_location_ids = fields.Many2many(
        'stock.location',
        'dsl_gen_req_rep_wiz_loc_rel',
        'wizard_id',
        'location_id',
        string='Hall / Destination Locations',
        domain="[('usage', '=', 'internal')]",
    )
    requisition_team_ids = fields.Many2many(
        'dsl.requisition.team',
        'dsl_gen_req_rep_wiz_team_rel',
        'wizard_id',
        'team_id',
        string='Requisition Teams',
    )
    stock_check_status = fields.Selection([
        ('all', 'All'),
        ('full', 'In Stock'),
        ('partial', 'Partial Stock'),
        ('none', 'Out of Stock'),
        ('fulfilled', 'Fulfilled'),
    ], string='Stock Availability', default='all', required=True)

    state = fields.Selection([
        ('all', 'All'),
        ('draft', 'Draft'),
        ('confirmed', 'Submitted'),
        ('dept_approved', 'Dept. Approved'),
        ('verified', 'Verified'),
        ('inventory_checked', 'Inventory Checked'),
        ('ci_approved', 'CI Approved'),
        ('open_pending', 'Partially Issued'),
        ('po_processing', 'PO in Progress'),
        ('received', 'PO Received'),
        ('done', 'Closed'),
        ('rejected', 'Rejected'),
    ], string='Status', default='all', required=True)

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for rec in self:
            if rec.from_date and rec.to_date and rec.to_date < rec.from_date:
                raise UserError(_("'To Date' cannot be earlier than 'From Date'."))

    def _build_report_payload(self):
        self.ensure_one()
        self.env['dsl.general.requisition'].sudo()._normalize_legacy_states()
        domain = [
            ('requisition_date', '>=', self.from_date),
            ('requisition_date', '<=', self.to_date),
        ]
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))
        if self.destination_location_ids:
            domain.append(('destination_location_id', 'in', self.destination_location_ids.ids))
        if self.requisition_team_ids:
            domain.append(('requisition_team_id', 'in', self.requisition_team_ids.ids))
        if self.state != 'all':
            if self.state == 'po_processing':
                domain.append(('state', 'in', ('po_processing', 'rfq_comparison', 'quotation_approved')))
            else:
                domain.append(('state', '=', self.state))

        requisitions = self.env['dsl.general.requisition'].search(
            domain, order='requisition_date asc, id asc',
        )
        if self.stock_check_status != 'all':
            requisitions = requisitions.filtered(
                lambda r: r.stock_check_status == self.stock_check_status
            )

        state_labels = dict(self._fields['state'].selection)
        stock_labels = dict(self._fields['stock_check_status'].selection)
        style_labels = dict(self._fields['report_style'].selection)

        return {
            'requisition_ids': requisitions.ids,
            'from_date': fields.Date.to_string(self.from_date),
            'to_date': fields.Date.to_string(self.to_date),
            'report_style': self.report_style,
            'report_style_label': style_labels.get(self.report_style, 'Detailed'),
            'state_label': state_labels.get(self.state, 'All'),
            'stock_label': stock_labels.get(self.stock_check_status, 'All'),
            'employee_names': ', '.join(self.employee_ids.mapped('name')) if self.employee_ids else 'All',
            'location_names': ', '.join(self.destination_location_ids.mapped('display_name')) if self.destination_location_ids else 'All',
            'team_names': ', '.join(self.requisition_team_ids.mapped('name')) if self.requisition_team_ids else 'All',
        }

    def action_print_report(self):
        self.ensure_one()
        data = self._build_report_payload()
        return self.env.ref(
            'dsl_general_requisition.action_report_general_requisition_summary'
        ).report_action(self, data=data)


class DslRequisitionPurchaseReportWizard(models.TransientModel):
    _name = 'dsl.requisition.purchase.report.wizard'
    _description = 'Requisition Purchase PDF Report Wizard'

    from_date = fields.Date(
        string='From Date',
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    to_date = fields.Date(
        string='To Date',
        required=True,
        default=fields.Date.context_today,
    )
    report_style = fields.Selection([
        ('detailed', 'Detailed (With PO Item Lines)'),
        ('summary', 'Summary Only'),
    ], string='Report Format', default='detailed', required=True)

    only_requisition_pos = fields.Boolean(
        string='Only Requisition Purchase Orders',
        default=True,
        help='If checked, only Purchase Orders linked to a Main Requisition will be included.',
    )
    partner_ids = fields.Many2many(
        'res.partner',
        'dsl_req_po_rep_wiz_part_rel',
        'wizard_id',
        'partner_id',
        string='Vendors',
    )
    general_requisition_ids = fields.Many2many(
        'dsl.general.requisition',
        'dsl_req_po_rep_wiz_req_rel',
        'wizard_id',
        'requisition_id',
        string='Main Requisitions',
    )
    requisition_team_ids = fields.Many2many(
        'dsl.requisition.team',
        'dsl_req_po_rep_wiz_team_rel',
        'wizard_id',
        'team_id',
        string='Requisition Teams',
    )
    requisition_po_stage = fields.Selection([
        ('all', 'All'),
        ('rfq', 'Draft RFQ'),
        ('quotation_approved', 'Quotation Approved'),
        ('po_prepared', 'PO Prepared'),
        ('po_level_1', 'Level 1 Approved'),
        ('po_level_2', 'Level 2 Approved'),
        ('po_signed', 'Signed & Confirmed'),
        ('po_emailed', 'Sent to Vendor'),
        ('rejected', 'Rejected'),
    ], string='PO Approval Stage', default='all', required=True)

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for rec in self:
            if rec.from_date and rec.to_date and rec.to_date < rec.from_date:
                raise UserError(_("'To Date' cannot be earlier than 'From Date'."))

    def _build_report_payload(self):
        self.ensure_one()
        dt_from = datetime.combine(self.from_date, time.min)
        dt_to = datetime.combine(self.to_date, time.max)

        domain = [
            ('date_order', '>=', fields.Datetime.to_string(dt_from)),
            ('date_order', '<=', fields.Datetime.to_string(dt_to)),
        ]
        if self.only_requisition_pos:
            domain.append(('general_requisition_id', '!=', False))
        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))
        if self.general_requisition_ids:
            domain.append(('general_requisition_id', 'in', self.general_requisition_ids.ids))
        if self.requisition_team_ids:
            domain.append(('general_requisition_id.requisition_team_id', 'in', self.requisition_team_ids.ids))
        if self.requisition_po_stage != 'all':
            domain.append(('requisition_po_stage', '=', self.requisition_po_stage))
        else:
            domain.append(('requisition_po_stage', '!=', 'rejected'))
            domain.append(('state', '!=', 'cancel'))

        orders = self.env['purchase.order'].search(
            domain, order='date_order asc, id asc',
        )

        stage_labels = dict(self._fields['requisition_po_stage'].selection)
        style_labels = dict(self._fields['report_style'].selection)

        return {
            'purchase_order_ids': orders.ids,
            'from_date': fields.Date.to_string(self.from_date),
            'to_date': fields.Date.to_string(self.to_date),
            'report_style': self.report_style,
            'report_style_label': style_labels.get(self.report_style, 'Detailed'),
            'stage_label': stage_labels.get(self.requisition_po_stage, 'All'),
            'vendor_names': ', '.join(self.partner_ids.mapped('name')) if self.partner_ids else 'All',
            'requisition_names': ', '.join(self.general_requisition_ids.mapped('name')) if self.general_requisition_ids else 'All',
            'team_names': ', '.join(self.requisition_team_ids.mapped('name')) if self.requisition_team_ids else 'All',
        }

    def action_print_report(self):
        self.ensure_one()
        data = self._build_report_payload()
        return self.env.ref(
            'dsl_general_requisition.action_report_requisition_purchase_summary'
        ).report_action(self, data=data)


class IrActionsReportRequisitionInherit(models.Model):
    _inherit = 'ir.actions.report'

    def _get_rendering_context(self, report, docids, data):
        res = super()._get_rendering_context(report, docids, data)
        if report.report_name == 'dsl_general_requisition.report_general_requisition_summary':
            self.env['dsl.general.requisition'].sudo()._normalize_legacy_states()
            req_data = dict(data or {})
            wizard_ids = docids or (
                [self.env.context['active_id']] if self.env.context.get('active_id') else []
            )
            if 'from_date' not in req_data and wizard_ids:
                wizard = self.env['dsl.general.requisition.report.wizard'].browse(wizard_ids[0])
                if wizard.exists():
                    req_data.update(wizard._build_report_payload())
            req_ids = req_data.get('requisition_ids') or []
            docs = self.env['dsl.general.requisition'].browse(req_ids)
            res.update({
                'doc_ids': docs.ids,
                'doc_model': 'dsl.general.requisition',
                'docs': docs,
                'data': req_data,
            })
        elif report.report_name == 'dsl_general_requisition.report_requisition_purchase_summary':
            po_data = dict(data or {})
            wizard_ids = docids or (
                [self.env.context['active_id']] if self.env.context.get('active_id') else []
            )
            if 'from_date' not in po_data and wizard_ids:
                wizard = self.env['dsl.requisition.purchase.report.wizard'].browse(wizard_ids[0])
                if wizard.exists():
                    po_data.update(wizard._build_report_payload())
            po_ids = po_data.get('purchase_order_ids') or []
            docs = self.env['purchase.order'].browse(po_ids)
            res.update({
                'doc_ids': docs.ids,
                'doc_model': 'purchase.order',
                'docs': docs,
                'data': po_data,
            })
        return res

