# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProductMovementAudit(models.Model):
    _name = "dsl.product.movement.audit"
    _description = "Product Movement Lifecycle Audit"
    _order = "date desc, id desc"

    product_tmpl_id = fields.Many2one('product.template', string="Product", required=True, ondelete='cascade')
    date = fields.Date(string="Date", default=fields.Date.context_today)
    responsible = fields.Char(string="Responsible")
    purchase_qty = fields.Float(string="Purchase Quantity", default=0.0)
    delivery_qty = fields.Float(string="Delivery Quantity", default=0.0)
    disposal_qty = fields.Float(string="Disposal Quantity", default=0.0)
    remarks = fields.Char(string="Remarks")


class ProductTemplateMovement(models.Model):
    _inherit = 'product.template'

    movement_audit_ids = fields.One2many(
        'dsl.product.movement.audit',
        'product_tmpl_id',
        string="Movement Report",
        compute="_compute_movement_audit_lines",
    )
    movement_total_quantity = fields.Float(
        string="Total Quantity",
        compute="_compute_movement_audit_lines",
    )

    @api.depends('filter_department_id', 'filter_date_from', 'filter_date_to')
    def _compute_movement_audit_lines(self):
        Audit = self.env['dsl.product.movement.audit']
        IssueLine = self.env['dsl.product.issue.line']
        DisposalLine = self.env['disposal.approval.line']
        POLine = self.env['purchase.order.line']

        for tmpl in self:
            if not tmpl.id:
                tmpl.movement_audit_ids = Audit
                tmpl.movement_total_quantity = 0.0
                continue

            records = []
            total_qty = 0.0

            # 1. Purchases (respecting date range & department filter)
            po_domain = [
                ('product_tmpl_id', '=', tmpl.id),
                ('state', 'in', ['purchase', 'done']),
            ]
            if tmpl.filter_department_id:
                po_domain.append('|')
                po_domain.append(('order_id.general_requisition_id.employee_id.department_id', '=', tmpl.filter_department_id.id))
                po_domain.append(('order_id.general_requisition_id.concerned_department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                po_domain.append(('date_order', '>=', fields.Datetime.to_datetime(tmpl.filter_date_from)))
            if tmpl.filter_date_to:
                po_domain.append(('date_order', '<=', fields.Datetime.to_datetime(tmpl.filter_date_to).replace(hour=23, minute=59, second=59)))

            for po in POLine.search(po_domain, order='date_order desc', limit=30):
                qty = po.product_qty
                total_qty += qty
                records.append({
                    'product_tmpl_id': tmpl.id,
                    'date': po.date_order.date() if po.date_order else fields.Date.today(),
                    'responsible': po.order_id.user_id.name or '',
                    'purchase_qty': qty,
                    'delivery_qty': 0.0,
                    'disposal_qty': 0.0,
                    'remarks': f"{po.order_id.po_official_number or po.order_id.name} ({po.partner_id.name or ''})",
                })

            # 2. Store Deliveries (SRF)
            issue_domain = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('issue_id.state', 'in', ['issued', 'received']),
            ]
            if tmpl.filter_department_id:
                issue_domain.append(('issue_id.employee_id.department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                issue_domain.append(('issue_id.issue_date', '>=', tmpl.filter_date_from))
            if tmpl.filter_date_to:
                issue_domain.append(('issue_id.issue_date', '<=', tmpl.filter_date_to))

            for iss in IssueLine.search(issue_domain, order='id desc', limit=30):
                qty = iss.qty_issue
                total_qty += qty
                dept_name = iss.department_id.name or (iss.issue_id.location_id.name if iss.issue_id.location_id else '')
                records.append({
                    'product_tmpl_id': tmpl.id,
                    'date': iss.issue_id.issue_date or fields.Date.today(),
                    'responsible': iss.issue_id.employee_id.name or '',
                    'purchase_qty': 0.0,
                    'delivery_qty': qty,
                    'disposal_qty': 0.0,
                    'remarks': f"{iss.issue_id.name}" + (f" – {dept_name}" if dept_name else ""),
                })

            # 3. Disposals
            disp_domain = [
                ('product_id.product_tmpl_id', '=', tmpl.id),
                ('disposal_id.state', '=', 'disposed'),
            ]
            if tmpl.filter_department_id:
                disp_domain.append(('disposal_id.department_id', '=', tmpl.filter_department_id.id))
            if tmpl.filter_date_from:
                disp_domain.append(('disposal_id.date', '>=', tmpl.filter_date_from))
            if tmpl.filter_date_to:
                disp_domain.append(('disposal_id.date', '<=', tmpl.filter_date_to))

            for disp in DisposalLine.search(disp_domain, order='id desc', limit=30):
                qty = disp.quantity
                total_qty += qty
                records.append({
                    'product_tmpl_id': tmpl.id,
                    'date': disp.disposal_id.date or fields.Date.today(),
                    'responsible': disp.disposal_id.responsible_id.name or '',
                    'purchase_qty': 0.0,
                    'delivery_qty': 0.0,
                    'disposal_qty': qty,
                    'remarks': f"{disp.disposal_id.name} ({disp.disposal_id.disposal_type})",
                })

            records.sort(key=lambda x: str(x['date']), reverse=True)
            audit_recs = Audit
            for vals in records[:40]:
                audit_recs += Audit.new(vals)

            tmpl.movement_audit_ids = audit_recs
            tmpl.movement_total_quantity = total_qty
