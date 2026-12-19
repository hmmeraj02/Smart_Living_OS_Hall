# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)

ACTIVE_REQ_STATES = [
    'confirmed', 'dept_approved', 'verified', 'inventory_checked',
    'ci_approved', 'open_pending', 'po_processing', 'rfq_comparison',
    'quotation_approved', 'received',
]

APPROVAL_REQ_STATES = ['confirmed', 'dept_approved', 'verified', 'inventory_checked']


def _fmt_bdt(amount):
    """Format monetary amount cleanly with 2 decimals and thousands separators."""
    try:
        return "{:,.0f}".format(round(float(amount or 0.0)))
    except Exception:
        return "0"


class GeneralRequisitionDashboard(models.Model):
    _inherit = 'dsl.general.requisition'

    @api.model
    def get_requisition_dashboard_data(self, team_id=False):
        """
        Requisition-Team-scoped RPC aggregator for the unified Supply Chain Dashboard.
        Record visibility is enforced by Odoo ir.rule (Own Created + Requisition Team).
        Users with all-team oversight (Managers, Approvers, Central Officers, Admins)
        see all teams and can dynamically filter by team_id.
        Products (Inventory Catalog) are shared across all Supply Chain users.
        """
        user = self.env.user
        has_all_access = user._has_all_supply_team_access()
        is_manager = user.has_group('dsl_general_requisition.group_requisition_manager') or self.env.is_admin()
        is_dept_manager = user.has_group('dsl_general_requisition.group_requisition_dept_manager') or is_manager

        requested_team_id = int(team_id) if (has_all_access and team_id) else False

        # Available Requisition Teams for Management / Central Officer filter bar
        Team = self.env['dsl.requisition.team'].sudo()
        team_recs = Team.search([('active', '=', True)], order='sequence, name')
        teams = [{'id': t.id, 'name': t.name} for t in team_recs]

        # Determine display scope badge & color
        if has_all_access:
            if requested_team_id:
                sel_team = Team.browse(requested_team_id)
                scope_label = f"Team: {sel_team.name}" if sel_team.exists() else "All Teams"
                scope_key = 'it'
            else:
                scope_label = "All Teams"
                scope_key = 'admin'
        elif user.requisition_team_ids:
            names = ', '.join(user.requisition_team_ids.mapped('name'))
            scope_label = f"Team: {names}"
            low_names = names.lower()
            scope_key = 'civil' if ('civil' in low_names or 'logistics' in low_names or 'electrical' in low_names) else 'it'
        else:
            scope_label = "My Records"
            scope_key = 'civil'

        # Role title for subtitle
        if is_manager:
            role_title = "Management / All Teams Access"
        elif user.has_group('dsl_general_requisition.group_requisition_store_keeper'):
            role_title = "Store Keeper"
        elif user.has_group('dsl_general_requisition.group_requisition_purchase_officer'):
            role_title = "Procurement Officer"
        elif is_dept_manager:
            role_title = "Departmental Approver"
        elif user.has_group('dsl_general_requisition.group_requisition_verifier'):
            role_title = "Team Verifier"
        else:
            role_title = "Requisition User"

        today = fields.Date.today()
        start_of_month = today.replace(day=1)
        currency_symbol = self.env.company.currency_id.symbol or '৳'

        # Helper domain builder for Management / Central Officer team switcher
        def _team_dom(field_name='requisition_team_id'):
            if requested_team_id:
                return [(field_name, '=', requested_team_id)]
            return []

        # ── 1. Hall Requisitions (dsl.sl.core.requisition) ────────────────
        hall_active_count = 0
        if 'dsl.sl.core.requisition' in self.env and self.env['dsl.sl.core.requisition'].has_access('read'):
            try:
                core_dom = [('state', 'in', ['new', 'in_progress', 'pending'])]
                hall_active_count = self.env['dsl.sl.core.requisition'].search_count(core_dom)
            except Exception as e:
                _logger.warning("Dashboard Hall Req error: %s", e)

        # ── 2. Main Requisitions (dsl.general.requisition) ────────────────
        gen_dom = _team_dom('requisition_team_id')
        gen_records = (
            self.search(gen_dom, order='requisition_date desc, id desc', limit=100)
            if self.has_access('read') else self.browse()
        )
        req_active = 0
        req_waiting = 0
        req_ready_srf = 0
        req_closed = 0
        for g in gen_records:
            if g.state in ACTIVE_REQ_STATES:
                req_active += 1
            if g.state in APPROVAL_REQ_STATES:
                req_waiting += 1
            if g.state in ('ci_approved', 'open_pending', 'received') and g.total_qty_pending > 0:
                req_ready_srf += 1
            if g.state == 'done':
                req_closed += 1

        # ── 3. Inventory & Stock Alerts (product.template — Shared Catalog)
        ProductTmpl = self.env['product.template']
        products = (
            ProductTmpl.search([('type', '=', 'consu')])
            if ProductTmpl.has_access('read') else ProductTmpl.browse()
        )
        prod_count = len(products)
        total_stock_units = 0.0
        total_stock_value = 0.0

        # Active requisition demand per product.template (scoped to visible requisitions)
        demand_by_tmpl = {}
        ReqLine = self.env['dsl.general.requisition.line']
        if ReqLine.has_access('read'):
            req_line_dom = [('requisition_id.state', 'in', ACTIVE_REQ_STATES)]
            if requested_team_id:
                req_line_dom.append(('requisition_id.requisition_team_id', '=', requested_team_id))
            for rl in ReqLine.search(req_line_dom):
                pending = max(0.0, rl.qty_required - rl.qty_issued)
                if pending > 0 and rl.product_id and rl.product_id.product_tmpl_id:
                    tid = rl.product_id.product_tmpl_id.id
                    demand_by_tmpl[tid] = demand_by_tmpl.get(tid, 0.0) + pending

        stock_alerts = []
        for p in products:
            qty = max(0.0, p.qty_available)
            total_stock_units += qty
            total_stock_value += qty * (p.standard_price or 0.0)
            demand = demand_by_tmpl.get(p.id, 0.0)
            uom_name = p.uom_id.name if p.uom_id else 'Units'
            if qty <= 0:
                stock_alerts.append({
                    'id': p.id,
                    'model': 'product.template',
                    'code': p.default_code or '—',
                    'name': p.name,
                    'stock': f"0 {uom_name}",
                    'req_demand': f"{int(demand) if demand == int(demand) else round(demand, 2)} {uom_name}",
                    'has_demand': demand > 0,
                    'status': 'Out of Stock',
                    'badge': 'b-red',
                    'priority': 0 if demand > 0 else 1,
                })
            elif demand > qty or qty <= 5:
                stock_alerts.append({
                    'id': p.id,
                    'model': 'product.template',
                    'code': p.default_code or '—',
                    'name': p.name,
                    'stock': f"{int(qty) if qty == int(qty) else round(qty, 2)} {uom_name}",
                    'req_demand': f"{int(demand) if demand == int(demand) else round(demand, 2)} {uom_name}",
                    'has_demand': demand > 0,
                    'status': 'Low Stock',
                    'badge': 'b-amber',
                    'priority': 2 if demand > qty else 3,
                })

        stock_alerts.sort(key=lambda x: (x['priority'], x['name']))
        low_stock_count = len(stock_alerts)

        # ── 4. Purchase Orders (purchase.order) ───────────────────────────
        PurchaseOrder = self.env['purchase.order']
        po_dom = _team_dom('requisition_team_id')
        po_records = (
            PurchaseOrder.search(po_dom, order='date_order desc, id desc', limit=80)
            if PurchaseOrder.has_access('read') else PurchaseOrder.browse()
        )
        po_open = 0
        po_pending_appr = 0
        po_to_receive = 0
        po_total_amount = 0.0

        for po in po_records:
            if po.state == 'cancel':
                continue
            po_total_amount += po.amount_total or 0.0
            st = po.requisition_po_stage
            if po.state in ('draft', 'sent', 'to approve') or st in ('rfq', 'quotation_approved', 'po_prepared', 'po_level_1', 'po_level_2', 'po_signed'):
                po_open += 1
            if po.requires_po_approval and po.state not in ('purchase', 'done') and st in ('po_prepared', 'po_level_1', 'po_level_2'):
                po_pending_appr += 1
            if po.state in ('purchase', 'done'):
                has_incoming = any(pk.state not in ('done', 'cancel') for pk in po.picking_ids)
                if has_incoming:
                    po_to_receive += 1

        # ── 5. Store Requisition Forms / Delivery (dsl.product.issue) ─────
        ProductIssue = self.env['dsl.product.issue']
        srf_dom = _team_dom('requisition_team_id')
        srf_records = (
            ProductIssue.search(srf_dom, order='issue_date desc, id desc', limit=80)
            if ProductIssue.has_access('read') else ProductIssue.browse()
        )
        srf_month_count = 0
        issued_units_month = 0.0
        for srf in srf_records:
            if srf.state in ('issued', 'received') and srf.issue_date and srf.issue_date >= start_of_month:
                srf_month_count += 1
                issued_units_month += sum(srf.line_ids.mapped('qty_issue'))

        # ── 6. Disposal Approvals (disposal.approval) ─────────────────────
        DisposalApproval = self.env['disposal.approval']
        disp_dom = _team_dom('requisition_team_id')
        disp_records = (
            DisposalApproval.search(disp_dom, order='date desc, id desc', limit=50)
            if DisposalApproval.has_access('read') else DisposalApproval.browse()
        )
        disp_pending = sum(1 for d in disp_records if d.state in ('draft', 'under_review', 'approved'))
        disp_done = sum(1 for d in disp_records if d.state == 'disposed')

        # ── 7. Unified "My Pending Actions" Queue ─────────────────────────
        pending_actions = []

        req_action_map = {
            'confirmed': ('Requisition', 'Needs Dept. Approval', 'b-amber', 'Approve'),
            'dept_approved': ('Requisition', 'Needs Verification', 'b-amber', 'Verify'),
            'verified': ('Store Check', 'Ready for Stock Check', 'b-blue', 'Check Stock'),
            'inventory_checked': ('Requisition', 'Awaiting CI Approval', 'b-purple', 'CI Approve'),
            'ci_approved': ('Store (SRF)', 'CI Approved', 'b-green', 'Issue / PO'),
            'open_pending': ('Store (SRF)', 'Partially Issued', 'b-amber', 'Process'),
        }
        for g in gen_records:
            if g.state in req_action_map:
                area, st_lbl, badge, btn = req_action_map[g.state]
                items_str = ', '.join(
                    f"{int(l.qty_required)}x {l.product_id.name}" for l in g.line_ids[:2] if l.product_id
                ) or (g.reason or 'Items requested')
                loc_str = g.destination_location_id.name if g.destination_location_id else (
                    g.employee_id.department_id.name if g.employee_id and g.employee_id.department_id else 'Central Store'
                )
                pending_actions.append({
                    'id': g.id,
                    'model': 'dsl.general.requisition',
                    'ref': g.name,
                    'date': g.requisition_date.strftime('%d %b') if g.requisition_date else '',
                    'module': area,
                    'detail': f"{loc_str} — {items_str}",
                    'status': st_lbl,
                    'badge': badge,
                    'btn': btn,
                })

        po_action_map = {
            'po_prepared': ('Purchase', 'Awaiting L1 Check', 'b-amber', 'Approve L1'),
            'po_level_1': ('Purchase', 'Awaiting L2 Approval', 'b-purple', 'Approve L2'),
            'po_level_2': ('Purchase', 'Awaiting L2 Approval', 'b-purple', 'Approve L2'),
            'po_signed': ('Purchase', 'Ready to Send Vendor', 'b-blue', 'Send PO'),
        }
        for po in po_records:
            if po.state == 'cancel':
                continue
            has_incoming = po.state in ('purchase', 'done') and any(pk.state not in ('done', 'cancel') for pk in po.picking_ids)
            if has_incoming:
                items_str = ', '.join(f"{int(l.product_qty)}x {l.product_id.name}" for l in po.order_line[:2] if l.product_id) or po.name
                pending_actions.append({
                    'id': po.id,
                    'model': 'purchase.order',
                    'ref': po.po_official_number or po.name,
                    'date': po.date_order.strftime('%d %b') if po.date_order else '',
                    'module': 'Purchase',
                    'detail': f"{po.partner_id.name or 'Vendor'} — {items_str}",
                    'status': 'Ready to Receive',
                    'badge': 'b-blue',
                    'btn': 'Receive Stock',
                })
            elif po.requires_po_approval and po.requisition_po_stage in po_action_map and (
                po.requisition_po_stage == 'po_signed' or po.state not in ('purchase', 'done')
            ):
                area, st_lbl, badge, btn = po_action_map[po.requisition_po_stage]
                items_str = ', '.join(f"{int(l.product_qty)}x {l.product_id.name}" for l in po.order_line[:2] if l.product_id) or po.name
                pending_actions.append({
                    'id': po.id,
                    'model': 'purchase.order',
                    'ref': po.po_official_number or po.name,
                    'date': po.date_order.strftime('%d %b') if po.date_order else '',
                    'module': area,
                    'detail': f"{po.partner_id.name or 'Vendor'} — {items_str}",
                    'status': st_lbl,
                    'badge': badge,
                    'btn': btn,
                })

        for srf in srf_records:
            if srf.state == 'issued':
                pending_actions.append({
                    'id': srf.id,
                    'model': 'dsl.product.issue',
                    'ref': srf.name,
                    'date': srf.issue_date.strftime('%d %b') if srf.issue_date else '',
                    'module': 'Store (SRF)',
                    'detail': f"{srf.employee_id.name or 'Recipient'} — Awaiting Receipt Confirmation",
                    'status': 'Awaiting Receipt',
                    'badge': 'b-blue',
                    'btn': 'Confirm Receipt',
                })

        for disp in disp_records:
            if disp.state in ('under_review', 'approved'):
                pending_actions.append({
                    'id': disp.id,
                    'model': 'disposal.approval',
                    'ref': disp.name,
                    'date': disp.date.strftime('%d %b') if disp.date else '',
                    'module': 'Disposal',
                    'detail': f"{disp.department_id.name if disp.department_id else 'Store'} — {disp.subject}",
                    'status': 'Committee Review' if disp.state == 'under_review' else 'Ready to Dispose',
                    'badge': 'b-purple' if disp.state == 'under_review' else 'b-green',
                    'btn': 'Review' if disp.state == 'under_review' else 'Execute',
                })

        # ── 8. Recent Records (4 Tabs) ────────────────────────────────────
        req_state_labels = dict(self._fields['state'].selection)
        recent_req = []
        for g in gen_records[:15]:
            badge = 'b-gray'
            if g.state in ('confirmed', 'dept_approved', 'open_pending'):
                badge = 'b-amber'
            elif g.state in ('ci_approved', 'received', 'done'):
                badge = 'b-green'
            elif g.state in ('verified', 'inventory_checked', 'po_processing', 'rfq_comparison', 'quotation_approved'):
                badge = 'b-blue'
            elif g.state == 'rejected':
                badge = 'b-red'
            recent_req.append({
                'id': g.id,
                'ref': g.name,
                'date': g.requisition_date.strftime('%d %b %Y') if g.requisition_date else '',
                'hall': g.destination_location_id.name if g.destination_location_id else (g.employee_id.department_id.name if g.employee_id and g.employee_id.department_id else 'Central Store'),
                'items': ', '.join(f"{l.product_id.name} ({int(l.qty_required)})" for l in g.line_ids[:3] if l.product_id) or '—',
                'team': g.requisition_team_id.name if g.requisition_team_id else 'Unassigned',
                'status': req_state_labels.get(g.state, g.state),
                'badge': badge,
            })

        srf_state_labels = dict(self.env['dsl.product.issue']._fields['state'].selection)
        recent_srf = []
        for srf in srf_records[:15]:
            total_qty = sum(srf.line_ids.mapped('qty_issue'))
            badge = 'b-green' if srf.state == 'received' else ('b-blue' if srf.state == 'issued' else 'b-amber')
            recent_srf.append({
                'id': srf.id,
                'ref': srf.name,
                'date': srf.issue_date.strftime('%d %b %Y') if srf.issue_date else '',
                'req': srf.requisition_id.name if srf.requisition_id else 'Direct SRF',
                'recipient': srf.employee_id.name if srf.employee_id else '—',
                'items': ', '.join(f"{l.product_id.name} ({int(l.qty_issue)})" for l in srf.line_ids[:3] if l.product_id) or '—',
                'qty': f"{int(total_qty) if total_qty == int(total_qty) else round(total_qty, 2)} Units",
                'status': srf_state_labels.get(srf.state, srf.state),
                'badge': badge,
            })

        recent_po = []
        for po in po_records[:15]:
            bills = po.invoice_ids.filtered(lambda m: m.state != 'cancel')
            posted = bills.filtered(lambda m: m.state == 'posted')
            if posted and all(m.payment_state in ('paid', 'in_payment') for m in posted):
                bill_lbl, badge = 'Paid', 'b-green'
            elif posted:
                bill_lbl, badge = 'Invoiced', 'b-amber'
            elif po.invoice_status == 'to invoice':
                bill_lbl, badge = 'Waiting Bill', 'b-blue'
            else:
                bill_lbl, badge = 'Draft', 'b-gray'
            recent_po.append({
                'id': po.id,
                'ref': po.po_official_number or po.name,
                'date': po.date_order.strftime('%d %b %Y') if po.date_order else '',
                'vendor': po.partner_id.name if po.partner_id else '—',
                'items': ', '.join(f"{l.product_id.name} ({int(l.product_qty)})" for l in po.order_line[:3] if l.product_id) or '—',
                'amount': _fmt_bdt(po.amount_total),
                'bill': bill_lbl,
                'badge': badge,
            })

        disp_state_labels = dict(self.env['disposal.approval']._fields['state'].selection)
        disp_type_labels = dict(self.env['disposal.approval']._fields['disposal_type'].selection)
        recent_disp = []
        for d in disp_records[:15]:
            badge = 'b-green' if d.state == 'disposed' else ('b-purple' if d.state == 'approved' else ('b-amber' if d.state == 'under_review' else ('b-red' if d.state == 'cancel' else 'b-blue')))
            recent_disp.append({
                'id': d.id,
                'ref': d.name,
                'date': d.date.strftime('%d %b %Y') if d.date else '',
                'type': disp_type_labels.get(d.disposal_type, d.disposal_type),
                'subject': d.subject,
                'dept': d.department_id.name if d.department_id else '—',
                'val': _fmt_bdt(d.total_value),
                'status': disp_state_labels.get(d.state, d.state),
                'badge': badge,
            })

        return {
            'user': {
                'id': user.id,
                'name': user.name,
                'role_title': role_title,
                'is_manager': is_manager,
                'is_dept_manager': is_dept_manager,
                'has_all_access': has_all_access,
                'scope_label': scope_label,
                'scope_key': scope_key,
                'selected_team_id': requested_team_id or False,
            },
            'teams': teams,
            'currency_symbol': currency_symbol,
            'kpis': {
                'req_active': req_active,
                'req_hall': hall_active_count,
                'req_waiting': req_waiting,
                'req_ready_srf': req_ready_srf,
                'req_closed': req_closed,
                'prod_count': prod_count,
                'stock_units': int(total_stock_units),
                'stock_value': _fmt_bdt(total_stock_value),
                'low_stock': low_stock_count,
                'po_active': po_open,
                'po_pending_appr': po_pending_appr,
                'po_to_receive': po_to_receive,
                'po_amount': _fmt_bdt(po_total_amount),
                'srf_month': srf_month_count,
                'issued_units': int(issued_units_month),
                'disp_pending': disp_pending,
                'disp_done': disp_done,
            },
            'pending_actions': pending_actions[:100],
            'stock_alerts': stock_alerts[:200],
            'recent': {
                'req': recent_req,
                'srf': recent_srf,
                'po': recent_po,
                'disp': recent_disp,
            },
            'month_label': start_of_month.strftime('%B %Y'),
        }
