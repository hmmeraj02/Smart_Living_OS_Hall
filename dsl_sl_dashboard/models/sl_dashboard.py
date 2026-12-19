# -*- coding: utf-8 -*-
from odoo import models, api

class DslSl(models.Model):
    _inherit = 'dsl.sl'

    @api.model
    def _build_allocation_domain(self, state, start_date=False, end_date=False, user_id=False, sl_id=False):
        if isinstance(state, list):
            domain = [('state', 'in', state)]
        else:
            domain = [('state', '=', state)]
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if sl_id:
            domain.append(('sl_id', '=', sl_id))
        if user_id:
            domain.extend(['|', ('sl_id.responsible_sl_officer_ids', 'in', user_id), ('sl_id.responsible_provost_ids', 'in', user_id)])
        return domain

    @api.model
    def _build_requisition_domain(self, state, start_date=False, end_date=False, user_id=False, sl_id=False):
        if isinstance(state, list):
            domain = [('state', 'in', state), ('sl_type_id.search_code', '=', 'SH')]
        else:
            domain = [('state', '=', state), ('sl_type_id.search_code', '=', 'SH')]
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if sl_id:
            domain.append(('sl_id', '=', sl_id))
        if user_id:
            domain.append(('sl_id.core_requisition_responsible_user_ids', 'in', user_id))
        return domain

    @api.model
    def _build_complain_domain(self, state, start_date=False, end_date=False, user_id=False, sl_id=False):
        if isinstance(state, list):
            domain = [('state', 'in', state), ('sl_type_id.search_code', '=', 'SH')]
        else:
            domain = [('state', '=', state), ('sl_type_id.search_code', '=', 'SH')]
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if sl_id:
            domain.append(('sl_id', '=', sl_id))
        if user_id:
            domain.append(('level_id.complain_responsible_user_ids', 'in', user_id))
        return domain

    @api.model
    def _build_notice_domain(self, start_date=False, end_date=False):
        domain = [('is_published', '=', True), ('sl_type_id.search_code', '=', 'SH')]
        if start_date:
            domain.append(('from_date', '>=', start_date))
        if end_date:
            domain.append(('to_date', '<=', end_date))
        return domain

    @api.model
    def get_dashboard_data(self, start_date=False, end_date=False, user_id=False, sl_id=False):
        # Hall Officer / Provost (not Admin / Accounts Officer) only see data of halls where
        # they are responsible officer / provost. Enforced here, no ir.rule used.
        is_sl_admin = self.env.user.has_group('dsl_hall_core.group_hall_admin')
        is_unrestricted = (is_sl_admin
                           or self.env.user.has_group('dsl_hall_core.group_accounts_officer'))
        if not is_unrestricted:
            user_id = self.env.user.id
        elif not is_sl_admin:
            user_id = False
        sl_domain = [('sl_type_id.search_code', '=', 'SH')]
        if sl_id:
            sl_domain.append(('id', '=', sl_id))
        if user_id:
            sl_domain.extend(['|', ('responsible_sl_officer_ids', 'in', user_id), ('responsible_provost_ids', 'in', user_id)])
        sl_count = self.search_count(sl_domain)

        level_domain = [('sl_id.sl_type_id.search_code', '=', 'SH')]
        if sl_id:
            level_domain.append(('sl_id', '=', sl_id))
        if user_id:
            level_domain.extend(['|', ('sl_id.responsible_sl_officer_ids', 'in', user_id), ('sl_id.responsible_provost_ids', 'in', user_id)])
        level_count = self.env['dsl.level'].search_count(level_domain)

        room_domain = [('sl_id.sl_type_id.search_code', '=', 'SH')]
        if sl_id:
            room_domain.append(('sl_id', '=', sl_id))
        if user_id:
            room_domain.extend(['|', ('sl_id.responsible_sl_officer_ids', 'in', user_id), ('sl_id.responsible_provost_ids', 'in', user_id)])
        rooms = self.env['dsl.room'].search(room_domain)
        room_count = len(rooms)

        total_capacity = sum(rooms.mapped('capacity'))
        total_allocated = sum(rooms.mapped('total_allocated'))
        total_available = sum(rooms.mapped('available_count'))

        # Gender Breakdowns
        male_domain = sl_domain + [('sl_type', '=', 'male')]
        female_domain = sl_domain + [('sl_type', '=', 'female')]

        male_sls = self.env['dsl.sl'].search(male_domain)
        female_sls = self.env['dsl.sl'].search(female_domain)

        male_total = sum(male_sls.mapped('capacity'))
        male_allocated = self.env['dsl.sl.allocation.request'].search_count([
            ('sl_id', 'in', male_sls.ids),
            ('state', '=', 'provost_approved')
        ])
        male_in_progress = self.env['dsl.sl.allocation.request'].search_count([
            ('sl_id', 'in', male_sls.ids),
            ('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended'])
        ])
        male_available = sum(male_sls.mapped('available_count'))

        female_total = sum(female_sls.mapped('capacity'))
        female_allocated = self.env['dsl.sl.allocation.request'].search_count([
            ('sl_id', 'in', female_sls.ids),
            ('state', '=', 'provost_approved')
        ])
        female_in_progress = self.env['dsl.sl.allocation.request'].search_count([
            ('sl_id', 'in', female_sls.ids),
            ('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended'])
        ])
        female_available = sum(female_sls.mapped('available_count'))

        users = []
        if is_sl_admin:
            users = self.env['res.users'].search_read([('share', '=', False)], ['id', 'name'])

        sls_domain = [('sl_type_id.search_code', '=', 'SH')]
        if not is_unrestricted:
            sls_domain.extend(['|', ('responsible_sl_officer_ids', 'in', self.env.user.id), ('responsible_provost_ids', 'in', self.env.user.id)])
        sls = self.search_read(sls_domain, ['id', 'name'])

        alloc_sl_rec = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain('submitted', start_date, end_date, user_id, sl_id))
        alloc_acc_rec = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain('sl_recommended', start_date, end_date, user_id, sl_id))
        alloc_prov_rec = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain('accounts_recommended', start_date, end_date, user_id, sl_id))

        renew_draft = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain('draft', start_date, end_date, user_id, sl_id))
        renew_sl_rec = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain('submitted', start_date, end_date, user_id, sl_id))
        renew_acc_rec = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain('sl_recommended', start_date, end_date, user_id, sl_id))

        cancel_sl_rec = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain('submitted', start_date, end_date, user_id, sl_id))
        cancel_acc_rec = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain('sl_recommended', start_date, end_date, user_id, sl_id))
        cancel_prov_rec = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain('accounts_recommended', start_date, end_date, user_id, sl_id))

        transfer_domain_base = []
        if start_date:
            transfer_domain_base.append(('create_date', '>=', start_date))
        if end_date:
            transfer_domain_base.append(('create_date', '<=', end_date))
        if sl_id:
            transfer_domain_base.extend(['|', ('old_sl_id', '=', sl_id), ('new_sl_id', '=', sl_id)])
        if user_id:
            transfer_domain_base.extend([
                '|', '|', '|',
                ('old_sl_id.responsible_sl_officer_ids', 'in', user_id),
                ('old_sl_id.responsible_provost_ids', 'in', user_id),
                ('new_sl_id.responsible_sl_officer_ids', 'in', user_id),
                ('new_sl_id.responsible_provost_ids', 'in', user_id),
            ])
        transfer_pending_submit = self.env['dsl.sl.room.transfer'].search_count(transfer_domain_base + [('state', '=', 'draft')])
        transfer_pending_approve = self.env['dsl.sl.room.transfer'].search_count(transfer_domain_base + [('state', '=', 'submitted')])
        transfer_pending_done = self.env['dsl.sl.room.transfer'].search_count(transfer_domain_base + [('state', '=', 'approved')])

        # Requisitions / Complaints: only the ones where the current user is responsible
        own_id = self.env.user.id
        req_new = self.env['dsl.sl.core.requisition'].search_count(self._build_requisition_domain('new', start_date, end_date, own_id, sl_id))
        req_in_progress = self.env['dsl.sl.core.requisition'].search_count(self._build_requisition_domain(['in_progress', 'pending'], start_date, end_date, own_id, sl_id))
        req_completed = self.env['dsl.sl.core.requisition'].search_count(self._build_requisition_domain('completed', start_date, end_date, own_id, sl_id))

        cmp_new = self.env['dsl.sl.core.complain'].search_count(self._build_complain_domain('new', start_date, end_date, own_id, sl_id))
        cmp_in_progress = self.env['dsl.sl.core.complain'].search_count(self._build_complain_domain(['in_progress', 'pending'], start_date, end_date, own_id, sl_id))
        cmp_completed = self.env['dsl.sl.core.complain'].search_count(self._build_complain_domain('completed', start_date, end_date, own_id, sl_id))

        notices = self.env['dsl.sl.core.notice'].search_read(
            self._build_notice_domain(start_date, end_date),
            ['id', 'name', 'from_date', 'to_date'],
            limit=10,
            order='id desc'
        )

        # Bar Chart Data
        chart_alloc_req = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain(['draft', 'requested'], start_date, end_date, user_id, sl_id))
        chart_alloc_ip = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain(['submitted', 'sl_recommended', 'accounts_recommended'], start_date, end_date, user_id, sl_id))
        chart_alloc_app = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain('provost_approved', start_date, end_date, user_id, sl_id))
        chart_alloc_can = self.env['dsl.sl.allocation.request'].search_count(self._build_allocation_domain(['cancelled', 'deallocated', 'rejected'], start_date, end_date, user_id, sl_id))

        chart_renew_req = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain(['draft', 'requested'], start_date, end_date, user_id, sl_id))
        chart_renew_ip = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain(['submitted', 'sl_recommended', 'accounts_recommended'], start_date, end_date, user_id, sl_id))
        chart_renew_app = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain('provost_approved', start_date, end_date, user_id, sl_id))
        chart_renew_can = self.env['dsl.sl.allocation.renew'].search_count(self._build_allocation_domain(['cancelled', 'deallocated', 'rejected'], start_date, end_date, user_id, sl_id))

        chart_cancel_req = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain(['draft', 'requested'], start_date, end_date, user_id, sl_id))
        chart_cancel_ip = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain(['submitted', 'sl_recommended', 'accounts_recommended'], start_date, end_date, user_id, sl_id))
        chart_cancel_app = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain('provost_approved', start_date, end_date, user_id, sl_id))
        chart_cancel_can = self.env['dsl.sl.allocation.cancel'].search_count(self._build_allocation_domain(['cancelled', 'deallocated', 'rejected'], start_date, end_date, user_id, sl_id))

        return {
            'alloc_sl_rec': alloc_sl_rec,
            'alloc_acc_rec': alloc_acc_rec,
            'alloc_prov_rec': alloc_prov_rec,
            'renew_draft': renew_draft,
            'renew_sl_rec': renew_sl_rec,
            'renew_acc_rec': renew_acc_rec,
            'cancel_sl_rec': cancel_sl_rec,
            'cancel_acc_rec': cancel_acc_rec,
            'cancel_prov_rec': cancel_prov_rec,
            'transfer_pending_submit': transfer_pending_submit,
            'transfer_pending_approve': transfer_pending_approve,
            'transfer_pending_done': transfer_pending_done,
            'req_new': req_new,
            'req_in_progress': req_in_progress,
            'req_completed': req_completed,
            'cmp_new': cmp_new,
            'cmp_in_progress': cmp_in_progress,
            'cmp_completed': cmp_completed,
            'notices': notices,
            'male_total': male_total,
            'male_allocated': male_allocated,
            'male_in_progress': male_in_progress,
            'male_available': male_available,
            'female_total': female_total,
            'female_allocated': female_allocated,
            'female_in_progress': female_in_progress,
            'female_available': female_available,
            'sl_count': sl_count,
            'level_count': level_count,
            'room_count': room_count,
            'total_capacity': total_capacity,
            'total_allocated': total_allocated,
            'total_available': total_available,
            'is_sl_admin': is_sl_admin,
            'is_unrestricted': is_unrestricted,
            'current_user_id': self.env.user.id,
            'users': users,
            'sls': sls,
            'chart_alloc': [chart_alloc_req, chart_alloc_ip, chart_alloc_app, chart_alloc_can],
            'chart_renew': [chart_renew_req, chart_renew_ip, chart_renew_app, chart_renew_can],
            'chart_cancel': [chart_cancel_req, chart_cancel_ip, chart_cancel_app, chart_cancel_can],
        }
