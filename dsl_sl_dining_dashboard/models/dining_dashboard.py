# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date, datetime


class DslSlDiningDashboard(models.Model):
    _inherit = 'dsl.sl.dining.session'

    # -- Domain Builders --

    @api.model
    def _build_session_domain(self, state=None, start_date=False, end_date=False,
                               user_id=False, session_id=False):
        domain = []
        if state is not None:
            if isinstance(state, list):
                domain.append(('state', 'in', state))
            else:
                domain.append(('state', '=', state))
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if session_id:
            domain.append(('id', '=', session_id))
        if user_id:
            domain.append(('allow_user_ids', 'in', [user_id]))
        return domain

    @api.model
    def _build_registration_domain(self, state=None, start_date=False, end_date=False,
                                    user_id=False, session_id=False):
        domain = []
        if state is not None:
            if isinstance(state, list):
                domain.append(('state', 'in', state))
            else:
                domain.append(('state', '=', state))
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if user_id:
            domain.append(('user_id', '=', user_id))
        if session_id:
            domain.append(('line_ids.session_id', '=', session_id))
        return domain

    @api.model
    def _build_meal_domain(self, state=None, start_date=False, end_date=False,
                            user_id=False, session_id=False):
        domain = []
        if state is not None:
            if isinstance(state, list):
                domain.append(('state', 'in', state))
            else:
                domain.append(('state', '=', state))
        if start_date:
            domain.append(('create_date', '>=', start_date))
        if end_date:
            domain.append(('create_date', '<=', end_date))
        if user_id:
            domain.append(('user_id', '=', user_id))
        if session_id:
            domain.append(('session_id', '=', session_id))
        return domain

    @api.model
    def get_dining_dashboard_data(self, start_date=False, end_date=False,
                                   user_id=False, session_id=False):
        Session = self.env['dsl.sl.dining.session']
        Registration = self.env['dsl.sl.dining.registration']
        MealOff = self.env['dsl.sl.dining.meal.off']
        GuestMeal = self.env['dsl.sl.dining.guest.meal']

        today = date.today()
        today_start = fields.Datetime.to_string(
            datetime.combine(today, datetime.min.time()))
        today_end = fields.Datetime.to_string(
            datetime.combine(today, datetime.max.time()))

        # Sessions
        total_session = Session.search_count(
            self._build_session_domain(
                start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        active_session = Session.search_count(
            self._build_session_domain(
                state='active', start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        pending_session_states = ['draft', 'submit', 'recommend', 'approve']
        pending_session = Session.search_count(
            self._build_session_domain(
                state=pending_session_states,
                start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        # Capacity (from active sessions)
        active_sessions_recs = Session.search(
            self._build_session_domain(
                state='active', start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))
        total_capacity = sum(active_sessions_recs.mapped('capacity'))
        allocated_capacity = sum(active_sessions_recs.mapped('registered_count'))
        available_capacity = max(total_capacity - allocated_capacity, 0)

        # Registrations
        total_registration = Registration.search_count(
            self._build_registration_domain(
                start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        active_registration = Registration.search_count(
            self._build_registration_domain(
                state='register', start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        pending_reg_states = ['draft', 'submit', 'recommend', 'approve']
        pending_registration = Registration.search_count(
            self._build_registration_domain(
                state=pending_reg_states, start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        cancel_request = Registration.search_count(
            self._build_registration_domain(
                state='cancel_request', start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        # Meal Off
        total_meal_off = MealOff.search_count(
            self._build_meal_domain(
                state=['draft', 'submit'], start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        # Guest Meal
        total_guest_meal = GuestMeal.search_count(
            self._build_meal_domain(
                state=['draft', 'submit'], start_date=start_date, end_date=end_date,
                user_id=user_id, session_id=session_id))

        # Daily Activity (today only, no filter applied)
        today_dining_order = self.env['dsl.sl.dining.order'].search_count([
            ('date', '>=', today_start),
            ('date', '<=', today_end),
        ])

        today_purchase_order = self.env['purchase.order'].search_count([
            ('date_order', '>=', today_start),
            ('date_order', '<=', today_end),
        ])

        today_kitchen_order = self.env['mrp.production'].search_count([
            ('date_start', '>=', today_start),
            ('date_start', '<=', today_end),
            ('is_dining', '=', True),
        ])

        # Dropdown data
        sessions = Session.search_read(
            [('active', '=', True)], ['id', 'name'], order='name asc')
        users = self.env['res.users'].search_read(
            [('share', '=', False)], ['id', 'name'], order='name asc')

        return {
            'total_session': total_session,
            'active_session': active_session,
            'pending_session': pending_session,
            'total_capacity': total_capacity,
            'allocated_capacity': allocated_capacity,
            'available_capacity': available_capacity,
            'total_registration': total_registration,
            'active_registration': active_registration,
            'pending_registration': pending_registration,
            'cancel_request': cancel_request,
            'total_meal_off': total_meal_off,
            'total_guest_meal': total_guest_meal,
            'today_dining_order': today_dining_order,
            'today_purchase_order': today_purchase_order,
            'today_kitchen_order': today_kitchen_order,
            'sessions': sessions,
            'users': users,
        }