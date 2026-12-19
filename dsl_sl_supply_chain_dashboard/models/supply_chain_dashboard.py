# -*- coding: utf-8 -*-
import io
import base64
import logging
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo import models, api, fields, _
from odoo.exceptions import UserError, ValidationError, AccessError

_logger = logging.getLogger(__name__)


class DslSlSupplyChainDashboard(models.AbstractModel):
    _name = 'dsl.sl.supply.chain.dashboard'
    _description = 'Smart Living Supply Chain Intelligence & Inventory Operations Hub'

    def _check_supply_admin_access(self):
        if not self.env.user.has_group('dsl_sl_supply_chain_dashboard.group_supply_chain_admin') and not self.env.is_superuser():
            raise AccessError(_("Access Denied: You must have 'Supply Admin' rights to access the Supply Dashboard."))

    @api.model
    def get_supply_chain_dashboard_data(self, hall_id=False, store_id=False, period='this_month', date_from=False, date_to=False):
        """
        Master RPC data aggregator for the Smart Living Supply Chain Dashboard.
        Returns multi-location stock matrices, requisition fulfillment pipelines,
        in-transit tracking, custody handover ledger ('Who Received That'), room assets,
        KPIs, and Chart.js datasets.
        """
        self._check_supply_admin_access()
        self = self.sudo()
        today = fields.Date.today()
        company = self.env.company
        currency = company.currency_id if (company and company.currency_id) else False
        curr_symbol = currency.symbol if (currency and currency.symbol) else '৳'

        start_date, end_date = self._get_period_date_range(period, date_from, date_to, today)

        # ── 1. Fetch Halls ───────────────────────────────────────────────────────
        halls = []
        try:
            if 'dsl.sl' in self.env:
                halls = self.env['dsl.sl'].search_read(
                    [('active', '=', True)],
                    ['id', 'name', 'code', 'sl_type'],
                    order='name asc'
                )
        except Exception as e:
            _logger.warning("Error fetching halls: %s", e)

        selected_hall_id = False
        if hall_id and str(hall_id) != 'all':
            try:
                selected_hall_id = int(hall_id)
            except (ValueError, TypeError):
                selected_hall_id = False

        # ── 2. Fetch Warehouses & Internal Locations ─────────────────────────────
        stores = []
        try:
            locs = self.env['stock.location'].search_read(
                [('usage', '=', 'internal')],
                ['id', 'name', 'complete_name'],
                order='complete_name asc'
            )
            stores = locs
        except Exception as e:
            _logger.warning("Error fetching stock locations: %s", e)

        selected_store_id = False
        if store_id and str(store_id) != 'all':
            try:
                selected_store_id = int(store_id)
            except (ValueError, TypeError):
                selected_store_id = False

        # ── 3. Fetch SL Products Catalog ─────────────────────────────────────────
        products_list = []
        try:
            prod_domain = ['|', ('is_sl_product', '=', True), ('type', '=', 'consu')]
            # In Odoo 18, product.template has type 'consu' or 'service' (storable is consu with is_storable=True)
            prods = self.env['product.product'].search(prod_domain, limit=100)
            if not prods:
                prods = self.env['product.product'].search([], limit=50)

            for p in prods:
                products_list.append({
                    'id': p.id,
                    'name': p.name,
                    'default_code': p.default_code or '',
                    'uom_name': p.uom_id.name if p.uom_id else 'Units',
                    'standard_price': p.standard_price or 0.0,
                    'categ_name': p.categ_id.name if p.categ_id else 'General',
                })
        except Exception as e:
            _logger.warning("Error fetching products: %s", e)

        # ── 4. Fetch Rooms for Fast Requisitions ────────────────────────────────
        rooms_list = []
        try:
            room_domain = [('active', '=', True)]
            if selected_hall_id:
                room_domain.append(('sl_id', '=', selected_hall_id))
            rooms = self.env['dsl.room'].search_read(
                room_domain,
                ['id', 'name', 'sl_id', 'level_id'],
                limit=150,
                order='name asc'
            )
            for r in rooms:
                rooms_list.append({
                    'id': r['id'],
                    'name': r['name'],
                    'hall_id': r['sl_id'][0] if r['sl_id'] else False,
                    'hall_name': r['sl_id'][1] if r['sl_id'] else '',
                })
        except Exception as e:
            _logger.warning("Error fetching rooms: %s", e)

        # ── 5. Requisition Demand Pipeline Data ──────────────────────────────────
        req_domain = [('active', '=', True)]
        if selected_hall_id:
            req_domain.append(('sl_id', '=', selected_hall_id))
        if start_date:
            req_domain.append(('requisition_date', '>=', start_date))
        if end_date:
            req_domain.append(('requisition_date', '<=', end_date))

        requisitions = self.env['dsl.sl.core.requisition'].search(req_domain, order='requisition_date desc, id desc')

        total_demand_qty = 0.0
        total_dispatched_qty = 0.0
        total_received_qty = 0.0
        total_demand_value = 0.0

        requisition_pipeline = []
        dispatch_tracking = []

        for req in requisitions:
            lines_summary = []
            req_items_qty = 0.0
            req_disp_qty = 0.0
            req_recv_qty = 0.0
            req_val = 0.0

            for line in req.requisition_line_ids:
                q_req = line.quantity or 0.0
                q_disp = getattr(line, 'dispatched_qty', 0.0)
                q_recv = getattr(line, 'received_qty', 0.0)
                price = line.product_id.standard_price or 0.0

                req_items_qty += q_req
                req_disp_qty += q_disp
                req_recv_qty += q_recv
                req_val += (q_req * price)

                p_name = line.product_id.name if line.product_id else "Item"
                lines_summary.append(f"{p_name} x {int(q_req) if q_req.is_integer() else q_req}")

            total_demand_qty += req_items_qty
            total_dispatched_qty += req_disp_qty
            total_received_qty += req_recv_qty
            total_demand_value += req_val

            pending_qty = max(0.0, req_items_qty - req_recv_qty)
            fulfillment_pct = round((req_recv_qty / req_items_qty * 100), 1) if req_items_qty > 0 else 0.0

            supply_st = getattr(req, 'supply_status', 'demand') or 'demand'
            if req_recv_qty >= req_items_qty and req_items_qty > 0:
                supply_st = 'delivered'
            elif req_recv_qty > 0 and req_recv_qty < req_items_qty:
                supply_st = 'partial'
            elif req_disp_qty > 0 and req_recv_qty == 0:
                supply_st = 'dispatched'

            item_dict = {
                'id': req.id,
                'code': req.code or f"REQ-{req.id}",
                'name': req.name or 'Hall Maintenance',
                'date': str(req.requisition_date or today),
                'hall_id': req.sl_id.id if req.sl_id else False,
                'hall_name': req.sl_id.name if req.sl_id else 'All / Campus',
                'room_name': req.room_id.name if req.room_id else 'General / Hall Area',
                'requester_name': req.user_id.name if req.user_id else 'Hall Provost Office',
                'products_summary': ", ".join(lines_summary[:3]) + (f" (+{len(lines_summary)-3} more)" if len(lines_summary) > 3 else ""),
                'total_requested': req_items_qty,
                'total_dispatched': req_disp_qty,
                'total_received': req_recv_qty,
                'total_pending': pending_qty,
                'fulfillment_pct': fulfillment_pct,
                'supply_status': supply_st,
                'challan_no': getattr(req, 'dispatch_challan_no', '') or '',
                'driver_info': getattr(req, 'driver_info', '') or '',
                'latest_receiver': getattr(req, 'latest_receiver_name', '') or '',
            }
            requisition_pipeline.append(item_dict)

            # In-transit / active dispatches
            if supply_st in ['dispatched', 'partial'] or getattr(req, 'dispatch_challan_no', False):
                dispatch_tracking.append({
                    'id': req.id,
                    'requisition_code': req.code or f"REQ-{req.id}",
                    'challan_no': getattr(req, 'dispatch_challan_no', '') or f"CHL-{req.id:04d}",
                    'hall_name': req.sl_id.name if req.sl_id else 'Hall',
                    'dispatch_date': str(getattr(req, 'dispatch_date', '') or req.requisition_date or today)[:16],
                    'driver_info': getattr(req, 'driver_info', '') or 'Internal Logistics Team',
                    'items_summary': ", ".join(lines_summary[:2]) or 'Hall Materials',
                    'total_dispatched_qty': req_disp_qty or req_items_qty,
                    'status': 'in_transit' if supply_st == 'dispatched' else 'partial',
                })

        # ── 6. Multi-Location Stock Matrix Hub ───────────────────────────────────
        stock_matrix = []
        quant_domain = [('location_id.usage', '=', 'internal')]
        if selected_store_id:
            quant_domain.append(('location_id', '=', selected_store_id))

        quants = self.env['stock.quant'].search(quant_domain)
        central_on_hand_qty = 0.0
        central_on_hand_value = 0.0

        for q in quants:
            p = q.product_id
            if not p:
                continue
            qty = q.quantity or 0.0
            price = p.standard_price or 0.0
            val = qty * price

            if 'WH/Stock' in (q.location_id.complete_name or ''):
                central_on_hand_qty += qty
                central_on_hand_value += val

            # calculate demand for this product in current filter
            prod_demand = sum(l.quantity for r in requisitions for l in r.requisition_line_ids if l.product_id.id == p.id)
            net_free = qty - prod_demand

            if net_free < 0:
                reorder_status = 'stockout'
            elif net_free < 5:
                reorder_status = 'low_stock'
            else:
                reorder_status = 'adequate'

            stock_matrix.append({
                'quant_id': q.id,
                'product_id': p.id,
                'product_name': p.name,
                'sku': p.default_code or f"SKU-{p.id:04d}",
                'category': p.categ_id.name if p.categ_id else 'General',
                'location_id': q.location_id.id,
                'location_name': q.location_id.complete_name or q.location_id.name,
                'qty_on_hand': qty,
                'uom': p.uom_id.name if p.uom_id else 'Units',
                'demand_qty': prod_demand,
                'net_free': net_free,
                'reorder_status': reorder_status,
                'unit_cost': price,
                'stock_value': val,
            })

        # ── 7. Goods Receipt & Custody Ledger ("Who Received That") ──────────────
        custody_domain = []
        if selected_hall_id:
            custody_domain.append(('hall_id', '=', selected_hall_id))
        if start_date:
            custody_domain.append(('handover_date', '>=', f"{start_date} 00:00:00"))
        if end_date:
            custody_domain.append(('handover_date', '<=', f"{end_date} 23:59:59"))

        custodies = self.env['dsl.sl.supply.chain.custody'].search(custody_domain, order='handover_date desc, id desc')
        custody_ledger = []

        for c in custodies:
            items_str_list = []
            for l in c.line_ids:
                q_r = l.qty_received
                items_str_list.append(f"{l.product_id.name} x {int(q_r) if q_r.is_integer() else q_r}")

            custody_ledger.append({
                'id': c.id,
                'name': c.name,
                'requisition_code': c.requisition_id.code if c.requisition_id else 'Direct Transfer',
                'hall_id': c.hall_id.id if c.hall_id else False,
                'hall_name': c.hall_id.name if c.hall_id else 'Hall Store',
                'room_name': c.room_id.name if c.room_id else 'Hall Common Area',
                'receiver_name': c.receiver_name or 'Unspecified',
                'receiver_id_card': c.receiver_id_card or 'N/A',
                'receiver_designation': c.receiver_designation or 'Hall Supervisor',
                'receiver_phone': c.receiver_phone or '-',
                'handover_date': str(c.handover_date)[:16] if c.handover_date else str(today),
                'goods_condition': c.goods_condition,
                'verification_method': c.verification_method,
                'total_received': c.total_qty_received,
                'items_summary': ", ".join(items_str_list) or 'Delivered Materials',
                'verified_by_user': c.received_by_user_id.name if c.received_by_user_id else 'Store Officer',
                'notes': c.notes or '',
                'state': c.state,
            })

        # ── 8. Room Asset Deployment & Scrap Ledger ──────────────────────────────
        asset_domain = []
        if selected_hall_id:
            asset_domain.append(('hall_id', '=', selected_hall_id))
        assets = self.env['dsl.sl.supply.chain.room.asset'].search(asset_domain, order='allocation_date desc, id desc')
        room_assets = []
        for a in assets:
            room_assets.append({
                'id': a.id,
                'name': a.name,
                'hall_name': a.hall_id.name if a.hall_id else '',
                'room_name': a.room_id.name if a.room_id else '',
                'product_name': a.product_id.name if a.product_id else '',
                'student_name': a.student_id.name if a.student_id else 'Room Common Fixture',
                'quantity': a.quantity,
                'uom': a.uom_id.name if a.uom_id else 'Units',
                'serial_number': a.serial_number or '-',
                'allocation_date': str(a.allocation_date or today),
                'status': a.status,
                'condition': a.condition,
                'notes': a.notes or '',
            })

        # ── 9. KPIs & Metrics Calculation ────────────────────────────────────────
        pending_fulfillments_qty = max(0.0, total_demand_qty - total_received_qty)
        fulfillment_efficiency = round((total_received_qty / total_demand_qty * 100), 1) if total_demand_qty > 0 else 100.0
        in_transit_qty = sum(d['total_dispatched_qty'] for d in dispatch_tracking if d['status'] == 'in_transit')
        critical_stockouts_count = sum(1 for s in stock_matrix if s['reorder_status'] == 'stockout')

        kpis = {
            'total_demand_qty': total_demand_qty,
            'total_demand_value': total_demand_value,
            'central_on_hand_qty': central_on_hand_qty,
            'central_on_hand_value': central_on_hand_value,
            'in_transit_qty': in_transit_qty,
            'in_transit_count': len(dispatch_tracking),
            'pending_fulfillments_qty': pending_fulfillments_qty,
            'fulfillment_efficiency': fulfillment_efficiency,
            'critical_stockouts_count': critical_stockouts_count,
            'total_custody_receipts': len(custody_ledger),
            'active_room_assets_count': len([a for a in room_assets if a['status'] == 'in_use']),
            'currency_symbol': curr_symbol,
        }

        # ── 10. Chart.js Structured Datasets ─────────────────────────────────────
        charts = self._prepare_chart_datasets(stock_matrix, requisition_pipeline, custody_ledger)

        return {
            'halls': halls,
            'stores': stores,
            'products': products_list,
            'rooms': rooms_list,
            'kpis': kpis,
            'charts': charts,
            'stock_matrix': stock_matrix,
            'requisition_pipeline': requisition_pipeline,
            'dispatch_tracking': dispatch_tracking,
            'custody_ledger': custody_ledger,
            'room_assets': room_assets,
            'filter_metadata': {
                'selected_hall_id': selected_hall_id or 'all',
                'selected_store_id': selected_store_id or 'all',
                'period': period,
                'start_date': str(start_date or ''),
                'end_date': str(end_date or ''),
                'company_name': company.name,
                'curr_symbol': curr_symbol,
            }
        }

    # ── Fast Action RPC Methods ──────────────────────────────────────────────

    @api.model
    def action_create_quick_requisition(self, hall_id, room_id, product_id, quantity, urgency='normal', note=''):
        """Direct 1-Click creation of a Hall Requisition with inventory linking."""
        self._check_supply_admin_access()
        req_user_id = self.env.user.id
        self = self.sudo()
        if not hall_id or not product_id or float(quantity) <= 0:
            raise UserError(_("Please provide a valid Hall, Item, and positive quantity."))

        hall = self.env['dsl.sl'].browse(int(hall_id))
        room = self.env['dsl.room'].browse(int(room_id)) if room_id else False
        prod = self.env['product.product'].browse(int(product_id))

        req_vals = {
            'name': f"Requisition for {prod.name} ({hall.name})",
            'sl_id': hall.id,
            'room_id': room.id if room else False,
            'user_id': req_user_id,
            'requisition_date': fields.Date.today(),
            'note': f"Urgency: {urgency.capitalize()}. Note: {note}" if note else f"Urgency: {urgency.capitalize()}",
            'requisition_line_ids': [(0, 0, {
                'product_id': prod.id,
                'quantity': float(quantity),
                'note': note or '',
            })],
        }
        new_req = self.env['dsl.sl.core.requisition'].create(req_vals)
        return {
            'success': True,
            'requisition_id': new_req.id,
            'code': new_req.code,
            'message': _("Requisition %s raised successfully.") % new_req.code,
        }

    @api.model
    def action_quick_dispatch(self, requisition_id, dispatched_qty=0.0, driver_info="", challan_no="", notes=""):
        """Record outbound dispatch from store to hall, transitioning status to In-Transit."""
        self._check_supply_admin_access()
        self = self.sudo()
        req = self.env['dsl.sl.core.requisition'].browse(int(requisition_id))
        if not req.exists():
            raise UserError(_("Requisition record not found."))

        disp_q = float(dispatched_qty) if dispatched_qty else req.total_requested_qty
        if disp_q <= 0:
            disp_q = sum(req.requisition_line_ids.mapped('quantity'))

        # Update lines
        for line in req.requisition_line_ids:
            line.dispatched_qty = disp_q

        gen_challan = challan_no or f"CHL-{fields.Date.today().strftime('%Y%m')}-{req.id:04d}"
        req.write({
            'supply_status': 'dispatched',
            'dispatch_challan_no': gen_challan,
            'driver_info': driver_info or 'Campus Dispatch Van',
            'dispatch_date': fields.Datetime.now(),
        })

        return {
            'success': True,
            'challan_no': gen_challan,
            'message': _("Dispatched Challan %s. Materials are now IN-TRANSIT to %s.") % (gen_challan, req.sl_id.name or 'Hall'),
        }

    @api.model
    def action_quick_confirm_receipt(self, requisition_id, receiver_name, receiver_id_card, receiver_designation='Hall Supervisor', receiver_phone='', received_qty=0.0, goods_condition='intact', verification_method='signature', notes=""):
        """
        Record custody handover sign-off ("Who Received That").
        Creates a verified GRN Handover Receipt and updates requisition fulfillment.
        """
        self._check_supply_admin_access()
        self = self.sudo()
        if not receiver_name or not receiver_id_card:
            raise UserError(_("Recipient Name and Staff/Student ID Card Number are mandatory for physical custody sign-off."))

        req = self.env['dsl.sl.core.requisition'].browse(int(requisition_id)) if requisition_id else False

        hall_id = req.sl_id.id if (req and req.sl_id) else (self.env['dsl.sl'].search([], limit=1).id or False)
        room_id = req.room_id.id if (req and req.room_id) else False

        recv_q = float(received_qty) if received_qty else (req.total_requested_qty if req else 1.0)

        lines_vals = []
        if req and req.requisition_line_ids:
            for l in req.requisition_line_ids:
                lines_vals.append((0, 0, {
                    'product_id': l.product_id.id,
                    'qty_requested': l.quantity,
                    'qty_dispatched': l.dispatched_qty or l.quantity,
                    'qty_received': recv_q,
                    'condition_note': f"Inspected: {goods_condition.capitalize()}",
                }))
                l.received_qty = recv_q
        else:
            sample_prod = self.env['product.product'].search([], limit=1)
            if sample_prod:
                lines_vals.append((0, 0, {
                    'product_id': sample_prod.id,
                    'qty_requested': recv_q,
                    'qty_dispatched': recv_q,
                    'qty_received': recv_q,
                    'condition_note': f"Direct Receipt: {goods_condition.capitalize()}",
                }))

        custody_vals = {
            'requisition_id': req.id if req else False,
            'hall_id': hall_id,
            'room_id': room_id,
            'receiver_name': receiver_name.strip(),
            'receiver_id_card': receiver_id_card.strip(),
            'receiver_designation': receiver_designation.strip() or 'Hall Staff',
            'receiver_phone': receiver_phone.strip(),
            'handover_date': fields.Datetime.now(),
            'goods_condition': goods_condition,
            'verification_method': verification_method,
            'notes': notes or f"Received by {receiver_name} with {goods_condition} condition verification.",
            'state': 'verified',
            'received_by_user_id': self.env.user.id,
            'line_ids': lines_vals,
        }

        grn = self.env['dsl.sl.supply.chain.custody'].create(custody_vals)

        if req:
            req.write({
                'supply_status': 'delivered',
            })
            if hasattr(req, 'action_complete'):
                try:
                    req.action_complete()
                except Exception:
                    req.state = 'completed'

        return {
            'success': True,
            'grn_name': grn.name,
            'message': _("Custody Handover confirmed. %s signed for %s units.") % (receiver_name, recv_q),
        }

    @api.model
    def action_quick_allocate_asset(self, hall_id, room_id, product_id, quantity=1.0, asset_tag='', student_id=False, notes=''):
        """Allocate received goods to room assets or student occupant."""
        self._check_supply_admin_access()
        self = self.sudo()
        if not hall_id or not room_id or not product_id:
            raise UserError(_("Please specify Hall, Room, and Product."))

        prod = self.env['product.product'].browse(int(product_id))
        hall = self.env['dsl.sl'].browse(int(hall_id))
        room = self.env['dsl.room'].browse(int(room_id))

        tag = asset_tag or f"AST-{hall.code or 'HL'}-{room.name}-{prod.default_code or prod.id:03d}-{fields.Date.today().strftime('%m%d')}"

        asset_vals = {
            'name': tag,
            'hall_id': hall.id,
            'room_id': room.id,
            'product_id': prod.id,
            'quantity': float(quantity) if quantity else 1.0,
            'student_id': int(student_id) if student_id else False,
            'allocation_date': fields.Date.today(),
            'status': 'in_use',
            'condition': 'good',
            'notes': notes or f"Allocated to {room.name}",
        }
        asset = self.env['dsl.sl.supply.chain.room.asset'].create(asset_vals)
        return {
            'success': True,
            'asset_id': asset.id,
            'asset_tag': asset.name,
            'message': _("Asset %s successfully deployed to Room %s.") % (asset.name, room.name),
        }

    @api.model
    def action_quick_retire_asset(self, asset_id, reason="Damaged"):
        """Retire/scrap a damaged room asset."""
        self._check_supply_admin_access()
        self = self.sudo()
        asset = self.env['dsl.sl.supply.chain.room.asset'].browse(int(asset_id))
        if not asset.exists():
            raise UserError(_("Asset not found."))

        asset.write({
            'status': 'scrap',
            'condition': 'poor',
            'notes': f"{asset.notes or ''}\nRetired on {fields.Date.today()}: {reason}".strip(),
        })
        return {
            'success': True,
            'message': _("Asset %s marked as scrap/retired.") % asset.name,
        }

    @api.model
    def action_seed_sample_supply_chain_data(self):
        """
        Populate rich, realistic university residence hall supply chain data
        (Mattresses, LED bulbs, Study Desks, Faucets, Requisitions, Dispatches, and Custody Handover Receipts)
        so Provosts, Store Keepers, and Bursars immediately see full operational figures.
        """
        self._check_supply_admin_access()
        self = self.sudo()
        today = fields.Date.today()
        halls = self.env['dsl.sl'].search([], limit=2)
        if not halls:
            raise UserError(_("No residence halls found to seed data into."))

        rasg = halls[0]
        yksg = halls[1] if len(halls) > 1 else halls[0]

        # 1. Fetch or Create SL Products
        uom_unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False) or self.env['uom.uom'].search([], limit=1)
        sample_items = [
            {'name': 'Orthopedic Single Mattress 4"x6"', 'code': 'FUR-MAT-01', 'price': 4200.0, 'cost': 3500.0},
            {'name': 'Study Table with Bookshelf (Wood)', 'code': 'FUR-DSK-02', 'price': 5800.0, 'cost': 4800.0},
            {'name': 'Ergonomic Student Study Chair', 'code': 'FUR-CHR-03', 'price': 2200.0, 'cost': 1800.0},
            {'name': 'LED Tube Light 20W (Cool White)', 'code': 'ELE-LGT-01', 'price': 380.0, 'cost': 280.0},
            {'name': 'Circuit Breaker 16A Single Pole', 'code': 'ELE-BRK-04', 'price': 450.0, 'cost': 320.0},
            {'name': 'Brass Water Tap / Faucet 1/2"', 'code': 'PLM-FCT-01', 'price': 650.0, 'cost': 490.0},
            {'name': 'Floor Sanitation Liquid 5L Can', 'code': 'CLN-SAN-05', 'price': 750.0, 'cost': 580.0},
        ]

        created_prods = []
        for itm in sample_items:
            prod = self.env['product.product'].search([('default_code', '=', itm['code'])], limit=1)
            if not prod:
                prod = self.env['product.product'].create({
                    'name': itm['name'],
                    'default_code': itm['code'],
                    'list_price': itm['price'],
                    'standard_price': itm['cost'],
                    'type': 'consu',
                    'is_storable': True,
                    'uom_id': uom_unit.id if uom_unit else False,
                    'is_sl_product': True,
                })
            else:
                prod.product_tmpl_id.is_storable = True
                prod.product_tmpl_id.is_sl_product = True
            created_prods.append(prod)

        # 2. Add Stock Quants to WH/Stock
        wh_stock_loc = self.env['stock.location'].search([('complete_name', 'ilike', 'WH/Stock')], limit=1)
        if not wh_stock_loc:
            wh_stock_loc = self.env['stock.location'].search([('usage', '=', 'internal')], limit=1)

        if wh_stock_loc:
            for idx, prod in enumerate(created_prods):
                stock_qty = [45, 20, 35, 120, 60, 40, 50][idx % 7]
                quant = self.env['stock.quant'].search([('product_id', '=', prod.id), ('location_id', '=', wh_stock_loc.id)], limit=1)
                if not quant:
                    self.env['stock.quant']._update_available_quantity(prod, wh_stock_loc, stock_qty)

        # 3. Create Sample Requisitions
        r_rooms = self.env['dsl.room'].search([('sl_id', '=', rasg.id)], limit=3)
        y_rooms = self.env['dsl.room'].search([('sl_id', '=', yksg.id)], limit=3)

        # Requisition 1: Fully Delivered & Handed Over
        req1 = self.env['dsl.sl.core.requisition'].create({
            'name': 'Urgent Room Replacement - RASG 304',
            'sl_id': rasg.id,
            'room_id': r_rooms[0].id if r_rooms else False,
            'requisition_date': today - timedelta(days=4),
            'supply_status': 'delivered',
            'dispatch_challan_no': 'CHL-2026-0041',
            'driver_info': 'Kawsar Ahmed (Van #DM-GA-5421)',
            'requisition_line_ids': [
                (0, 0, {'product_id': created_prods[0].id, 'quantity': 2, 'dispatched_qty': 2, 'received_qty': 2}),
                (0, 0, {'product_id': created_prods[2].id, 'quantity': 2, 'dispatched_qty': 2, 'received_qty': 2}),
            ]
        })

        # Create Custody Receipt for Req 1 ("Who Received That")
        self.env['dsl.sl.supply.chain.custody'].create({
            'name': 'GRN-2026-0084',
            'requisition_id': req1.id,
            'hall_id': rasg.id,
            'room_id': r_rooms[0].id if r_rooms else False,
            'receiver_name': 'Md. Rafiqul Islam',
            'receiver_id_card': 'EMP-8412',
            'receiver_designation': 'Floor Supervisor (3rd Floor)',
            'receiver_phone': '01712-849201',
            'handover_date': fields.Datetime.now() - timedelta(days=3),
            'goods_condition': 'intact',
            'verification_method': 'signature',
            'notes': 'All 2 mattresses and 2 chairs verified without any scratches. Installed in Room 304.',
            'state': 'verified',
            'line_ids': [
                (0, 0, {'product_id': created_prods[0].id, 'qty_requested': 2, 'qty_dispatched': 2, 'qty_received': 2, 'condition_note': 'Brand New Packaging'}),
                (0, 0, {'product_id': created_prods[2].id, 'qty_requested': 2, 'qty_dispatched': 2, 'qty_received': 2, 'condition_note': 'Assembly completed'}),
            ]
        })

        # Deploy as Room Assets
        self.env['dsl.sl.supply.chain.room.asset'].create({
            'name': f"AST-RASG-304-MAT-01",
            'hall_id': rasg.id,
            'room_id': r_rooms[0].id if r_rooms else False,
            'product_id': created_prods[0].id,
            'allocation_date': today - timedelta(days=3),
            'status': 'in_use',
            'condition': 'good',
            'notes': 'Delivered via GRN-2026-0084',
        })

        # Requisition 2: In-Transit (Dispatched)
        self.env['dsl.sl.core.requisition'].create({
            'name': 'Electrical & Lighting Replacements - YKSG-1',
            'sl_id': yksg.id,
            'room_id': y_rooms[0].id if y_rooms else False,
            'requisition_date': today - timedelta(days=1),
            'supply_status': 'dispatched',
            'dispatch_challan_no': 'CHL-2026-0048',
            'driver_info': 'Belal Hossain (Logistics Courier #02)',
            'requisition_line_ids': [
                (0, 0, {'product_id': created_prods[3].id, 'quantity': 25, 'dispatched_qty': 25, 'received_qty': 0}),
                (0, 0, {'product_id': created_prods[4].id, 'quantity': 10, 'dispatched_qty': 10, 'received_qty': 0}),
            ]
        })

        # Requisition 3: New Demand Raised (Pending fulfillment)
        self.env['dsl.sl.core.requisition'].create({
            'name': 'Washroom Plumbing Maintenance - RASG Block B',
            'sl_id': rasg.id,
            'room_id': r_rooms[1].id if len(r_rooms) > 1 else False,
            'requisition_date': today,
            'supply_status': 'demand',
            'requisition_line_ids': [
                (0, 0, {'product_id': created_prods[5].id, 'quantity': 12, 'dispatched_qty': 0, 'received_qty': 0}),
                (0, 0, {'product_id': created_prods[6].id, 'quantity': 6, 'dispatched_qty': 0, 'received_qty': 0}),
            ]
        })

        return {
            'success': True,
            'message': _("Sample supply chain catalog, store stocks, requisitions, and handover custody data successfully populated!"),
        }

    # ── Export Services: XLSX & PDF ──────────────────────────────────────────

    @api.model
    def action_export_supply_chain_xlsx(self, hall_id=False, store_id=False, period='this_month'):
        """
        Exports the entire multi-location supply chain matrix, requisition pipeline,
        and recipient custody ledger into a styled, professional Excel (XLSX) workbook.
        """
        import xlsxwriter

        data = self.get_supply_chain_dashboard_data(hall_id=hall_id, store_id=store_id, period=period)
        kpis = data['kpis']
        stock_matrix = data['stock_matrix']
        req_pipeline = data['requisition_pipeline']
        custody_ledger = data['custody_ledger']
        room_assets = data['room_assets']

        company = self.env.company
        today = fields.Date.today()
        curr_symbol = kpis.get('currency_symbol', '৳')

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        # Styles
        title_fmt = workbook.add_format({'bold': True, 'font_size': 15, 'font_color': '#1e293b'})
        subtitle_fmt = workbook.add_format({'font_size': 9, 'font_color': '#64748b'})
        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#1e293b', 'font_color': '#ffffff', 'align': 'center', 'valign': 'vcenter', 'font_size': 9})
        cell_fmt = workbook.add_format({'font_size': 9, 'valign': 'vcenter'})
        cell_center = workbook.add_format({'font_size': 9, 'align': 'center', 'valign': 'vcenter'})
        num_fmt = workbook.add_format({'font_size': 9, 'align': 'right', 'valign': 'vcenter', 'num_format': '#,##0.00'})
        kpi_title_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#f1f5f9', 'border': 1})
        kpi_val_fmt = workbook.add_format({'bold': True, 'font_size': 12, 'font_color': '#2563eb', 'border': 1, 'align': 'center'})

        # Sheet 1: Executive KPI & Stock Matrix
        ws1 = workbook.add_worksheet('Store Stock Matrix')
        ws1.write(0, 0, f"{company.name} - Smart Living Supply Chain & Inventory Matrix", title_fmt)
        ws1.write(1, 0, f"Generated on: {today.strftime('%d %B %Y')} | Period: {period.upper()} | Currency: {curr_symbol}", subtitle_fmt)

        # KPIs summary row
        ws1.write(3, 0, "Total Demand Qty", kpi_title_fmt)
        ws1.write(3, 1, kpis['total_demand_qty'], kpi_val_fmt)
        ws1.write(3, 2, "Central Stock Value", kpi_title_fmt)
        ws1.write(3, 3, f"{curr_symbol} {kpis['central_on_hand_value']:,.2f}", kpi_val_fmt)
        ws1.write(3, 4, "In-Transit Qty", kpi_title_fmt)
        ws1.write(3, 5, kpis['in_transit_qty'], kpi_val_fmt)
        ws1.write(3, 6, "Fulfillment SLA", kpi_title_fmt)
        ws1.write(3, 7, f"{kpis['fulfillment_efficiency']}%", kpi_val_fmt)

        headers1 = ['SKU / Code', 'Product / Item Name', 'Category', 'Warehouse / Location', 'On Hand Qty', 'Unit', 'Demand Qty', 'Net Free Stock', 'Unit Cost', 'Stock Value', 'Status']
        for c, h in enumerate(headers1):
            ws1.write(5, c, h, header_fmt)

        row = 6
        for item in stock_matrix:
            ws1.write(row, 0, item['sku'], cell_center)
            ws1.write(row, 1, item['product_name'], cell_fmt)
            ws1.write(row, 2, item['category'], cell_fmt)
            ws1.write(row, 3, item['location_name'], cell_fmt)
            ws1.write(row, 4, item['qty_on_hand'], num_fmt)
            ws1.write(row, 5, item['uom'], cell_center)
            ws1.write(row, 6, item['demand_qty'], num_fmt)
            ws1.write(row, 7, item['net_free'], num_fmt)
            ws1.write(row, 8, item['unit_cost'], num_fmt)
            ws1.write(row, 9, item['stock_value'], num_fmt)
            ws1.write(row, 10, item['reorder_status'].upper(), cell_center)
            row += 1

        ws1.set_column(0, 0, 14)
        ws1.set_column(1, 1, 30)
        ws1.set_column(2, 2, 16)
        ws1.set_column(3, 3, 22)
        ws1.set_column(4, 9, 14)
        ws1.set_column(10, 10, 14)

        # Sheet 2: Requisitions Pipeline (Pending vs Received)
        ws2 = workbook.add_worksheet('Requisition Pipeline')
        ws2.write(0, 0, f"{company.name} - Requisition Demand & Fulfillment Pipeline", title_fmt)
        headers2 = ['Requisition Ref', 'Date', 'Hall', 'Room', 'Requested By', 'Items Summary', 'Requested', 'Dispatched', 'Received', 'Pending', 'Status', 'Challan #', 'Recipient']
        for c, h in enumerate(headers2):
            ws2.write(2, c, h, header_fmt)

        row = 3
        for r in req_pipeline:
            ws2.write(row, 0, r['code'], cell_center)
            ws2.write(row, 1, r['date'], cell_center)
            ws2.write(row, 2, r['hall_name'], cell_fmt)
            ws2.write(row, 3, r['room_name'], cell_fmt)
            ws2.write(row, 4, r['requester_name'], cell_fmt)
            ws2.write(row, 5, r['products_summary'], cell_fmt)
            ws2.write(row, 6, r['total_requested'], num_fmt)
            ws2.write(row, 7, r['total_dispatched'], num_fmt)
            ws2.write(row, 8, r['total_received'], num_fmt)
            ws2.write(row, 9, r['total_pending'], num_fmt)
            ws2.write(row, 10, r['supply_status'].upper(), cell_center)
            ws2.write(row, 11, r['challan_no'] or '-', cell_center)
            ws2.write(row, 12, r['latest_receiver'] or '-', cell_fmt)
            row += 1

        ws2.set_column(0, 1, 14)
        ws2.set_column(2, 4, 20)
        ws2.set_column(5, 5, 30)
        ws2.set_column(6, 9, 12)
        ws2.set_column(10, 12, 18)

        # Sheet 3: Custody Handover Ledger ("Who Received That")
        ws3 = workbook.add_worksheet('Handover Custody Ledger')
        ws3.write(0, 0, f"{company.name} - Custody Handover & Verification Ledger ('Who Received That')", title_fmt)
        headers3 = ['GRN #', 'Requisition Ref', 'Destination Hall', 'Room', 'Receiver Full Name', 'Staff / Student ID', 'Designation', 'Phone', 'Handover Timestamp', 'Condition', 'Method', 'Received Qty', 'Verified By']
        for c, h in enumerate(headers3):
            ws3.write(2, c, h, header_fmt)

        row = 3
        for c in custody_ledger:
            ws3.write(row, 0, c['name'], cell_center)
            ws3.write(row, 1, c['requisition_code'], cell_center)
            ws3.write(row, 2, c['hall_name'], cell_fmt)
            ws3.write(row, 3, c['room_name'], cell_fmt)
            ws3.write(row, 4, c['receiver_name'], cell_fmt)
            ws3.write(row, 5, c['receiver_id_card'], cell_center)
            ws3.write(row, 6, c['receiver_designation'], cell_fmt)
            ws3.write(row, 7, c['receiver_phone'], cell_center)
            ws3.write(row, 8, c['handover_date'], cell_center)
            ws3.write(row, 9, c['goods_condition'].upper(), cell_center)
            ws3.write(row, 10, c['verification_method'], cell_center)
            ws3.write(row, 11, c['total_received'], num_fmt)
            ws3.write(row, 12, c['verified_by_user'], cell_fmt)
            row += 1

        ws3.set_column(0, 1, 14)
        ws3.set_column(2, 6, 20)
        ws3.set_column(7, 10, 16)
        ws3.set_column(11, 12, 15)

        # Sheet 4: Room Asset Deployment
        ws4 = workbook.add_worksheet('Room Asset Deployment')
        ws4.write(0, 0, f"{company.name} - Room Asset Allocation & Scrap Registry", title_fmt)
        headers4 = ['Asset Tag', 'Hall', 'Room', 'Item / Product', 'Resident Occupant', 'Qty', 'Serial #', 'Deployment Date', 'Status', 'Condition']
        for c, h in enumerate(headers4):
            ws4.write(2, c, h, header_fmt)

        row = 3
        for a in room_assets:
            ws4.write(row, 0, a['name'], cell_center)
            ws4.write(row, 1, a['hall_name'], cell_fmt)
            ws4.write(row, 2, a['room_name'], cell_fmt)
            ws4.write(row, 3, a['product_name'], cell_fmt)
            ws4.write(row, 4, a['student_name'], cell_fmt)
            ws4.write(row, 5, a['quantity'], num_fmt)
            ws4.write(row, 6, a['serial_number'], cell_center)
            ws4.write(row, 7, a['allocation_date'], cell_center)
            ws4.write(row, 8, a['status'].upper(), cell_center)
            ws4.write(row, 9, a['condition'].upper(), cell_center)
            row += 1

        ws4.set_column(0, 0, 20)
        ws4.set_column(1, 4, 20)
        ws4.set_column(5, 9, 14)

        workbook.close()
        output.seek(0)
        file_content = base64.b64encode(output.read()).decode()

        return {
            'file_content': file_content,
            'file_name': f"Supply_Chain_Operations_{today.strftime('%Y_%m_%d')}.xlsx",
            'file_type': 'xlsx',
        }

    @api.model
    def action_export_supply_chain_pdf(self, hall_id=False, store_id=False, period='this_month'):
        """Triggers or returns base64 PDF representation of supply chain overview."""
        data = self.get_supply_chain_dashboard_data(hall_id=hall_id, store_id=store_id, period=period)
        report_ref = self.env.ref('dsl_sl_supply_chain_dashboard.action_report_supply_chain_overview', raise_if_not_found=False)
        if report_ref:
            # Render via QWeb
            pdf_bin, _ = report_ref._render_qweb_pdf(report_ref.id, res_ids=[self.env.user.id], data={'dashboard_data': data})
            file_content = base64.b64encode(pdf_bin).decode()
            return {
                'file_content': file_content,
                'file_name': f"Supply_Chain_Executive_Brief_{fields.Date.today().strftime('%Y_%m_%d')}.pdf",
                'file_type': 'pdf',
            }
        return {'error': 'Report template not loaded.'}

    # ── Internal Helpers ─────────────────────────────────────────────────────

    def _get_period_date_range(self, period, date_from, date_to, today):
        if period == 'today':
            return today, today
        elif period == 'this_week':
            start = today - timedelta(days=today.weekday())
            end = start + timedelta(days=6)
            return start, end
        elif period == 'this_month':
            start = today.replace(day=1)
            end = today + relativedelta(day=31)
            return start, end
        elif period == 'this_year':
            start = today.replace(month=1, day=1)
            end = today.replace(month=12, day=31)
            return start, end
        elif period == 'custom' and date_from and date_to:
            try:
                s = fields.Date.from_string(date_from)
                e = fields.Date.from_string(date_to)
                return s, e
            except Exception:
                return False, False
        return False, False

    def _prepare_chart_datasets(self, stock_matrix, requisition_pipeline, custody_ledger):
        """Prepare Chart.js JSON structures for high-impact visual representation."""
        # 1. Supply vs Demand by Category
        categories = ['Furniture', 'Electrical', 'Plumbing', 'Cleaning', 'General']
        demand_by_cat = {c: 0 for c in categories}
        stock_by_cat = {c: 0 for c in categories}

        for item in stock_matrix:
            c_name = item['category'] or 'General'
            matched = 'General'
            for c in categories:
                if c.lower() in c_name.lower():
                    matched = c
                    break
            stock_by_cat[matched] += item['qty_on_hand']
            demand_by_cat[matched] += item['demand_qty']

        # 2. Stock Distribution across Locations
        loc_map = {}
        for s in stock_matrix:
            loc = s['location_name'] or 'Store'
            # shorten location name
            short_loc = loc.split('/')[-1] if '/' in loc else loc
            loc_map[short_loc] = loc_map.get(short_loc, 0.0) + s['qty_on_hand']

        if not loc_map:
            loc_map = {'Central Store': 100, 'Hall Sub-Stores': 40, 'In-Transit': 15}

        # 3. Requisition Pipeline Stage Breakdown
        stage_counts = {'Demand Raised': 0, 'In-Transit': 0, 'Delivered & Handed Over': 0, 'Partial': 0}
        for r in requisition_pipeline:
            st = r['supply_status']
            if st == 'demand':
                stage_counts['Demand Raised'] += 1
            elif st == 'dispatched':
                stage_counts['In-Transit'] += 1
            elif st == 'delivered':
                stage_counts['Delivered & Handed Over'] += 1
            elif st == 'partial':
                stage_counts['Partial'] += 1

        return {
            'supply_demand': {
                'labels': categories,
                'demand': [demand_by_cat[c] for c in categories],
                'stock': [stock_by_cat[c] for c in categories],
            },
            'location_distribution': {
                'labels': list(loc_map.keys())[:5],
                'data': list(loc_map.values())[:5],
            },
            'pipeline_status': {
                'labels': list(stage_counts.keys()),
                'data': list(stage_counts.values()),
            }
        }
