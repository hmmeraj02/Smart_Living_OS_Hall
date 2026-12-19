# -*- coding: utf-8 -*-
from datetime import date
from odoo import models, api, fields, _


class DslSlUtilityBill(models.Model):
    _inherit = 'dsl.sl.utility.bill'

    @api.model
    def get_utility_dashboard_data(self, building_id=False, year=False, compare_bill_id_a=False, compare_bill_id_b=False):
        """
        Aggregates utility metrics, month-to-month comparison data, and Chart.js datasets
        for the Smart & Trendy Utility Dashboard.
        """
        today = fields.Date.today()
        current_year = today.year

        # ── User Roles & Access Control ──
        user = self.env.user
        is_accountant = user.has_group('dsl_sl_utility.group_utility_accountant') or user._is_admin()
        is_hall_manager = user.has_group('dsl_sl_utility.group_utility_hall_manager')

        # Determine Authorized Buildings for this User
        sl_model = self.env['dsl.sl'].sudo()
        if not is_accountant:
            assigned_halls = sl_model.search([
                '|', ('responsible_sl_officer_ids', 'in', user.id),
                '|', ('responsible_provost_ids', 'in', user.id),
                     ('level_ids.utility_responsible_user_ids', 'in', user.id)
            ])
            assigned_hall_ids = set(assigned_halls.ids)
            user_bills = self.search([
                '|', ('hall_responsible_id', '=', user.id),
                     ('line_ids.responsible_user_ids', 'in', user.id)
            ])
            assigned_hall_ids.update(user_bills.mapped('sl_id.id'))
            allowed_building_ids = list(assigned_hall_ids)
            buildings = sl_model.search_read(
                [('id', 'in', allowed_building_ids)],
                ['id', 'name'],
                order='name asc'
            )
        else:
            allowed_building_ids = None
            buildings = sl_model.search_read([], ['id', 'name'], order='name asc')

        # Normalize year
        if year and str(year) != 'all':
            try:
                selected_year = int(year)
            except (ValueError, TypeError):
                selected_year = current_year
        elif str(year) == 'all':
            selected_year = 'all'
        else:
            selected_year = current_year

        # Normalize building_id
        normalized_building_id = False
        if building_id and str(building_id) != 'all':
            try:
                candidate_id = int(building_id)
                if is_accountant or (allowed_building_ids and candidate_id in allowed_building_ids):
                    normalized_building_id = candidate_id
            except (ValueError, TypeError):
                pass

        # For Hall Managers: if no building explicitly selected and they have exactly 1 hall, default to that hall
        if not is_accountant and not normalized_building_id and allowed_building_ids and len(allowed_building_ids) == 1:
            normalized_building_id = allowed_building_ids[0]

        # Available Years from records
        years_domain = [('state', '!=', 'cancel')]
        if normalized_building_id:
            years_domain.append(('sl_id', '=', normalized_building_id))
        elif not is_accountant:
            years_domain.append(('sl_id', 'in', allowed_building_ids or [-1]))

        all_bills = self.search(years_domain, order='year desc')
        years_set = set(all_bills.mapped('year'))
        years_set.add(current_year)
        available_years = sorted(list(years_set), reverse=True)

        # Base Domain for Filtered KPIs & Charts
        domain = [('state', '!=', 'cancel')]
        if selected_year and selected_year != 'all':
            domain.append(('year', '=', selected_year))

        if normalized_building_id:
            domain.append(('sl_id', '=', normalized_building_id))
        elif not is_accountant:
            domain.append(('sl_id', 'in', allowed_building_ids or [-1]))

        period_bills = self.search(domain, order='year desc, month_int desc, id desc')

        # ── KPI 1: Total Spend & Average ──
        total_spend = sum(period_bills.mapped('bill_amount'))
        bill_count = len(period_bills)
        monthly_avg = (total_spend / bill_count) if bill_count > 0 else 0.0

        # Paid vendor bills tracking
        paid_bills = period_bills.filtered(lambda b: b.vendor_bill_payment_state == 'paid' or b.state == 'paid')
        paid_spend = sum(paid_bills.mapped('bill_amount'))
        paid_count = len(paid_bills)

        # ── KPI 2: Total Savings Achieved ──
        positive_savings = [b.saving_amount for b in period_bills if b.saving_amount > 0]
        total_savings = sum(positive_savings)
        avg_saving_pct = (sum(period_bills.mapped('saving_percentage')) / bill_count) if bill_count > 0 else 0.0

        # ── KPI 3: Salary Bonus Qualified Months ──
        bonus_qualified_bills = period_bills.filtered(lambda b: b.is_bonus_eligible)
        bonus_qualified_count = len(bonus_qualified_bills)
        total_bonus_benefit = sum(bonus_qualified_bills.mapped('bonus_amount'))

        # ── KPI 4: Latest Bill & Trend vs Previous ──
        latest_bill_data = None
        if period_bills:
            latest_bill = period_bills[0]
            prev_amt = latest_bill.previous_bill_amount
            curr_amt = latest_bill.bill_amount
            change_pct = 0.0
            if prev_amt and prev_amt > 0:
                change_pct = round(((curr_amt - prev_amt) / prev_amt) * 100, 2)

            latest_bill_data = {
                'id': latest_bill.id,
                'name': latest_bill.name,
                'building_name': latest_bill.sl_id.name,
                'month_name': f"{latest_bill.month_name} {latest_bill.year}",
                'bill_amount': curr_amt,
                'previous_bill_amount': prev_amt,
                'base_amount': latest_bill.base_amount,
                'change_pct': change_pct,
                'is_saving': curr_amt < prev_amt,
                'is_bonus_eligible': latest_bill.is_bonus_eligible,
                'bonus_status': latest_bill.bonus_status,
                'bonus_percentage': latest_bill.bonus_percentage,
                'bonus_amount': latest_bill.bonus_amount,
                'vendor_bill_payment_state': latest_bill.vendor_bill_payment_state or 'not_created',
            }

        # ── Chart 1: Monthly Spend & Savings (12 Months) ──
        month_names_short = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        monthly_bills = [0.0] * 12
        monthly_previous = [0.0] * 12
        monthly_savings = [0.0] * 12
        monthly_bonus_flags = [False] * 12

        for bill in period_bills:
            try:
                m_idx = int(bill.month) - 1
                if 0 <= m_idx < 12:
                    monthly_bills[m_idx] += bill.bill_amount
                    monthly_previous[m_idx] += bill.previous_bill_amount
                    monthly_savings[m_idx] += max(0.0, bill.saving_amount)
                    if bill.is_bonus_eligible:
                        monthly_bonus_flags[m_idx] = True
            except (ValueError, TypeError):
                continue

        # ── Chart 2: Building Cost Breakdown ──
        building_chart_labels = []
        building_chart_amounts = []
        building_groups = {}
        for bill in period_bills:
            b_name = bill.sl_id.name or _('Unknown Building')
            building_groups[b_name] = building_groups.get(b_name, 0.0) + bill.bill_amount

        for b_name, b_amt in sorted(building_groups.items(), key=lambda x: x[1], reverse=True):
            building_chart_labels.append(b_name)
            building_chart_amounts.append(round(b_amt, 2))

        # ── Chart 3: Bonus Qualification Distribution ──
        eligible_count = len(period_bills.filtered(lambda b: b.bonus_status == 'eligible'))
        standard_count = len(period_bills.filtered(lambda b: b.bonus_status == 'standard'))
        increased_count = len(period_bills.filtered(lambda b: b.bonus_status == 'increased'))

        # ── Available Bills for Comparison Dropdowns ──
        comp_domain = [('state', '!=', 'cancel')]
        if normalized_building_id:
            comp_domain.append(('sl_id', '=', normalized_building_id))
        elif not is_accountant:
            comp_domain.append(('sl_id', 'in', allowed_building_ids or [-1]))
        all_comp_bills = self.search(comp_domain, order='year desc, month_int desc, id desc', limit=50)

        comparison_bill_options = []
        for b in all_comp_bills:
            comparison_bill_options.append({
                'id': b.id,
                'display_name': f"{b.sl_id.name} — {b.month_name} {b.year} (৳{b.bill_amount:,.2f})",
                'building_id': b.sl_id.id,
                'building_name': b.sl_id.name,
                'month': b.month,
                'month_name': b.month_name,
                'year': b.year,
                'bill_amount': b.bill_amount,
            })

        # ── Smart Month-to-Month Comparator Engine ──
        bill_a_rec = False
        bill_b_rec = False

        if compare_bill_id_a:
            rec_a = self.browse(int(compare_bill_id_a)).exists()
            if rec_a and (is_accountant or (allowed_building_ids and rec_a.sl_id.id in allowed_building_ids)):
                bill_a_rec = rec_a
        if compare_bill_id_b:
            rec_b = self.browse(int(compare_bill_id_b)).exists()
            if rec_b and (is_accountant or (allowed_building_ids and rec_b.sl_id.id in allowed_building_ids)):
                bill_b_rec = rec_b

        # Defaults if not provided
        if not bill_a_rec and all_comp_bills:
            bill_a_rec = all_comp_bills[0]
        if not bill_b_rec:
            if bill_a_rec:
                same_bldg_bills = all_comp_bills.filtered(
                    lambda b: b.sl_id.id == bill_a_rec.sl_id.id and b.id != bill_a_rec.id
                )
                if same_bldg_bills:
                    bill_b_rec = same_bldg_bills[0]
            if not bill_b_rec:
                if len(all_comp_bills) > 1:
                    bill_b_rec = all_comp_bills[1]
                elif all_comp_bills:
                    bill_b_rec = all_comp_bills[0]

        comparison_data = self._build_comparison_summary(bill_a_rec, bill_b_rec)

        # ── Recent Monthly Bills List ──
        recent_bills_data = []
        for b in period_bills[:8]:
            recent_bills_data.append({
                'id': b.id,
                'name': b.name,
                'building_name': b.sl_id.name,
                'period': f"{b.month_name} {b.year}",
                'bill_amount': b.bill_amount,
                'previous_bill_amount': b.previous_bill_amount,
                'base_amount': b.base_amount,
                'saving_amount': b.saving_amount,
                'saving_percentage': round(b.saving_percentage, 1),
                'is_bonus_eligible': b.is_bonus_eligible,
                'bonus_status': b.bonus_status,
                'bonus_percentage': b.bonus_percentage,
                'bonus_amount': b.bonus_amount,
                'state': b.state,
                'has_attachment': bool(b.bill_attachment),
                'has_vendor_bill': bool(b.move_id),
                'vendor_bill_payment_state': b.vendor_bill_payment_state or 'not_created',
                'hall_responsible_name': b.hall_responsible_id.name or _('Not Assigned'),
            })

        # ── Savings Champions (Hall Responsibles) ──
        champions_map = {}
        for b in period_bills:
            if b.hall_responsible_id:
                u_id = b.hall_responsible_id.id
                if u_id not in champions_map:
                    champions_map[u_id] = {
                        'id': u_id,
                        'name': b.hall_responsible_id.name,
                        'total_savings': 0.0,
                        'bonus_count': 0,
                        'buildings': set(),
                    }
                champions_map[u_id]['total_savings'] += max(0.0, b.saving_amount)
                if b.is_bonus_eligible:
                    champions_map[u_id]['bonus_count'] += 1
                champions_map[u_id]['buildings'].add(b.sl_id.name)

        champions_list = []
        for u_id, data in sorted(champions_map.items(), key=lambda x: x[1]['total_savings'], reverse=True):
            champions_list.append({
                'id': data['id'],
                'name': data['name'],
                'total_savings': round(data['total_savings'], 2),
                'bonus_count': data['bonus_count'],
                'buildings': ', '.join(list(data['buildings'])),
            })

        # ── Pending Hall Feedback Bills ──
        if is_accountant:
            fb_domain = [('state', '=', 'feedback')]
        else:
            fb_domain = [
                ('state', '=', 'feedback'),
                ('feedback_status', '=', 'pending'),
                '|', ('hall_responsible_id', '=', user.id),
                '|', ('sl_id.responsible_sl_officer_ids', 'in', user.id),
                '|', ('sl_id.responsible_provost_ids', 'in', user.id),
                '|', ('sl_id.level_ids.utility_responsible_user_ids', 'in', user.id),
                     ('line_ids.responsible_user_ids', 'in', user.id)
            ]
        pending_feedback_records = self.search(fb_domain, order='year desc, month_int desc, id desc')
        pending_feedback_bills = []
        for fb in pending_feedback_records:
            pending_feedback_bills.append({
                'id': fb.id,
                'name': fb.name,
                'building_id': fb.sl_id.id,
                'building_name': fb.sl_id.name,
                'period': f"{fb.month_name} {fb.year}",
                'month_name': fb.month_name,
                'year': fb.year,
                'bill_amount': fb.bill_amount,
                'previous_bill_amount': fb.previous_bill_amount,
                'base_amount': fb.base_amount,
                'saving_amount': fb.saving_amount,
                'saving_percentage': round(fb.saving_percentage, 1),
                'is_saving': fb.saving_amount > 0,
                'is_bonus_eligible': fb.is_bonus_eligible,
                'bonus_percentage': fb.bonus_percentage,
                'bonus_amount': fb.bonus_amount,
                'has_attachment': bool(fb.bill_attachment),
                'bill_filename': fb.bill_filename or f"Bill_{fb.sl_id.name}_{fb.month_name}_{fb.year}.jpg",
                'hall_responsible_name': fb.hall_responsible_id.name or _('Not Assigned'),
                'state': fb.state,
                'feedback_status': fb.feedback_status,
                'feedback_reason': fb.feedback_reason or '',
                'action_plan': fb.action_plan or '',
                'feedback_user_name': fb.feedback_user_id.name or '',
                'feedback_date': fb.feedback_date.strftime('%d %b %Y, %I:%M %p') if fb.feedback_date else '',
            })

        return {
            'is_accountant': is_accountant,
            'is_hall_manager': is_hall_manager,
            'pending_feedback_bills': pending_feedback_bills,
            'pending_feedback_count': len(pending_feedback_bills),
            'selected_year': selected_year,
            'selected_building_id': normalized_building_id or 'all',
            'available_years': available_years,
            'buildings': buildings,
            'kpi': {
                'total_spend': round(total_spend, 2),
                'paid_spend': round(paid_spend, 2),
                'paid_count': paid_count,
                'monthly_avg': round(monthly_avg, 2),
                'total_savings': round(total_savings, 2),
                'avg_saving_pct': round(avg_saving_pct, 2),
                'bill_count': bill_count,
                'bonus_qualified_count': bonus_qualified_count,
                'total_bonus_benefit': round(total_bonus_benefit, 2),
                'pending_feedback_count': len(pending_feedback_bills),
                'latest_bill': latest_bill_data,
            },
            'charts': {
                'month_labels': month_names_short,
                'monthly_bills': monthly_bills,
                'monthly_previous': monthly_previous,
                'monthly_savings': monthly_savings,
                'monthly_bonus_flags': monthly_bonus_flags,
                'building_labels': building_chart_labels,
                'building_amounts': building_chart_amounts,
                'bonus_counts': [eligible_count, standard_count, increased_count],
            },
            'comparison_bill_options': comparison_bill_options,
            'comparison': comparison_data,
            'recent_bills': recent_bills_data,
            'champions': champions_list[:5],
        }

    @api.model
    def _build_comparison_summary(self, bill_a, bill_b):
        """
        Builds side-by-side analysis between Month A and Month B including level-wise deltas.
        """
        if not bill_a or not bill_b:
            return None

        amt_a = bill_a.bill_amount
        amt_b = bill_b.bill_amount
        diff_amount = amt_a - amt_b  # Positive = Month A is higher, Negative = Month A is lower (saved)

        pct_change = 0.0
        if amt_b > 0:
            pct_change = round(((amt_a - amt_b) / amt_b) * 100, 2)

        # Savings perspective: how much did A save compared to B?
        saving_vs_b_pct = 0.0
        if amt_b > 0:
            saving_vs_b_pct = round(((amt_b - amt_a) / amt_b) * 100, 2)

        is_saving = diff_amount < 0
        target_pct = bill_a.target_saving_percentage or 20.0
        bonus_pct = bill_a.bonus_award_percentage or 5.0
        qualifies_bonus = saving_vs_b_pct >= target_pct
        base_amt_a = bill_a.base_amount or 250000.0
        bonus_benefit_amount = round((base_amt_a * bonus_pct) / 100.0, 2) if qualifies_bonus else 0.0

        # Detailed Level-by-Level Comparison
        levels_map = {}
        # Populate lines from Bill A
        for line in bill_a.line_ids:
            lvl_name = line.level_id.name or _('Level %s') % line.level_id.id
            levels_map[lvl_name] = {
                'level_name': lvl_name,
                'amount_a': line.level_bill_amount,
                'amount_b': 0.0,
                'responsibles': line.responsible_user_ids.mapped('name'),
            }

        # Populate lines from Bill B
        for line in bill_b.line_ids:
            lvl_name = line.level_id.name or _('Level %s') % line.level_id.id
            if lvl_name not in levels_map:
                levels_map[lvl_name] = {
                    'level_name': lvl_name,
                    'amount_a': 0.0,
                    'amount_b': line.level_bill_amount,
                    'responsibles': line.responsible_user_ids.mapped('name'),
                }
            else:
                levels_map[lvl_name]['amount_b'] = line.level_bill_amount
                if not levels_map[lvl_name]['responsibles']:
                    levels_map[lvl_name]['responsibles'] = line.responsible_user_ids.mapped('name')

        level_comparison_rows = []
        for lvl_name, data in sorted(levels_map.items()):
            l_amt_a = data['amount_a']
            l_amt_b = data['amount_b']
            l_diff = l_amt_a - l_amt_b
            l_pct = 0.0
            if l_amt_b > 0:
                l_pct = round(((l_amt_a - l_amt_b) / l_amt_b) * 100, 1)

            level_comparison_rows.append({
                'level_name': lvl_name,
                'amount_a': round(l_amt_a, 2),
                'amount_b': round(l_amt_b, 2),
                'diff_amount': round(l_diff, 2),
                'diff_pct': l_pct,
                'is_saving': l_diff < 0,
                'responsibles': ', '.join(data['responsibles']) if data['responsibles'] else _('Not Assigned'),
            })

        return {
            'bill_a': {
                'id': bill_a.id,
                'name': bill_a.name,
                'building_name': bill_a.sl_id.name,
                'period': f"{bill_a.month_name} {bill_a.year}",
                'bill_amount': round(amt_a, 2),
                'previous_bill_amount': round(bill_a.previous_bill_amount, 2),
                'base_amount': round(bill_a.base_amount, 2),
                'bill_date': bill_a.bill_date.strftime('%d %b %Y') if bill_a.bill_date else '',
                'responsible_name': bill_a.hall_responsible_id.name or _('Not Assigned'),
                'bonus_status': bill_a.bonus_status,
                'bonus_percentage': bill_a.bonus_percentage,
                'bonus_amount': bill_a.bonus_amount,
                'is_bonus_eligible': bill_a.is_bonus_eligible,
                'vendor_bill_status': bill_a.vendor_bill_payment_state or 'not_created',
            },
            'bill_b': {
                'id': bill_b.id,
                'name': bill_b.name,
                'building_name': bill_b.sl_id.name,
                'period': f"{bill_b.month_name} {bill_b.year}",
                'bill_amount': round(amt_b, 2),
                'previous_bill_amount': round(bill_b.previous_bill_amount, 2),
                'base_amount': round(bill_b.base_amount, 2),
                'bill_date': bill_b.bill_date.strftime('%d %b %Y') if bill_b.bill_date else '',
                'responsible_name': bill_b.hall_responsible_id.name or _('Not Assigned'),
                'bonus_status': bill_b.bonus_status,
                'bonus_percentage': bill_b.bonus_percentage,
                'bonus_amount': bill_b.bonus_amount,
                'is_bonus_eligible': bill_b.is_bonus_eligible,
                'vendor_bill_status': bill_b.vendor_bill_payment_state or 'not_created',
            },
            'diff_amount': round(diff_amount, 2),
            'pct_change': pct_change,
            'is_saving': is_saving,
            'saving_vs_b_pct': saving_vs_b_pct,
            'qualifies_bonus': qualifies_bonus,
            'bonus_benefit_amount': bonus_benefit_amount,
            'base_amount': round(base_amt_a, 2),
            'bonus_pct': bonus_pct,
            'level_rows': level_comparison_rows,
        }

