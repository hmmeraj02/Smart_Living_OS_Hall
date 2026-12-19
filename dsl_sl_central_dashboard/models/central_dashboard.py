# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
import pytz
from odoo import models, api, fields, _
from odoo.exceptions import AccessError
from odoo.tools.sql import column_exists


class DslSlCentralDashboard(models.AbstractModel):
    _name = 'dsl.sl.central.dashboard'
    _description = 'Executive Central Dashboard Engine'

    def _check_central_admin_access(self):
        if not self.env.user.has_group('dsl_sl_central_dashboard.group_central_dashboard_admin') and not self.env.is_superuser():
            raise AccessError(_("Access Denied: You must have 'Central Admin' rights to access the Central Dashboard."))

    @api.model
    def get_executive_dashboard_data(self, hall_id=False, period='this_month', date_from=False, date_to=False):
        """
        Aggregates high-level metrics, multi-tab operational datasets, trend series,
        and emergency roll-call data for the Executive Central Dashboard.
        """
        self._check_central_admin_access()
        self = self.sudo()
        today = fields.Date.context_today(self)
        now = fields.Datetime.now()

        user_tz_name = self.env.user.tz or self.env.context.get('tz') or 'Asia/Dhaka'
        try:
            user_tz = pytz.timezone(user_tz_name)
        except Exception:
            user_tz = pytz.UTC
        local_today_start = user_tz.localize(datetime.combine(today, datetime.min.time()))
        local_today_end = user_tz.localize(datetime.combine(today, datetime.max.time()))
        today_start_utc = local_today_start.astimezone(pytz.UTC).replace(tzinfo=None)
        today_end_utc = max(
            local_today_end.astimezone(pytz.UTC).replace(tzinfo=None),
            datetime.combine(today, datetime.max.time()),
        )

        # ── 1. Period Normalization ──────────────────────────────────────────
        start_date, end_date = self._get_period_date_range(period, date_from, date_to, today)

        # ── 2. Building / Hall Filter ─────────────────────────────────────────
        all_halls = []
        if 'dsl.sl' in self.env:
            all_halls = self.env['dsl.sl'].search_read(
                [('active', '=', True)],
                ['id', 'name', 'code', 'sl_type'],
                order='name asc'
            )

        selected_hall_id = False
        if hall_id and str(hall_id) != 'all':
            try:
                selected_hall_id = int(hall_id)
            except (ValueError, TypeError):
                selected_hall_id = False

        hall_domain = [('active', '=', True)]
        if selected_hall_id:
            hall_domain.append(('id', '=', selected_hall_id))

        target_halls = self.env['dsl.sl'].search(hall_domain) if 'dsl.sl' in self.env else self.env['dsl.sl']
        target_hall_ids = target_halls.ids if target_halls else []

        # ── 3. Pillar 1: Hall Operations, Real Estate & Pipeline ─────────────
        total_capacity = 0
        total_allocated = 0
        total_approved_beds = 0
        total_available = 0
        occupancy_rate = 0.0

        approved_per_room = {}
        reserved_per_room = {}
        if 'dsl.sl.allocation.request' in self.env:
            active_clause = "AND COALESCE(active, TRUE) = TRUE" if column_exists(self.env.cr, 'dsl_sl_allocation_request', 'active') else ""
            self.env.cr.execute(f"""
                SELECT room_id,
                       SUM(CASE WHEN state = 'provost_approved' THEN 1 ELSE 0 END) AS approved_cnt,
                       SUM(CASE WHEN state IN ('submitted', 'sl_recommended', 'accounts_recommended') THEN 1 ELSE 0 END) AS reserved_cnt
                FROM dsl_sl_allocation_request
                WHERE state IN ('submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved')
                  AND room_id IS NOT NULL
                  {active_clause}
                GROUP BY room_id
            """)
            for rm_id, app_cnt, res_cnt in self.env.cr.fetchall():
                approved_per_room[rm_id] = app_cnt or 0
                reserved_per_room[rm_id] = res_cnt or 0

        rooms_data = []
        if 'dsl.room' in self.env:
            room_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
            rooms_data = self.env['dsl.room'].search_read(
                room_domain,
                ['id', 'sl_id', 'level_id', 'capacity']
            )
            for r in rooms_data:
                r_cap = r.get('capacity') or 0
                r_app = approved_per_room.get(r['id'], 0)
                r_res = reserved_per_room.get(r['id'], 0)
                r_alloc = r_app + r_res
                r['approved'] = r_app
                r['reserved'] = r_res
                r['allocated'] = r_alloc
                r['available'] = max(r_cap - r_alloc, 0)

            total_capacity = sum(r.get('capacity') or 0 for r in rooms_data)
            total_allocated = sum(r['allocated'] for r in rooms_data)
            total_approved_beds = sum(r['approved'] for r in rooms_data)
            total_available = sum(r['available'] for r in rooms_data)
            occupancy_rate = round((total_allocated / total_capacity * 100), 1) if total_capacity > 0 else 0.0

        # Allocations Pipeline & Stages
        alloc_base_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
        alloc_model = self.env['dsl.sl.allocation.request'] if 'dsl.sl.allocation.request' in self.env else False
        alloc_requested = 0
        alloc_submitted = 0
        alloc_sl_rec = 0
        alloc_acc_rec = 0
        alloc_provost_app = 0
        alloc_cancelled = 0
        allocations_list = []

        if alloc_model is not False:
            alloc_requested = alloc_model.search_count(alloc_base_domain + [('state', '=', 'requested')])
            alloc_submitted = alloc_model.search_count(alloc_base_domain + [('state', '=', 'submitted')])
            alloc_sl_rec = alloc_model.search_count(alloc_base_domain + [('state', '=', 'sl_recommended')])
            alloc_acc_rec = alloc_model.search_count(alloc_base_domain + [('state', '=', 'accounts_recommended')])
            alloc_provost_app = alloc_model.search_count(alloc_base_domain + [('state', '=', 'provost_approved')])
            alloc_cancelled = alloc_model.search_count(alloc_base_domain + [('state', 'in', ['cancelled', 'deallocated'])])

            alloc_records = alloc_model.search(alloc_base_domain, order='create_date desc', limit=20)
            for req in alloc_records:
                std = req.student_id
                allocations_list.append({
                    'id': req.id,
                    'name': req.name or f"REQ-{req.id}",
                    'student_name': std.name if std else 'Unknown',
                    'student_id': std.student_id_string if std and hasattr(std, 'student_id_string') else '',
                    'hall_name': req.sl_id.name if req.sl_id else '',
                    'level_name': req.level_id.name if req.level_id else '',
                    'room_name': req.room_id.name if req.room_id else '',
                    'state': req.state,
                    'state_label': dict(req._fields['state'].selection).get(req.state, req.state) if hasattr(req, '_fields') and 'state' in req._fields else req.state,
                    'date': req.create_date.strftime('%d %b %Y') if req.create_date else '',
                })

        pipeline_pending = alloc_requested + alloc_submitted + alloc_sl_rec + alloc_acc_rec

        # Renewals Pipeline
        renew_model = self.env['dsl.sl.allocation.renew'] if 'dsl.sl.allocation.renew' in self.env else False
        renew_requested = 0
        renew_submitted = 0
        renew_sl_rec = 0
        renew_acc_rec = 0
        renew_total_pending = 0
        renewals_list = []
        if renew_model is not False:
            renew_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
            renew_requested = renew_model.search_count(renew_domain + [('state', '=', 'requested')])
            renew_submitted = renew_model.search_count(renew_domain + [('state', '=', 'submitted')])
            renew_sl_rec = renew_model.search_count(renew_domain + [('state', '=', 'sl_recommended')])
            renew_acc_rec = renew_model.search_count(renew_domain + [('state', '=', 'accounts_recommended')])
            renew_total_pending = renew_requested + renew_submitted + renew_sl_rec + renew_acc_rec

            for ren in renew_model.search(renew_domain, order='create_date desc', limit=15):
                std = ren.student_id if hasattr(ren, 'student_id') else False
                renewals_list.append({
                    'id': ren.id,
                    'name': ren.name or f"REN-{ren.id}",
                    'student_name': std.name if std else '',
                    'student_id': std.student_id_string if std and hasattr(std, 'student_id_string') else '',
                    'hall_name': ren.sl_id.name if ren.sl_id else '',
                    'room_name': ren.room_id.name if ren.room_id else '',
                    'state': ren.state,
                    'state_label': dict(ren._fields['state'].selection).get(ren.state, ren.state),
                    'date': ren.create_date.strftime('%d %b %Y') if ren.create_date else '',
                })

        # Cancellations / Clearances Pipeline
        cancel_model = self.env['dsl.sl.allocation.cancel'] if 'dsl.sl.allocation.cancel' in self.env else False
        cancel_requested = 0
        cancel_submitted = 0
        cancel_sl_rec = 0
        cancel_acc_rec = 0
        cancel_provost = 0
        clearance_count = 0
        cancellations_list = []
        if cancel_model is not False:
            cancel_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
            cancel_requested = cancel_model.search_count(cancel_domain + [('state', '=', 'requested')])
            cancel_submitted = cancel_model.search_count(cancel_domain + [('state', '=', 'submitted')])
            cancel_sl_rec = cancel_model.search_count(cancel_domain + [('state', '=', 'sl_recommended')])
            cancel_acc_rec = cancel_model.search_count(cancel_domain + [('state', '=', 'accounts_recommended')])
            cancel_provost = cancel_model.search_count(cancel_domain + [('state', '=', 'provost_approved')])
            clearance_count = cancel_requested + cancel_submitted + cancel_sl_rec + cancel_acc_rec

            for c in cancel_model.search(cancel_domain, order='create_date desc', limit=15):
                std = c.student_id if hasattr(c, 'student_id') else False
                cancellations_list.append({
                    'id': c.id,
                    'name': c.name or f"CAN-{c.id}",
                    'student_name': std.name if std else '',
                    'student_id': std.student_id_string if std and hasattr(std, 'student_id_string') else '',
                    'hall_name': c.sl_id.name if c.sl_id else '',
                    'room_name': c.room_id.name if c.room_id else '',
                    'cancel_date': c.cancel_date.strftime('%d %b %Y') if c.cancel_date else (c.create_date.strftime('%d %b %Y') if c.create_date else ''),
                    'reason': c.cancel_reason_id.name if c.cancel_reason_id else 'Student Request',
                    'state': c.state,
                    'state_label': dict(c._fields['state'].selection).get(c.state, c.state),
                })

        # Room Transfers Pipeline
        transfer_model = self.env['dsl.sl.room.transfer'] if 'dsl.sl.room.transfer' in self.env else False
        trans_draft = 0
        trans_submitted = 0
        trans_approved = 0
        trans_done = 0
        trans_total_pending = 0
        transfers_list = []
        if transfer_model is not False:
            if target_hall_ids:
                if 'old_sl_id' in transfer_model._fields and 'new_sl_id' in transfer_model._fields:
                    trans_domain = [
                        '|', '|',
                        ('old_sl_id', 'in', target_hall_ids),
                        ('new_sl_id', 'in', target_hall_ids),
                        ('allocation_id.sl_id', 'in', target_hall_ids),
                    ]
                else:
                    trans_domain = [('allocation_id.sl_id', 'in', target_hall_ids)]
            else:
                trans_domain = []
            trans_draft = transfer_model.search_count(trans_domain + [('state', '=', 'draft')])
            trans_submitted = transfer_model.search_count(trans_domain + [('state', '=', 'submitted')])
            trans_approved = transfer_model.search_count(trans_domain + [('state', '=', 'approved')])
            trans_done = transfer_model.search_count(trans_domain + [('state', '=', 'done')])
            trans_total_pending = trans_draft + trans_submitted

            for t in transfer_model.search(trans_domain, order='create_date desc', limit=15):
                std = t.student_id if hasattr(t, 'student_id') else False
                transfers_list.append({
                    'id': t.id,
                    'name': t.name or f"TR-{t.id}",
                    'student_name': std.name if std else '',
                    'student_id': std.student_id_string if std and hasattr(std, 'student_id_string') else '',
                    'allocation': t.allocation_id.name if t.allocation_id else '',
                    'state': t.state,
                    'state_label': dict(t._fields['state'].selection).get(t.state, t.state),
                    'date': t.create_date.strftime('%d %b %Y') if t.create_date else '',
                })

        # Floor / Level Inventory Breakdown Matrix
        inventory_grid = []
        levels = self.env['dsl.level'].search([('sl_id', 'in', target_hall_ids)] if target_hall_ids else [], order='sl_id asc, name asc') if 'dsl.level' in self.env else []
        for lvl in levels:
            lvl_rooms = [r for r in rooms_data if r.get('level_id') and r['level_id'][0] == lvl.id]
            lvl_cap = sum(r.get('capacity') or 0 for r in lvl_rooms)
            lvl_occ = sum(r.get('allocated') or 0 for r in lvl_rooms)
            lvl_avail = sum(r.get('available') or 0 for r in lvl_rooms)
            lvl_rate = round((lvl_occ / lvl_cap * 100), 1) if lvl_cap > 0 else 0.0
            inventory_grid.append({
                'level_id': lvl.id,
                'level_name': lvl.name,
                'hall_name': lvl.sl_id.name if lvl.sl_id else 'Main Hall',
                'rooms_count': len(lvl_rooms),
                'capacity': lvl_cap,
                'allocated': lvl_occ,
                'available': lvl_avail,
                'occupancy_rate': lvl_rate,
            })

        # Gender breakdown
        male_halls = target_halls.filtered(lambda h: h.sl_type == 'male') if target_halls else self.env['dsl.sl'] if 'dsl.sl' in self.env else []
        female_halls = target_halls.filtered(lambda h: h.sl_type == 'female') if target_halls else self.env['dsl.sl'] if 'dsl.sl' in self.env else []
        male_allocated = sum(r.get('allocated') or 0 for r in rooms_data if r.get('sl_id') and r['sl_id'][0] in male_halls.ids)
        female_allocated = sum(r.get('allocated') or 0 for r in rooms_data if r.get('sl_id') and r['sl_id'][0] in female_halls.ids)

        # Chart 3: Hall Capacity & Bed Occupancy Breakdown (per Hall)
        chart_hall_labels = []
        chart_hall_occupied = []
        chart_hall_reserved = []
        chart_hall_vacant = []
        chart_hall_available = []
        chart_hall_capacity = []
        for h in target_halls[:10]:
            h_rooms = [r for r in rooms_data if r.get('sl_id') and r['sl_id'][0] == h.id]
            h_cap = sum(r.get('capacity') or 0 for r in h_rooms)
            h_occ = sum(r.get('approved') or 0 for r in h_rooms)
            h_res = sum(r.get('reserved') or 0 for r in h_rooms)
            h_avail = sum(r.get('available') or 0 for r in h_rooms)
            h_vacant = h_avail
            chart_hall_labels.append(h.name)
            chart_hall_occupied.append(h_occ)
            chart_hall_reserved.append(h_res)
            chart_hall_vacant.append(h_vacant)
            chart_hall_available.append(h_avail)
            chart_hall_capacity.append(h_cap)

        # ── 4. Pillar 2: Financial Health & Receivables Command ──────────────
        total_invoiced = 0.0
        total_residual = 0.0
        total_collected = 0.0
        collection_rate = 0.0
        total_overdue = 0.0
        overdue_invoices_count = 0
        aging_0_30 = 0.0
        aging_31_60 = 0.0
        aging_61_90 = 0.0
        aging_90_plus = 0.0
        top_debtors = []
        recent_invoices = []
        fin_month_labels = []
        fin_invoiced_series = []
        fin_collected_series = []
        fin_overdue_series = []

        move_model = self.env['account.move'] if 'account.move' in self.env else False
        move_hall_domain = []
        if target_hall_ids:
            move_hall_domain = [
                '|', '|',
                ('sl_allocation_id.sl_id', 'in', target_hall_ids),
                ('sl_allocation_renew_id.sl_id', 'in', target_hall_ids),
                ('sl_transfer_id.new_sl_id', 'in', target_hall_ids),
            ]
        elif selected_hall_id:
            move_hall_domain = [('id', '=', 0)]

        if move_model is not False:
            inv_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
            ]
            if start_date:
                inv_domain.append(('invoice_date', '>=', start_date))
            if end_date:
                inv_domain.append(('invoice_date', '<=', end_date))

            if selected_hall_id:
                all_period_invoices = move_model.search(inv_domain + move_hall_domain)
            else:
                hall_period_invoices = move_model.search(inv_domain + move_hall_domain) if move_hall_domain else move_model.browse()
                all_period_invoices = hall_period_invoices if hall_period_invoices else move_model.search(inv_domain)

            total_invoiced = sum(all_period_invoices.mapped('amount_total'))
            total_residual = sum(all_period_invoices.mapped('amount_residual'))
            total_collected = max(total_invoiced - total_residual, 0.0)
            collection_rate = round((total_collected / total_invoiced * 100), 1) if total_invoiced > 0 else 0.0

            # Overdue Receivables Aging Analysis
            unpaid_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('amount_residual', '>', 0),
            ]
            if selected_hall_id:
                unpaid_domain += move_hall_domain

            unpaid_invoices_data = move_model.search_read(
                unpaid_domain,
                ['id', 'invoice_date_due', 'invoice_date', 'amount_residual', 'partner_id']
            )

            debtors_dict = {}
            for inv in unpaid_invoices_data:
                due_date = inv.get('invoice_date_due') or inv.get('invoice_date') or today
                res_amt = inv.get('amount_residual') or 0.0
                p = inv.get('partner_id')
                p_id = p[0] if p else False
                p_name = p[1] if p else ''

                total_overdue += res_amt
                overdue_invoices_count += 1
                days = max((today - due_date).days, 0)
                if days <= 30:
                    aging_0_30 += res_amt
                elif days <= 60:
                    aging_31_60 += res_amt
                elif days <= 90:
                    aging_61_90 += res_amt
                else:
                    aging_90_plus += res_amt

                if p_id:
                    if p_id not in debtors_dict:
                        debtors_dict[p_id] = {
                            'partner_id': p_id,
                            'name': p_name,
                            'amount_due': 0.0,
                            'max_days': days,
                        }
                    debtors_dict[p_id]['amount_due'] += res_amt
                    debtors_dict[p_id]['max_days'] = max(debtors_dict[p_id]['max_days'], days)

            top_15_debtors = sorted(debtors_dict.values(), key=lambda d: d['amount_due'], reverse=True)[:15]
            top_pids = [d['partner_id'] for d in top_15_debtors]

            alloc_map = {}
            if top_pids and 'dsl.sl.allocation.request' in self.env:
                allocs = self.env['dsl.sl.allocation.request'].search([
                    ('student_id.partner_id', 'in', top_pids),
                    ('state', '=', 'provost_approved')
                ])
                for a in allocs:
                    pid = a.student_id.partner_id.id if a.student_id and a.student_id.partner_id else False
                    if pid and pid not in alloc_map:
                        alloc_map[pid] = a

            student_map = {}
            if top_pids and 'dsl.student' in self.env:
                students = self.env['dsl.student'].search([('partner_id', 'in', top_pids)])
                for s in students:
                    if s.partner_id and s.partner_id.id not in student_map:
                        student_map[s.partner_id.id] = s

            partners_map = {}
            if top_pids:
                partners = self.env['res.partner'].browse(top_pids)
                partners_map = {p.id: p for p in partners}

            top_debtors = []
            for d in top_15_debtors:
                p = partners_map.get(d['partner_id'])
                alloc = alloc_map.get(d['partner_id'])
                std = student_map.get(d['partner_id']) or (alloc.student_id if alloc and alloc.student_id else False)
                top_debtors.append({
                    'partner_id': d['partner_id'],
                    'name': d['name'],
                    'student_id': (std.student_id_string or std.student_registration_no or '') if std else ((p.email or '') if p else ''),
                    'hall_name': alloc.sl_id.name if alloc and alloc.sl_id else 'Hall Resident',
                    'room_name': alloc.room_id.name if alloc and alloc.room_id else 'Room Assigned',
                    'phone': (std.phone or std.mobile or '') if std and (std.phone or std.mobile) else ((p.phone or p.mobile or '') if p else ''),
                    'email': (std.email or '') if std and std.email else ((p.email or '') if p else ''),
                    'amount_due': d['amount_due'],
                    'max_days': d['max_days'],
                })

            # Recent Invoices List (Latest 15)
            recent_inv_domain = [('move_type', '=', 'out_invoice')]
            if selected_hall_id:
                recent_inv_domain += move_hall_domain
            recent_inv_records = move_model.search(recent_inv_domain, order='invoice_date desc, id desc', limit=15)
            for inv in recent_inv_records:
                recent_invoices.append({
                    'id': inv.id,
                    'name': inv.name or f"INV/{inv.id}",
                    'partner_name': inv.partner_id.name if inv.partner_id else '',
                    'invoice_date': inv.invoice_date.strftime('%d %b %Y') if inv.invoice_date else '',
                    'amount_total': inv.amount_total,
                    'amount_residual': inv.amount_residual,
                    'payment_state': inv.payment_state or 'not_paid',
                    'state': inv.state,
                })

            # Chart 1: Financial Trajectory across last 6 months
            for i in range(5, -1, -1):
                ref_month_date = today - relativedelta(months=i)
                m_start = ref_month_date.replace(day=1)
                m_end = (m_start + relativedelta(months=1)) - timedelta(days=1)
                month_label = m_start.strftime('%b %Y')
                fin_month_labels.append(month_label)

                m_inv_domain = [
                    ('move_type', '=', 'out_invoice'),
                    ('state', '=', 'posted'),
                    ('invoice_date', '>=', m_start),
                    ('invoice_date', '<=', m_end),
                ]
                if selected_hall_id:
                    m_inv_domain += move_hall_domain
                m_invs = move_model.search(m_inv_domain)
                m_inv_tot = sum(m_invs.mapped('amount_total'))
                m_res_tot = sum(m_invs.mapped('amount_residual'))
                m_col_tot = max(m_inv_tot - m_res_tot, 0.0)

                fin_invoiced_series.append(round(m_inv_tot, 2))
                fin_collected_series.append(round(m_col_tot, 2))
                fin_overdue_series.append(round(m_res_tot, 2))
        else:
            for i in range(5, -1, -1):
                ref_month_date = today - relativedelta(months=i)
                fin_month_labels.append(ref_month_date.strftime('%b %Y'))
                fin_invoiced_series.append(0.0)
                fin_collected_series.append(0.0)
                fin_overdue_series.append(0.0)

        # ── 5. Pillar 3: Utility & Energy Management Hub ─────────────────────
        util_bill_model = self.env['dsl.sl.utility.bill'] if 'dsl.sl.utility.bill' in self.env else False
        current_utility_spend = 0.0
        prev_utility_spend = 0.0
        util_trend_labels = []
        util_electricity = []
        util_water = []
        util_gas = []
        util_totals = []
        pending_vendor_bills_count = 0
        utility_bills_list = []
        utility_level_lines = []

        if util_bill_model is not False:
            u_base_domain = [('state', '!=', 'cancel')]
            if target_hall_ids:
                u_base_domain.append(('sl_id', 'in', target_hall_ids))

            all_u_bills = util_bill_model.search(u_base_domain)
            sorted_u_bills = sorted(
                all_u_bills,
                key=lambda b: (b.year or 0, int(b.month) if b.month and str(b.month).isdigit() else 0, b.id),
                reverse=True
            )[:15]

            curr_month_str = str(today.month)
            curr_year = today.year
            ref_util_date = date(curr_year, today.month, 1)
            curr_bills = util_bill_model.search(u_base_domain + [('month', '=', curr_month_str), ('year', '=', curr_year)])

            # Fallback to the latest available billing period if current calendar month bills are not logged yet
            if not curr_bills and sorted_u_bills:
                latest_b_rec = sorted_u_bills[0]
                latest_y = latest_b_rec.year or curr_year
                latest_m = int(latest_b_rec.month) if latest_b_rec.month and str(latest_b_rec.month).isdigit() else today.month
                ref_util_date = date(latest_y, latest_m, 1)
                curr_bills = util_bill_model.search(u_base_domain + [('month', '=', str(latest_m)), ('year', '=', latest_y)])

            prev_date = ref_util_date - relativedelta(months=1)
            prev_bills = util_bill_model.search(u_base_domain + [('month', '=', str(prev_date.month)), ('year', '=', prev_date.year)])

            current_utility_spend = sum(curr_bills.mapped('bill_amount'))
            prev_utility_spend = sum(prev_bills.mapped('bill_amount')) or sum(curr_bills.mapped('previous_bill_amount'))

            pending_bills = util_bill_model.search(u_base_domain + [('state', 'in', ['draft', 'confirmed'])])
            pending_vendor_bills_count = len(pending_bills)

            for b in sorted_u_bills:
                utility_bills_list.append({
                    'id': b.id,
                    'name': b.name or f"UBILL-{b.id}",
                    'hall_name': b.sl_id.name if b.sl_id else '',
                    'month': b.month,
                    'year': b.year,
                    'bill_amount': b.bill_amount,
                    'base_amount': b.base_amount,
                    'bonus_amount': b.bonus_amount,
                    'state': b.state,
                    'state_label': dict(b._fields['state'].selection).get(b.state, b.state),
                })

            if 'dsl.sl.utility.bill.line' in self.env:
                line_domain = [('bill_id.sl_id', 'in', target_hall_ids)] if target_hall_ids else []
                line_records = self.env['dsl.sl.utility.bill.line'].search(line_domain, order='id desc', limit=20)
                for ln in line_records:
                    utility_level_lines.append({
                        'id': ln.id,
                        'bill_name': ln.bill_id.name if ln.bill_id else '',
                        'hall_name': ln.bill_id.sl_id.name if ln.bill_id and ln.bill_id.sl_id else '',
                        'level_name': ln.level_id.name if ln.level_id else 'General Level',
                        'level_bill_amount': ln.level_bill_amount,
                        'previous_level_bill': ln.previous_level_bill,
                        'saving_amount': ln.saving_amount,
                        'saving_percentage': ln.saving_percentage,
                        'is_bonus_eligible': ln.is_bonus_eligible,
                        'bonus_amount': ln.bonus_amount,
                        'bonus_status': ln.bonus_status or 'pending',
                    })

            for i in range(11, -1, -1):
                h_date = ref_util_date - relativedelta(months=i)
                u_m = str(h_date.month)
                u_y = h_date.year
                util_trend_labels.append(h_date.strftime('%b %y'))

                m_b = util_bill_model.search(u_base_domain + [('month', '=', u_m), ('year', '=', u_y)])
                tot_amt = sum(m_b.mapped('bill_amount'))
                base_amt = sum(m_b.mapped('base_amount'))
                sav_amt = sum(max(b.saving_amount, 0.0) for b in m_b)
                util_totals.append(round(tot_amt, 2))
                util_electricity.append(round(tot_amt, 2))
                util_water.append(round(base_amt, 2))
                util_gas.append(round(sav_amt, 2))
        else:
            for i in range(11, -1, -1):
                h_date = today - relativedelta(months=i)
                util_trend_labels.append(h_date.strftime('%b %y'))
                util_electricity.append(0.0)
                util_water.append(0.0)
                util_gas.append(0.0)
                util_totals.append(0.0)

        utility_variance_pct = 0.0
        if prev_utility_spend > 0:
            utility_variance_pct = round(((current_utility_spend - prev_utility_spend) / prev_utility_spend) * 100, 1)

        # ── 6. Pillar 4: Workforce, HR Leave, Payroll & Dining ──────────────
        staff_attendance_rate = 100.0
        staff_present_count = 0
        staff_total_count = 0
        staff_on_leave_today = 0
        pending_staff_leaves_count = 0
        employees_roster = []
        staff_leaves_today_list = []
        pending_staff_leaves_list = []
        dept_leave_counts = {}

        attendance_model = self.env['hr.attendance'] if 'hr.attendance' in self.env else False
        employee_model = self.env['hr.employee'] if 'hr.employee' in self.env else False
        hr_leave_model = self.env['hr.leave'] if 'hr.leave' in self.env else False

        # 6.1 Employee Leave Intelligence (hr.leave)
        on_leave_emp_ids = set()
        emp_leave_map = {}
        if hr_leave_model is not False:
            # Approved leaves covering today
            leaves_today_domain = [
                ('state', '=', 'validate'),
                '|',
                '&', ('request_date_from', '<=', today), ('request_date_to', '>=', today),
                '&', ('date_from', '<=', today_end_utc), ('date_to', '>=', today_start_utc),
            ]
            leaves_today = hr_leave_model.search(leaves_today_domain)
            for lv in leaves_today:
                e_id = lv.employee_id.id
                on_leave_emp_ids.add(e_id)
                emp_leave_map[e_id] = lv.holiday_status_id.name if lv.holiday_status_id else 'Time Off'
                if len(staff_leaves_today_list) < 20:
                    staff_leaves_today_list.append({
                        'id': lv.id,
                        'employee_name': lv.employee_id.name,
                        'job_title': lv.employee_id.job_title or (lv.employee_id.job_id.name if lv.employee_id.job_id else 'Staff'),
                        'department': lv.employee_id.department_id.name if lv.employee_id.department_id else 'Operations',
                        'leave_type': lv.holiday_status_id.name if lv.holiday_status_id else 'Time Off',
                        'duration': f"{lv.number_of_days:g} days" if lv.number_of_days else '1 day',
                        'date_from': lv.request_date_from.strftime('%d %b %Y') if lv.request_date_from else (lv.date_from.strftime('%d %b %Y') if lv.date_from else ''),
                        'date_to': lv.request_date_to.strftime('%d %b %Y') if lv.request_date_to else (lv.date_to.strftime('%d %b %Y') if lv.date_to else ''),
                        'state': lv.state,
                        'state_label': 'Approved',
                    })
            staff_on_leave_today = len(on_leave_emp_ids)

            # Pending leave requests awaiting management approval
            pending_leaves = hr_leave_model.search([('state', 'in', ['confirm', 'validate1'])], order='create_date desc')
            pending_staff_leaves_count = len(pending_leaves)
            for pl in pending_leaves[:25]:
                pending_staff_leaves_list.append({
                    'id': pl.id,
                    'employee_name': pl.employee_id.name,
                    'job_title': pl.employee_id.job_title or (pl.employee_id.job_id.name if pl.employee_id.job_id else 'Staff'),
                    'department': pl.employee_id.department_id.name if pl.employee_id.department_id else 'Operations',
                    'leave_type': pl.holiday_status_id.name if pl.holiday_status_id else 'Time Off',
                    'duration': f"{pl.number_of_days:g} days" if pl.number_of_days else '1 day',
                    'date_from': pl.request_date_from.strftime('%d %b %Y') if pl.request_date_from else '',
                    'date_to': pl.request_date_to.strftime('%d %b %Y') if pl.request_date_to else '',
                    'create_date': pl.create_date.strftime('%d %b %Y') if pl.create_date else '',
                    'state': pl.state,
                    'state_label': 'Waiting 2nd Approval' if pl.state == 'validate1' else 'To Approve',
                    'notes': pl.name or '',
                })

            # Department leave counts for current period
            period_leaves = hr_leave_model.search([
                ('state', '=', 'validate'),
                ('request_date_from', '<=', end_date),
                ('request_date_to', '>=', start_date),
            ])
            for plv in period_leaves:
                dept_name = plv.employee_id.department_id.name if plv.employee_id.department_id else 'Operations'
                dept_leave_counts[dept_name] = dept_leave_counts.get(dept_name, 0) + (plv.number_of_days or 1)

        # 6.2 Active Employees Roster & Attendance
        if employee_model is not False:
            active_emps = employee_model.search([('active', '=', True)], order='name asc')
            staff_total_count = len(active_emps)
            present_emp_ids = set()

            if attendance_model is not False and staff_total_count > 0:
                attendances = attendance_model.search([
                    '|',
                    '&', ('check_in', '>=', today_start_utc), ('check_in', '<=', today_end_utc),
                    '&', ('check_in', '<', today_start_utc), ('check_out', '=', False),
                ])
                present_emp_ids = set(attendances.mapped('employee_id.id'))
                staff_present_count = len(present_emp_ids)

            # Attendance rate: (present / expected active staff), capped at 100%
            active_expected = max(staff_total_count - staff_on_leave_today, 1) if staff_total_count > 0 else 1
            if staff_total_count > 0:
                staff_attendance_rate = min(round((staff_present_count / active_expected) * 100, 1), 100.0)
            else:
                staff_attendance_rate = 100.0

            for emp in active_emps:
                is_p = emp.id in present_emp_ids
                is_lv = emp.id in on_leave_emp_ids
                if is_p:
                    emp_status = 'Present'
                    badge_type = 'success'
                elif is_lv:
                    emp_status = f"On Leave ({emp_leave_map.get(emp.id, 'Time Off')})"
                    badge_type = 'info'
                else:
                    emp_status = 'Off Duty'
                    badge_type = 'secondary'

                employees_roster.append({
                    'id': emp.id,
                    'name': emp.name,
                    'job_title': emp.job_title or (emp.job_id.name if emp.job_id else 'Hall Staff'),
                    'department': emp.department_id.name if emp.department_id else 'Operations',
                    'work_email': emp.work_email or '',
                    'work_phone': emp.work_phone or '',
                    'is_present': is_p,
                    'is_on_leave': is_lv,
                    'leave_type': emp_leave_map.get(emp.id, ''),
                    'status': emp_status,
                    'badge_type': badge_type,
                })

        # 6.3 Pillar 4.2: Staff Payroll & Compensation Operations (hr.payslip, hr.payslip.run)
        monthly_payroll_net = 0.0
        monthly_payroll_gross = 0.0
        monthly_payroll_basic = 0.0
        monthly_payroll_deductions = 0.0
        payroll_batch_name = 'No Active Batch'
        payroll_batch_status = 'N/A'
        payroll_batch_id = False
        payslips_count = 0
        payslips_waiting_count = 0
        payslips_done_count = 0
        recent_payslips_list = []
        payslip_batches_list = []
        dept_payroll_map = {}

        payslip_model = self.env['hr.payslip'] if 'hr.payslip' in self.env else False
        batch_model = self.env['hr.payslip.run'] if 'hr.payslip.run' in self.env else False

        batches = batch_model.browse() if batch_model is not False else False
        if batch_model is not False:
            batches = batch_model.search([], order='date_end desc, id desc', limit=10)
            if batches:
                latest_b = batches[0]
                payroll_batch_id = latest_b.id
                payroll_batch_name = latest_b.name
                payroll_batch_status = 'Closed / Confirmed' if latest_b.state in ['close', 'done'] else 'Draft / In Progress'

            for b in batches:
                payslip_batches_list.append({
                    'id': b.id,
                    'name': b.name,
                    'date_start': b.date_start.strftime('%d %b %Y') if b.date_start else '',
                    'date_end': b.date_end.strftime('%d %b %Y') if b.date_end else '',
                    'state': b.state,
                    'state_label': 'Closed / Paid' if b.state in ['close', 'done'] else 'Draft / Open',
                    'slip_count': len(b.slip_ids),
                })

        if payslip_model is not False:
            # Current period payslips
            ps_domain = [('state', '!=', 'cancel')]
            if start_date:
                ps_domain.append(('date_to', '>=', start_date))
            if end_date:
                ps_domain.append(('date_from', '<=', end_date))
            period_payslips = payslip_model.search(ps_domain, order='date_to desc, id desc')

            # Fallback to the latest batch with payslips or the most recent payslip period if current month is not generated yet
            if not period_payslips:
                batches_with_slips = batches.filtered(lambda b: b.slip_ids.filtered(lambda p: p.state != 'cancel')) if batches else False
                if batches_with_slips:
                    active_b = batches_with_slips[0]
                    period_payslips = active_b.slip_ids.filtered(lambda p: p.state != 'cancel')
                    payroll_batch_id = active_b.id
                    payroll_batch_name = active_b.name
                    payroll_batch_status = 'Closed / Confirmed' if active_b.state in ['close', 'done'] else 'Draft / In Progress'
                else:
                    latest_ps = payslip_model.search([('state', '!=', 'cancel')], order='date_to desc, id desc', limit=1)
                    if latest_ps:
                        if latest_ps.payslip_run_id:
                            active_b = latest_ps.payslip_run_id
                            period_payslips = active_b.slip_ids.filtered(lambda p: p.state != 'cancel')
                            payroll_batch_id = active_b.id
                            payroll_batch_name = active_b.name
                            payroll_batch_status = 'Closed / Confirmed' if active_b.state in ['close', 'done'] else 'Draft / In Progress'
                        elif latest_ps.date_from:
                            m_start = latest_ps.date_from.replace(day=1)
                            m_end = m_start + relativedelta(months=1, days=-1)
                            period_payslips = payslip_model.search([
                                ('date_from', '<=', m_end),
                                ('date_to', '>=', m_start),
                                ('state', '!=', 'cancel'),
                            ], order='date_to desc, id desc')

            payslips_count = len(period_payslips)
            payslips_waiting_count = len(period_payslips.filtered(lambda p: p.state not in ['done', 'close', 'cancel']))
            payslips_done_count = len(period_payslips.filtered(lambda p: p.state in ['done', 'close']))

            for ps in period_payslips:
                emp_dept = ps.employee_id.department_id.name if ps.employee_id.department_id else 'Operations'
                ps_net = 0.0
                ps_gross = 0.0
                ps_basic = 0.0
                ps_ded = 0.0

                if ps.line_ids:
                    for line in ps.line_ids:
                        code = (line.code or '').upper()
                        cat_code = (line.category_id.code or '').upper() if hasattr(line, 'category_id') and line.category_id else ''
                        if code == 'NET' or cat_code == 'NET':
                            ps_net += line.total
                        elif code == 'GROSS' or cat_code == 'GROSS':
                            ps_gross += line.total
                        elif code in ['BASIC', 'BP'] or cat_code == 'BASIC':
                            ps_basic += line.total
                        elif code in ['DED', 'DEDUCTION'] or cat_code in ['DED', 'DEDUCTION']:
                            ps_ded += abs(line.total)

                if ps_net == 0.0:
                    contract = ps.contract_id if hasattr(ps, 'contract_id') and ps.contract_id else (
                        ps.employee_id.contract_id if hasattr(ps.employee_id, 'contract_id') and ps.employee_id.contract_id else False
                    )
                    if contract and contract.wage:
                        if ps_basic == 0.0:
                            ps_basic = contract.wage or 0.0
                        if ps_gross == 0.0:
                            allowances = sum(
                                getattr(contract, f, 0.0) or 0.0
                                for f in ('hra', 'travel_allowance', 'da', 'meal_allowance', 'medical_allowance', 'other_allowance')
                            )
                            ps_gross = ps_basic + allowances
                        ps_net = max(ps_gross - ps_ded, 0.0) or ps_basic

                monthly_payroll_net += ps_net
                monthly_payroll_gross += ps_gross
                monthly_payroll_basic += ps_basic
                monthly_payroll_deductions += ps_ded

                dept_payroll_map[emp_dept] = dept_payroll_map.get(emp_dept, 0.0) + ps_net

                if len(recent_payslips_list) < 25:
                    recent_payslips_list.append({
                        'id': ps.id,
                        'number': ps.number or f"SLIP-{ps.id}",
                        'employee_name': ps.employee_id.name,
                        'job_title': ps.employee_id.job_title or (ps.employee_id.job_id.name if ps.employee_id.job_id else 'Staff'),
                        'department': emp_dept,
                        'period': ps.date_from.strftime('%b %Y') if ps.date_from else '',
                        'basic': round(ps_basic, 2),
                        'gross': round(ps_gross, 2),
                        'net': round(ps_net, 2),
                        'deductions': round(ps_ded, 2),
                        'state': ps.state,
                        'state_label': dict(ps._fields['state'].selection).get(ps.state, ps.state) if hasattr(ps, '_fields') and 'state' in ps._fields else ps.state,
                    })

            # Fallback to active employee contracts if no payslips have been generated yet
            if not period_payslips and 'hr.contract' in self.env:
                active_contracts = self.env['hr.contract'].sudo().search([
                    ('state', 'in', ['open', 'draft']),
                    ('wage', '>', 0),
                ])
                if active_contracts:
                    payslips_count = len(active_contracts)
                    for c in active_contracts:
                        emp_dept = c.employee_id.department_id.name if c.employee_id and c.employee_id.department_id else (
                            c.department_id.name if hasattr(c, 'department_id') and c.department_id else 'Operations'
                        )
                        c_basic = c.wage or 0.0
                        c_allow = sum(
                            getattr(c, f, 0.0) or 0.0
                            for f in ('hra', 'travel_allowance', 'da', 'meal_allowance', 'medical_allowance', 'other_allowance')
                        )
                        c_gross = c_basic + c_allow
                        c_ded = sum(
                            getattr(c, f, 0.0) or 0.0
                            for f in ('cpl', 'adv', 'tax', 'gl', 'clpb', 'tranf', 'studio_apartment_rent')
                        )
                        c_net = max(c_gross - c_ded, 0.0) or c_basic
                        monthly_payroll_basic += c_basic
                        monthly_payroll_gross += c_gross
                        monthly_payroll_deductions += c_ded
                        monthly_payroll_net += c_net
                        dept_payroll_map[emp_dept] = dept_payroll_map.get(emp_dept, 0.0) + c_net

        # Payroll department chart data
        dept_payroll_labels = list(dept_payroll_map.keys()) or ['Operations']
        dept_payroll_data = [round(dept_payroll_map[k], 2) for k in dept_payroll_labels] if dept_payroll_map else [0.0]

        # Leave department chart data
        dept_leave_labels = list(dept_leave_counts.keys()) or ['Operations']
        dept_leave_data = [round(dept_leave_counts[k], 1) for k in dept_leave_labels] if dept_leave_counts else [0.0]

        # 6.4 Pillar 4.3: Dining Operations (dsl.sl.dining.*)
        dining_active_registrations_count = 0
        dining_pending_registrations_count = 0
        dining_meals_off_today_count = 0
        dining_guest_meals_today_count = 0
        dining_guest_meals_today_amount = 0.0
        dining_sessions_list = []
        recent_meal_off_list = []
        recent_guest_meals_list = []

        dining_reg_model = self.env['dsl.sl.dining.registration'] if 'dsl.sl.dining.registration' in self.env else False
        meal_off_model = self.env['dsl.sl.dining.meal.off'] if 'dsl.sl.dining.meal.off' in self.env else False
        guest_meal_model = self.env['dsl.sl.dining.guest.meal'] if 'dsl.sl.dining.guest.meal' in self.env else False
        session_model = self.env['dsl.sl.dining.session'] if 'dsl.sl.dining.session' in self.env else False

        dining_hall_domain = [('building_id', '=', selected_hall_id)] if selected_hall_id else []
        meal_hall_domain = [
            '|',
            ('application_id.building_id', '=', selected_hall_id),
            ('session_id.building_id', '=', selected_hall_id),
        ] if selected_hall_id else []

        if dining_reg_model is not False:
            dining_active_registrations_count = dining_reg_model.search_count(dining_hall_domain + [('state', 'in', ['approve', 'register'])])
            dining_pending_registrations_count = dining_reg_model.search_count(dining_hall_domain + [('state', 'in', ['draft', 'submit', 'recommend'])])

        if meal_off_model is not False:
            dining_meals_off_today_count = meal_off_model.search_count(meal_hall_domain + [
                ('date', '=', today),
                ('state', 'in', ['submit', 'approve']),
            ])
            for mo in meal_off_model.search(meal_hall_domain, order='date desc', limit=15):
                recent_meal_off_list.append({
                    'id': mo.id,
                    'name': mo.name or f"MO-{mo.id}",
                    'user_name': mo.user_id.name if mo.user_id else '',
                    'date': mo.date.strftime('%d %b %Y') if mo.date else '',
                    'session_name': mo.session_id.name if mo.session_id else 'All Sessions',
                    'state': mo.state,
                    'state_label': dict(mo._fields['state'].selection).get(mo.state, mo.state) if hasattr(mo, '_fields') and 'state' in mo._fields else mo.state,
                })

        if guest_meal_model is not False:
            today_guest_meals = guest_meal_model.search(meal_hall_domain + [
                ('date', '=', today),
                ('state', 'in', ['submit', 'approve']),
            ])
            dining_guest_meals_today_count = sum(today_guest_meals.mapped('no_of_guest'))
            for gm in guest_meal_model.search(meal_hall_domain, order='date desc', limit=15):
                recent_guest_meals_list.append({
                    'id': gm.id,
                    'name': gm.name or f"GM-{gm.id}",
                    'user_name': gm.user_id.name if gm.user_id else '',
                    'date': gm.date.strftime('%d %b %Y') if gm.date else '',
                    'session_name': gm.session_id.name if gm.session_id else '',
                    'no_of_guest': gm.no_of_guest,
                    'state': gm.state,
                    'state_label': dict(gm._fields['state'].selection).get(gm.state, gm.state) if hasattr(gm, '_fields') and 'state' in gm._fields else gm.state,
                })

        if session_model is not False:
            for ses in session_model.search([('active', '=', True)] + dining_hall_domain, order='id asc'):
                dining_sessions_list.append({
                    'id': ses.id,
                    'name': ses.name,
                    'time_details': ses.time_details or '',
                    'capacity': ses.capacity,
                    'registered_count': ses.registered_count,
                    'is_full': ses.is_full,
                })

        # 6.5 Net Operational Cash Flow (Inflow vs Outflow)
        total_operational_inflow = total_collected
        total_operational_outflow = monthly_payroll_net + current_utility_spend
        net_operating_balance = total_operational_inflow - total_operational_outflow
        operating_margin_pct = round((net_operating_balance / total_operational_inflow * 100), 1) if total_operational_inflow > 0 else 0.0

        # Maintenance Requisitions
        req_model = self.env['dsl.sl.core.requisition'] if 'dsl.sl.core.requisition' in self.env else False
        open_requisitions_count = 0
        requisitions_list = []
        sla_labels = ['Plumbing', 'Electrical', 'HVAC / Fans', 'Wi-Fi & Network', 'Carpentry & Bed']
        sla_hours = [0.0, 0.0, 0.0, 0.0, 0.0]

        if req_model is not False:
            req_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
            open_requisitions_count = req_model.search_count(req_domain + [('state', 'in', ['new', 'in_progress', 'pending'])])

            for r in req_model.search(req_domain, order='create_date desc', limit=15):
                requisitions_list.append({
                    'id': r.id,
                    'name': r.name or f"REQ-{r.id}",
                    'hall_name': r.sl_id.name if hasattr(r, 'sl_id') and r.sl_id else '',
                    'room_name': r.room_id.name if hasattr(r, 'room_id') and r.room_id else '',
                    'date': r.create_date.strftime('%d %b %Y') if r.create_date else '',
                    'state': r.state,
                    'state_label': dict(r._fields['state'].selection).get(r.state, r.state) if hasattr(r, '_fields') and 'state' in r._fields else r.state,
                })

        # ── 7. Pillar 5: Student Safety, Presence & Roll-Call ────────────────
        leave_model = self.env['dsl.sl.leave.status'] if 'dsl.sl.leave.status' in self.env else False
        students_on_leave_count = 0
        overdue_returns_count = 0
        active_leaves_list = []
        away_partner_ids = set()
        away_student_ids = set()

        if leave_model is not False:
            leave_domain = [('state', 'in', ['approved', 'departed'])]
            all_active_leaves = leave_model.search(leave_domain, order='departure_date desc')

            leave_std_ids = [l.student_id.id for l in all_active_leaves if hasattr(l, 'student_id') and l.student_id]
            leave_pids = [l.partner_id.id for l in all_active_leaves if l.partner_id]

            leave_stds_by_pid = {}
            if leave_pids and 'dsl.student' in self.env:
                for s in self.env['dsl.student'].search([('partner_id', 'in', leave_pids)]):
                    if s.partner_id and s.partner_id.id not in leave_stds_by_pid:
                        leave_stds_by_pid[s.partner_id.id] = s

            leave_allocs_by_std = {}
            leave_allocs_by_pid = {}
            if (leave_std_ids or leave_pids) and alloc_model is not False:
                alloc_dom = [('state', '=', 'provost_approved')]
                if leave_std_ids and leave_pids:
                    alloc_dom += ['|', ('student_id', 'in', leave_std_ids), ('student_id.partner_id', 'in', leave_pids)]
                elif leave_std_ids:
                    alloc_dom += [('student_id', 'in', leave_std_ids)]
                else:
                    alloc_dom += [('student_id.partner_id', 'in', leave_pids)]
                for a in alloc_model.search(alloc_dom):
                    if a.student_id:
                        if a.student_id.id not in leave_allocs_by_std:
                            leave_allocs_by_std[a.student_id.id] = a
                        if a.student_id.partner_id and a.student_id.partner_id.id not in leave_allocs_by_pid:
                            leave_allocs_by_pid[a.student_id.partner_id.id] = a

            for l in all_active_leaves:
                p = l.partner_id
                std = (l.student_id if hasattr(l, 'student_id') and l.student_id else (leave_stds_by_pid.get(p.id) if p else False))
                alloc = (leave_allocs_by_std.get(std.id) if std else False) or (leave_allocs_by_pid.get(p.id) if p else False)

                l_hall_id = l.sl_id.id if hasattr(l, 'sl_id') and l.sl_id else (alloc.sl_id.id if alloc and alloc.sl_id else False)
                if selected_hall_id and l_hall_id != selected_hall_id:
                    continue

                students_on_leave_count += 1
                if p:
                    away_partner_ids.add(p.id)
                if std:
                    away_student_ids.add(std.id)

                is_overdue = False
                overdue_days = 0
                if l.arrival_date and l.arrival_date < today:
                    is_overdue = True
                    overdue_days = (today - l.arrival_date).days
                    overdue_returns_count += 1

                hall_name = l.sl_id.name if hasattr(l, 'sl_id') and l.sl_id else (alloc.sl_id.name if alloc and alloc.sl_id else 'Hall Resident')
                room_name = l.room_id.name if hasattr(l, 'room_id') and l.room_id else (alloc.room_id.name if alloc and alloc.room_id else 'Room')

                active_leaves_list.append({
                    'id': l.id,
                    'name': l.name or f"LV-{l.id}",
                    'student_name': std.name if std else (p.name if p else 'Student'),
                    'student_id': (std.student_id_string or '') if std and hasattr(std, 'student_id_string') and std.student_id_string else (p.email if p and p.email else ''),
                    'hall_name': hall_name,
                    'room_name': room_name,
                    'destination': l.destination or 'Hometown',
                    'departure_date': l.departure_date.strftime('%d %b %Y') if l.departure_date else '',
                    'arrival_date': l.arrival_date.strftime('%d %b %Y') if l.arrival_date else '',
                    'emergency_contact': l.emergency_contact or (std.phone or std.mobile if std else (p.phone or p.mobile if p else '')) or '',
                    'state': l.state,
                    'state_label': dict(l._fields['state'].selection).get(l.state, l.state),
                    'is_overdue': is_overdue,
                    'overdue_days': overdue_days,
                })

        resident_base_count = alloc_provost_app if alloc_model is not False else total_approved_beds
        students_in_hall_count = max(resident_base_count - students_on_leave_count, 0)

        roll_call_list = []
        if alloc_model is not False:
            rc_fields = ['id', 'student_id', 'sl_id', 'level_id', 'room_id']
            has_bed_field = 'bed_id' in alloc_model._fields
            if has_bed_field:
                rc_fields.append('bed_id')

            alloc_rows = alloc_model.search_read(
                alloc_base_domain + [('state', '=', 'provost_approved')],
                rc_fields,
                order='sl_id asc, level_id asc, room_id asc'
            )
            rc_std_ids = list({r['student_id'][0] for r in alloc_rows if r.get('student_id')})
            rc_students_map = {}
            if rc_std_ids and 'dsl.student' in self.env:
                std_model = self.env['dsl.student']
                std_read_fields = [
                    f for f in ('id', 'name', 'student_id_string', 'phone', 'mobile', 'partner_id')
                    if f in std_model._fields
                ]
                for s_row in std_model.search_read(
                    [('id', 'in', rc_std_ids)],
                    std_read_fields
                ):
                    rc_students_map[s_row['id']] = s_row

            for ra in alloc_rows:
                std_tuple = ra.get('student_id')
                std_id = std_tuple[0] if std_tuple else False
                std_info = rc_students_map.get(std_id, {}) if std_id else {}
                p_tuple = std_info.get('partner_id')
                p_id = p_tuple[0] if p_tuple else False

                is_in_hall = (p_id not in away_partner_ids) and (std_id not in away_student_ids)
                room_label = ra['room_id'][1] if ra.get('room_id') else ''
                bed_label = (ra['bed_id'][1] if has_bed_field and ra.get('bed_id') else room_label) or 'Seat'

                roll_call_list.append({
                    'id': ra['id'],
                    'student_name': std_info.get('name') or (std_tuple[1] if std_tuple else 'Unknown'),
                    'student_id': std_info.get('student_id_string') or '',
                    'hall_name': ra['sl_id'][1] if ra.get('sl_id') else '',
                    'level_name': ra['level_id'][1] if ra.get('level_id') else '',
                    'room_name': room_label,
                    'bed_name': bed_label,
                    'phone': std_info.get('phone') or std_info.get('mobile') or '',
                    'status': 'Present in Hall' if is_in_hall else 'Away on Leave',
                    'is_present': is_in_hall,
                })

        # Student Complaints / Grievances & Real SLA Resolution Time
        complain_model = self.env['dsl.sl.core.complain'] if 'dsl.sl.core.complain' in self.env else False
        open_complaints_count = 0
        critical_complaints_count = 0
        complaints_list = []

        if complain_model is not False:
            cmp_domain = [('sl_id', 'in', target_hall_ids)] if target_hall_ids else []
            open_complaints_count = complain_model.search_count(cmp_domain + [('state', 'in', ['new', 'in_progress', 'pending'])])
            forty_eight_hours_ago = now - timedelta(hours=48)
            critical_complaints_count = complain_model.search_count(cmp_domain + [
                ('state', 'in', ['new', 'in_progress']),
                ('create_date', '<=', forty_eight_hours_ago),
            ])

            for cmp in complain_model.search(cmp_domain, order='create_date desc', limit=15):
                alloc = cmp.allocation_id if hasattr(cmp, 'allocation_id') and cmp.allocation_id else False
                std = (cmp.student_id if hasattr(cmp, 'student_id') and cmp.student_id else (alloc.student_id if alloc and alloc.student_id else False))
                student_name = std.name if std else (cmp.user_id.name if hasattr(cmp, 'user_id') and cmp.user_id else 'Student')
                hall_name = cmp.sl_id.name if hasattr(cmp, 'sl_id') and cmp.sl_id else (alloc.sl_id.name if alloc and alloc.sl_id else '')
                room_name = cmp.room_id.name if hasattr(cmp, 'room_id') and cmp.room_id else (alloc.room_id.name if alloc and alloc.room_id else '')

                complaints_list.append({
                    'id': cmp.id,
                    'code': cmp.code or f"CMP-{cmp.id}",
                    'title': cmp.name,
                    'student_name': student_name,
                    'hall_name': hall_name,
                    'room_name': room_name,
                    'category': cmp.complain_category_id.name if cmp.complain_category_id else 'Facility Maintenance',
                    'date': cmp.complain_date.strftime('%d %b %Y') if cmp.complain_date else (cmp.create_date.strftime('%d %b %Y') if cmp.create_date else ''),
                    'state': cmp.state,
                    'state_label': dict(cmp._fields['state'].selection).get(cmp.state, cmp.state),
                })

            # Compute category-wise SLA resolution hours from complaints
            cat_hours_map = {}
            all_cmps = complain_model.search(cmp_domain, limit=200)
            for cmp in all_cmps:
                cat_name = cmp.complain_category_id.name if cmp.complain_category_id else 'General Maintenance'
                start_raw = cmp.create_date or cmp.complain_date
                end_raw = (cmp.write_date if cmp.state in ('completed', 'solved') else False) or cmp.response_date
                if start_raw and end_raw:
                    start_dt = start_raw if isinstance(start_raw, datetime) else datetime.combine(start_raw, datetime.min.time())
                    end_dt = end_raw if isinstance(end_raw, datetime) else datetime.combine(end_raw, datetime.max.time())
                    if end_dt >= start_dt:
                        hrs = (end_dt - start_dt).total_seconds() / 3600.0
                        cat_hours_map.setdefault(cat_name, []).append(hrs)
            if cat_hours_map:
                sla_labels = list(cat_hours_map.keys())[:6]
                sla_hours = [round(sum(cat_hours_map[k]) / len(cat_hours_map[k]), 1) for k in sla_labels]
            elif 'dsl.sl.core.complain.category' in self.env:
                cats = self.env['dsl.sl.core.complain.category'].search([], limit=5)
                if cats:
                    sla_labels = [c.name for c in cats]
                    sla_hours = [0.0 for _ in sla_labels]

        # Chart 6: 7-Day In-Hall Presence Trend (Real Leave Overlap History)
        presence_labels = []
        presence_in_hall_series = []
        presence_on_leave_series = []

        hist_leaves = []
        if leave_model is not False:
            hist_domain = [
                ('state', 'in', ['approved', 'departed', 'returned']),
                '|',
                ('departure_date', '=', False),
                ('departure_date', '<=', today),
            ]
            if selected_hall_id and 'sl_id' in leave_model._fields:
                hist_domain.append(('sl_id', '=', selected_hall_id))
            hist_leaves = leave_model.search(hist_domain)

        for d in range(6, -1, -1):
            ref_day = today - timedelta(days=d)
            presence_labels.append(ref_day.strftime('%a (%d %b)'))
            if d == 0:
                day_leaves = students_on_leave_count
            else:
                day_leaves = 0
                for hl in hist_leaves:
                    raw_dep = getattr(hl, 'actual_departure_date', False) or hl.departure_date
                    dep_d = raw_dep.date() if isinstance(raw_dep, datetime) else raw_dep
                    raw_ret = getattr(hl, 'actual_return_date', False)
                    if raw_ret:
                        ret_d = raw_ret.date() if isinstance(raw_ret, datetime) else raw_ret
                    elif hl.state in ('approved', 'departed') and (not hl.arrival_date or hl.arrival_date < today):
                        ret_d = today
                    else:
                        ret_d = hl.arrival_date.date() if isinstance(hl.arrival_date, datetime) else hl.arrival_date
                    if (not dep_d or dep_d <= ref_day) and (not ret_d or ret_d >= ref_day):
                        day_leaves += 1
            day_present = max(resident_base_count - day_leaves, 0)
            presence_in_hall_series.append(day_present)
            presence_on_leave_series.append(day_leaves)

        # ── 8. Pillar 6: Executive Action Ticker ──────────────────────────────
        action_alerts = []

        if alloc_acc_rec > 0:
            prov_domain = [('state', '=', 'accounts_recommended')]
            if selected_hall_id:
                prov_domain.append(('sl_id', '=', selected_hall_id))
            action_alerts.append({
                'id': 'provost_approvals',
                'severity': 'danger' if alloc_acc_rec > 10 else 'warning',
                'icon': 'fa-hourglass-half',
                'title': f'{alloc_acc_rec} Allocations Awaiting Provost Final Approval',
                'subtitle': 'Verified by SL and Accounts team, pending seat confirmation.',
                'action_model': 'dsl.sl.allocation.request',
                'action_domain': prov_domain,
                'action_label': 'Review Allocations',
            })

        if total_overdue > 0:
            overdue_alert_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('amount_residual', '>', 0),
            ]
            if selected_hall_id:
                overdue_alert_domain += move_hall_domain
            action_alerts.append({
                'id': 'overdue_rent',
                'severity': 'danger' if total_overdue > 200000 else 'warning',
                'icon': 'fa-money',
                'title': f'৳ {total_overdue:,.0f} Total Overdue Room Rent ({overdue_invoices_count} Invoices)',
                'subtitle': 'Outstanding dues exceeding deadline. Action required prior to semester exam clearance.',
                'action_model': 'account.move',
                'action_domain': overdue_alert_domain,
                'action_label': 'View Overdue Invoices',
            })

        # Anomaly Alert: Floor-Level or University Utility Spike
        spike_line = False
        if 'dsl.sl.utility.bill.line' in self.env:
            spike_domain = [('bonus_status', '=', 'increased')]
            if target_hall_ids:
                spike_domain.append(('bill_id.sl_id', 'in', target_hall_ids))
            spike_lines = self.env['dsl.sl.utility.bill.line'].search(
                spike_domain, order='saving_percentage asc', limit=1
            )
            if spike_lines:
                spike_line = spike_lines[0]

        if spike_line:
            pct_spike = abs(round(spike_line.saving_percentage, 1))
            hall_name = spike_line.bill_id.sl_id.name if spike_line.bill_id and spike_line.bill_id.sl_id else 'Hall'
            level_name = spike_line.level_id.name if spike_line.level_id else 'Floor'
            action_alerts.append({
                'id': 'utility_spike',
                'severity': 'danger' if pct_spike > 25 else 'warning',
                'icon': 'fa-bolt',
                'title': f'{hall_name}, {level_name}: Electricity consumption +{pct_spike}% above normal',
                'subtitle': f'Bill increased by ৳ {abs(spike_line.saving_amount):,.0f} compared to previous baseline. Energy audit recommended.',
                'action_model': 'dsl.sl.utility.bill',
                'action_domain': [('id', '=', spike_line.bill_id.id)] if spike_line.bill_id else [],
                'action_label': 'View Floor Meter',
            })
        elif utility_variance_pct > 15:
            action_alerts.append({
                'id': 'utility_spike',
                'severity': 'warning',
                'icon': 'fa-bolt',
                'title': f'Utility Bills Rose by +{utility_variance_pct}% vs Previous Month',
                'subtitle': f'Current monthly bill (৳ {current_utility_spend:,.0f}) exceeds previous month baseline (৳ {prev_utility_spend:,.0f}).',
                'action_model': 'dsl.sl.utility.bill',
                'action_domain': [('sl_id', '=', selected_hall_id)] if selected_hall_id else [],
                'action_label': 'View Utility Bills',
            })

        if critical_complaints_count > 0:
            crit_cmp_domain = [('state', 'in', ['new', 'in_progress'])]
            if selected_hall_id:
                crit_cmp_domain.append(('sl_id', '=', selected_hall_id))
            action_alerts.append({
                'id': 'critical_complaints',
                'severity': 'danger',
                'icon': 'fa-exclamation-triangle',
                'title': f'{critical_complaints_count} Urgent Student Complaints Pending > 48 Hours',
                'subtitle': 'Facility or maintenance issues not fixed within 6-hour target time.',
                'action_model': 'dsl.sl.core.complain',
                'action_domain': crit_cmp_domain,
                'action_label': 'View Urgent Complaints',
            })

        if overdue_returns_count > 0:
            overdue_lv_domain = [('state', 'in', ['approved', 'departed']), ('arrival_date', '<', str(today))]
            if selected_hall_id:
                overdue_lv_domain.append(('sl_id', '=', selected_hall_id))
            action_alerts.append({
                'id': 'overdue_leave',
                'severity': 'warning',
                'icon': 'fa-plane',
                'title': f'{overdue_returns_count} Students Overdue Return from Leave',
                'subtitle': 'Approved return date passed without check-in confirmation at hall gate.',
                'action_model': 'dsl.sl.leave.status',
                'action_domain': overdue_lv_domain,
                'action_label': 'View Leave Status',
            })

        if pending_vendor_bills_count > 0:
            vb_domain = [('state', 'in', ['draft', 'confirmed'])]
            if selected_hall_id:
                vb_domain.append(('sl_id', '=', selected_hall_id))
            action_alerts.append({
                'id': 'vendor_bills',
                'severity': 'info',
                'icon': 'fa-bolt',
                'title': f'{pending_vendor_bills_count} Utility Vendor Bills Waiting for Payment',
                'subtitle': 'Electricity or water bills ready for finance payment.',
                'action_model': 'dsl.sl.utility.bill',
                'action_domain': vb_domain,
                'action_label': 'View Utility Bills',
            })

        # HR & Payroll Alerts
        if pending_staff_leaves_count > 0:
            action_alerts.append({
                'id': 'pending_staff_leaves',
                'severity': 'danger' if pending_staff_leaves_count > 5 else 'warning',
                'icon': 'fa-calendar-times-o',
                'title': f'{pending_staff_leaves_count} Staff Leave Requests Waiting for Approval',
                'subtitle': 'Hall staff waiting for leave approval.',
                'action_model': 'hr.leave',
                'action_domain': [('state', 'in', ['confirm', 'validate1'])],
                'action_label': 'Review Staff Leaves',
            })

        if batch_model is not False:
            draft_batches = batch_model.search([('state', '=', 'draft')], limit=1)
            if draft_batches:
                db = draft_batches[0]
                action_alerts.append({
                    'id': 'payroll_batch_draft',
                    'severity': 'danger' if today.day >= 25 else 'warning',
                    'icon': 'fa-money',
                    'title': f'Payroll Batch "{db.name}" Waiting for Approval',
                    'subtitle': f'{len(db.slip_ids)} payslips waiting for check before salary payment.',
                    'action_model': 'hr.payslip.run',
                    'action_domain': [('id', '=', db.id)],
                    'action_label': 'Open Pay Batch',
                })

        if dining_meals_off_today_count > 15:
            mo_alert_domain = [('date', '=', str(today)), ('state', 'in', ['submit', 'approve'])]
            if selected_hall_id:
                mo_alert_domain = meal_hall_domain + mo_alert_domain
            action_alerts.append({
                'id': 'high_meal_off',
                'severity': 'info',
                'icon': 'fa-cutlery',
                'title': f'{dining_meals_off_today_count} Residents Turned Off Meals Today',
                'subtitle': 'Kitchen notified to adjust food cooking amount and avoid waste.',
                'action_model': 'dsl.sl.dining.meal.off',
                'action_domain': mo_alert_domain,
                'action_label': 'View Meal Off List',
            })

        # ── 9. Final Payload Compilation ─────────────────────────────────────
        company = self.env.company
        company_info = {
            'id': company.id,
            'name': company.name,
            'logo_url': f'/web/image/res.company/{company.id}/logo_web' if (company.logo_web or company.logo) else f'/logo.png?company={company.id}',
        }

        return {
            'company': company_info,
            'halls': all_halls,
            'selected_hall_id': selected_hall_id,
            'period': period,
            'date_from': str(start_date) if start_date else False,
            'date_to': str(end_date) if end_date else False,
            'today_str': today.strftime('%d %B %Y'),

            # Highlight KPIs
            'kpi': {
                'total_capacity': total_capacity,
                'total_allocated': total_allocated,
                'total_available': total_available,
                'occupancy_rate': occupancy_rate,
                'male_allocated': male_allocated,
                'female_allocated': female_allocated,
                'pipeline_pending': pipeline_pending,
                'clearance_count': clearance_count,
                'renew_pending': renew_total_pending,
                'trans_pending': trans_total_pending,

                'total_invoiced': total_invoiced,
                'total_collected': total_collected,
                'total_residual': total_residual,
                'total_overdue': total_overdue,
                'collection_rate': collection_rate,
                'overdue_count': overdue_invoices_count,

                'current_utility_spend': current_utility_spend,
                'prev_utility_spend': prev_utility_spend,
                'utility_variance_pct': utility_variance_pct,
                'pending_vendor_bills_count': pending_vendor_bills_count,

                'staff_attendance_rate': staff_attendance_rate,
                'staff_present_count': staff_present_count,
                'staff_total_count': staff_total_count,
                'staff_on_leave_today': staff_on_leave_today,
                'pending_staff_leaves_count': pending_staff_leaves_count,
                'open_requisitions_count': open_requisitions_count,

                # Payroll KPIs
                'monthly_payroll_net': monthly_payroll_net,
                'monthly_payroll_gross': monthly_payroll_gross,
                'monthly_payroll_basic': monthly_payroll_basic,
                'monthly_payroll_deductions': monthly_payroll_deductions,
                'payroll_batch_name': payroll_batch_name,
                'payroll_batch_status': payroll_batch_status,
                'payroll_batch_id': payroll_batch_id,
                'payslips_count': payslips_count,
                'payslips_waiting_count': payslips_waiting_count,
                'payslips_done_count': payslips_done_count,

                # Dining KPIs
                'dining_active_registrations_count': dining_active_registrations_count,
                'dining_pending_registrations_count': dining_pending_registrations_count,
                'dining_meals_off_today_count': dining_meals_off_today_count,
                'dining_guest_meals_today_count': dining_guest_meals_today_count,

                # Operating Cash Flow
                'total_operational_inflow': total_operational_inflow,
                'total_operational_outflow': total_operational_outflow,
                'net_operating_balance': net_operating_balance,
                'operating_margin_pct': operating_margin_pct,

                'students_in_hall_count': students_in_hall_count,
                'students_on_leave_count': students_on_leave_count,
                'overdue_returns_count': overdue_returns_count,
                'open_complaints_count': open_complaints_count,
            },

            'action_alerts': action_alerts,

            # Overview Charts
            'chart_finance': {
                'labels': fin_month_labels,
                'invoiced': fin_invoiced_series,
                'collected': fin_collected_series,
                'overdue': fin_overdue_series,
            },
            'chart_aging': {
                'labels': ['0 - 30 Days (Current)', '31 - 60 Days', '61 - 90 Days', '90+ Days (High Risk)'],
                'data': [round(aging_0_30, 2), round(aging_31_60, 2), round(aging_61_90, 2), round(aging_90_plus, 2)],
            },
            'chart_halls': {
                'labels': chart_hall_labels,
                'occupied': chart_hall_occupied,
                'reserved': chart_hall_reserved,
                'vacant': chart_hall_vacant,
                'available': chart_hall_available,
                'capacity': chart_hall_capacity,
            },
            'chart_utility': {
                'labels': util_trend_labels,
                'electricity': util_electricity,
                'water': util_water,
                'gas': util_gas,
                'totals': util_totals,
            },
            'chart_sla': {
                'labels': sla_labels,
                'resolution_hours': sla_hours,
                'benchmark': 6.0,
            },
            'chart_presence': {
                'labels': presence_labels,
                'in_hall': presence_in_hall_series,
                'on_leave': presence_on_leave_series,
            },
            'chart_dept_payroll': {
                'labels': dept_payroll_labels,
                'data': dept_payroll_data,
            },
            'chart_dept_leave': {
                'labels': dept_leave_labels,
                'data': dept_leave_data,
            },

            # Tab 2: Operations Data
            'operations': {
                'stage_counts': {
                    'alloc_requested': alloc_requested,
                    'alloc_submitted': alloc_submitted,
                    'alloc_sl_rec': alloc_sl_rec,
                    'alloc_acc_rec': alloc_acc_rec,
                    'alloc_provost_app': alloc_provost_app,
                    'alloc_cancelled': alloc_cancelled,
                    'renew_pending': renew_total_pending,
                    'clearance_pending': clearance_count,
                    'trans_pending': trans_total_pending,
                },
                'allocations_list': allocations_list,
                'renewals_list': renewals_list,
                'cancellations_list': cancellations_list,
                'transfers_list': transfers_list,
                'inventory_grid': inventory_grid,
            },

            # Tab 3: Financials Data
            'finance': {
                'top_debtors': top_debtors,
                'recent_invoices': recent_invoices,
                'aging_0_30': aging_0_30,
                'aging_31_60': aging_31_60,
                'aging_61_90': aging_61_90,
                'aging_90_plus': aging_90_plus,
                'total_overdue': total_overdue,
            },

            # Tab 4: Utility Data
            'utility': {
                'bills_list': utility_bills_list,
                'level_lines': utility_level_lines,
            },

            # Tab 5: Workforce Data (HR, Attendance, Leaves, Payroll, SLAs)
            'workforce': {
                'employees_roster': employees_roster,
                'staff_leaves_today': staff_leaves_today_list,
                'pending_staff_leaves': pending_staff_leaves_list,
                'recent_payslips': recent_payslips_list,
                'payslip_batches': payslip_batches_list,
                'requisitions_list': requisitions_list,
            },

            # Dining Operations Data
            'dining': {
                'active_registrations_count': dining_active_registrations_count,
                'pending_registrations_count': dining_pending_registrations_count,
                'meals_off_today_count': dining_meals_off_today_count,
                'guest_meals_today_count': dining_guest_meals_today_count,
                'sessions_list': dining_sessions_list,
                'recent_meal_off': recent_meal_off_list,
                'recent_guest_meals': recent_guest_meals_list,
            },

            # Tab 6: Student Safety & Roll-Call
            'safety': {
                'active_leaves': active_leaves_list,
                'roll_call': roll_call_list,
                'complaints': complaints_list,
            }
        }

    @api.model
    def search_dashboard_entities(self, query):
        """
        Global typeahead quick finder across students, rooms, and allocation requests.
        """
        self._check_central_admin_access()
        self = self.sudo()
        if not query or len(query.strip()) < 2:
            return []

        q = query.strip()
        results = []

        # 1. Search Students
        if 'dsl.student' in self.env:
            students = self.env['dsl.student'].search([
                '|', ('name', 'ilike', q), ('student_id_string', 'ilike', q)
            ], limit=6)

            std_alloc_map = {}
            if students and 'dsl.sl.allocation.request' in self.env:
                for a in self.env['dsl.sl.allocation.request'].search([
                    ('student_id', 'in', students.ids),
                    ('state', '=', 'provost_approved')
                ]):
                    if a.student_id.id not in std_alloc_map:
                        std_alloc_map[a.student_id.id] = a

            for s in students:
                alloc = std_alloc_map.get(s.id, False)

                results.append({
                    'type': 'student',
                    'title': s.name,
                    'subtitle': f"ID: {s.student_id_string} • {alloc.sl_id.name if alloc and alloc.sl_id else 'No Active Hall'}",
                    'badge': alloc.room_id.name if alloc and alloc.room_id else 'Unallocated',
                    'badge_color': 'success' if alloc else 'secondary',
                    'model': 'dsl.student',
                    'res_id': s.id,
                })

        # 2. Search Rooms
        if 'dsl.room' in self.env:
            rooms = self.env['dsl.room'].search([
                ('name', 'ilike', q)
            ], limit=5)

            for rm in rooms:
                results.append({
                    'type': 'room',
                    'title': f"Room {rm.name}",
                    'subtitle': f"{rm.sl_id.name if hasattr(rm, 'sl_id') and rm.sl_id else ''} • Level {rm.level_id.name if hasattr(rm, 'level_id') and rm.level_id else ''}",
                    'badge': f"{rm.total_allocated if hasattr(rm, 'total_allocated') else 0}/{rm.capacity if hasattr(rm, 'capacity') else 0} Beds",
                    'badge_color': 'primary' if hasattr(rm, 'available_count') and rm.available_count > 0 else 'danger',
                    'model': 'dsl.room',
                    'res_id': rm.id,
                })

        # 3. Search Allocation Requests
        if 'dsl.sl.allocation.request' in self.env:
            allocs = self.env['dsl.sl.allocation.request'].search([
                ('name', 'ilike', q)
            ], limit=4)

            for al in allocs:
                results.append({
                    'type': 'allocation',
                    'title': al.name,
                    'subtitle': f"Student: {al.student_id.name if al.student_id else ''} • {al.sl_id.name if al.sl_id else ''}",
                    'badge': al.state,
                    'badge_color': 'info',
                    'model': 'dsl.sl.allocation.request',
                    'res_id': al.id,
                })

        # 4. Search Invoices
        if 'account.move' in self.env:
            moves = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                '|', ('name', 'ilike', q), ('partner_id.name', 'ilike', q)
            ], limit=3)
            today_date = fields.Date.context_today(self)
            for m in moves:
                is_paid = m.payment_state == 'paid'
                is_overdue = not is_paid and m.invoice_date_due and m.invoice_date_due < today_date
                results.append({
                    'type': 'invoice',
                    'title': m.name,
                    'subtitle': f"Student: {m.partner_id.name if m.partner_id else ''} • ৳ {m.amount_total:,.0f}",
                    'badge': 'Paid' if is_paid else ('Overdue' if is_overdue else 'Open'),
                    'badge_color': 'success' if is_paid else ('danger' if is_overdue else 'warning'),
                    'model': 'account.move',
                    'res_id': m.id,
                })

        # 5. Search Staff / Employees
        if 'hr.employee' in self.env:
            emps = self.env['hr.employee'].search([
                ('active', '=', True),
                '|', ('name', 'ilike', q), ('work_email', 'ilike', q)
            ], limit=4)
            for e in emps:
                results.append({
                    'type': 'employee',
                    'title': e.name,
                    'subtitle': f"{e.job_title or 'Staff'} • {e.department_id.name if e.department_id else 'Operations'}",
                    'badge': 'Staff',
                    'badge_color': 'info',
                    'model': 'hr.employee',
                    'res_id': e.id,
                })

        # 6. Search Payslip Batches
        if 'hr.payslip.run' in self.env:
            batches = self.env['hr.payslip.run'].search([
                ('name', 'ilike', q)
            ], limit=3)
            for b in batches:
                results.append({
                    'type': 'payroll',
                    'title': b.name,
                    'subtitle': f"Payslips: {len(b.slip_ids)} • {b.date_start or ''} to {b.date_end or ''}",
                    'badge': 'Closed' if b.state == 'close' else 'Draft',
                    'badge_color': 'success' if b.state == 'close' else 'warning',
                    'model': 'hr.payslip.run',
                    'res_id': b.id,
                })

        return results

    @api.model
    def _get_period_date_range(self, period, date_from, date_to, today):
        """Calculates start_date and end_date based on period selection."""
        if period == 'today':
            return today, today
        elif period == 'this_week':
            start = today - timedelta(days=today.weekday())
            end = start + timedelta(days=6)
            return start, end
        elif period == 'this_month':
            start = today.replace(day=1)
            end = (start + relativedelta(months=1)) - timedelta(days=1)
            return start, end
        elif period == 'this_quarter':
            quarter = (today.month - 1) // 3 + 1
            start = date(today.year, 3 * quarter - 2, 1)
            end = (start + relativedelta(months=3)) - timedelta(days=1)
            return start, end
        elif period == 'this_year':
            start = date(today.year, 1, 1)
            end = date(today.year, 12, 31)
            return start, end
        elif period == 'custom' and date_from and date_to:
            try:
                s = fields.Date.from_string(date_from)
                e = fields.Date.from_string(date_to)
                return s, e
            except Exception:
                pass
        start = today.replace(day=1)
        end = (start + relativedelta(months=1)) - timedelta(days=1)
        return start, end
