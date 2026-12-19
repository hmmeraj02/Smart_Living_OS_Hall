# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class GuardianPortal(CustomerPortal):
    """
    Guardian read-only portal — extends /my for sl_partner_type == 'guardian'.
    Provides: dashboard, allocations, renewals, cancellations,
              complain list/create, notices.
    """

    # ─────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────
    def _is_guardian_partner(self):
        return request.env.user.partner_id.sl_partner_type == 'guardian'

    def _get_guardian(self):
        partner = request.env.user.partner_id
        return request.env['dsl.sl.guardian'].sudo().search(
            [('partner_id', '=', partner.id)], limit=1
        )

    def _get_student_ids(self, guardian):
        return guardian.student_ids.ids

    def _get_relevant_notices(self, students):
        """Return published notices visible to any of the linked students."""
        if not students:
            return request.env['dsl.sl.core.notice'].sudo().browse()

        # Collect the res.users records for all linked students
        student_users = students.filtered('user_id').mapped('user_id')
        if not student_users:
            return request.env['dsl.sl.core.notice'].sudo().browse()

        notices = request.env['dsl.sl.core.notice'].sudo().search(
            [('is_published', '=', True)], order='id desc'
        )

        def is_relevant(n):
            target_users = n._get_target_users()
            return bool(student_users & target_users)

        return notices.filtered(is_relevant)


    def _guardian_home_values(self, guardian):
        students = guardian.student_ids

        # Invoices
        all_moves = request.env['account.move'].sudo().search([
            ('partner_id', 'in', students.mapped('partner_id').ids),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ], order='invoice_date desc')

        total_payable = sum(all_moves.mapped('amount_total'))
        total_paid    = sum(m.amount_total - m.amount_residual for m in all_moves)
        total_due     = sum(all_moves.mapped('amount_residual'))

        # Allocations (all linked students)
        allocations = request.env['dsl.sl.allocation.request'].sudo().search(
            [('student_id', 'in', students.ids)], order='id desc', limit=5)

        # Complains
        complains = request.env['dsl.sl.core.complain'].sudo().search(
            [('student_id', 'in', students.ids)], order='id desc', limit=5)

        # Notices
        notices = self._get_relevant_notices(students)[:5]

        return {
            'guardian':       guardian,
            'students':       students,
            'invoices':       all_moves[:5],
            'total_payable':  total_payable,
            'total_paid':     total_paid,
            'total_due':      total_due,
            'invoice_count':  len(all_moves),
            'allocations':    allocations,
            'alloc_count':    request.env['dsl.sl.allocation.request'].sudo().search_count(
                              [('student_id', 'in', students.ids)]),
            'complains':      complains,
            'complain_count': request.env['dsl.sl.core.complain'].sudo().search_count(
                              [('student_id', 'in', students.ids)]),
            'notices':        notices,
            'notice_count':   len(self._get_relevant_notices(students)),
        }

    def _redirect_if_not_guardian(self):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.render('dsl_sl_guardian_portal.portal_guardian_no_record', {
                'page_name': 'guardian_home',
            })
        return guardian

    # ─────────────────────────────────────────────────────────────
    # /my  →  guardian home
    # ─────────────────────────────────────────────────────────────
    @http.route(['/my', '/my/home'], type='http', auth='user', website=True)
    def home(self, **kwargs):
        if not self._is_guardian_partner():
            return super().home(**kwargs)
        guardian = self._get_guardian()
        if not guardian:
            return request.render('dsl_sl_guardian_portal.portal_guardian_no_record',
                                  {'page_name': 'guardian_home'})
        values = self._guardian_home_values(guardian)
        values['page_name'] = 'guardian_home'
        return request.render('dsl_sl_guardian_portal.portal_guardian_home', values)

    # ─────────────────────────────────────────────────────────────
    # Invoices
    # ─────────────────────────────────────────────────────────────
    @http.route('/my/guardian/invoices', type='http', auth='user', website=True)
    def guardian_invoices(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')
        students = guardian.student_ids
        invoices = request.env['account.move'].sudo().search([
            ('partner_id', 'in', students.mapped('partner_id').ids),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ], order='invoice_date desc')
        return request.render('dsl_sl_guardian_portal.portal_guardian_invoices', {
            'guardian': guardian, 'students': students,
            'invoices': invoices, 'page_name': 'guardian_invoices',
        })

    @http.route('/my/guardian/invoice/<int:invoice_id>', type='http', auth='user', website=True)
    def guardian_invoice_detail(self, invoice_id, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')
        invoice = request.env['account.move'].sudo().browse(invoice_id)
        allowed = guardian.student_ids.mapped('partner_id').ids
        if not invoice.exists() or invoice.partner_id.id not in allowed:
            return request.redirect('/my/guardian/invoices')
        return request.render('dsl_sl_guardian_portal.portal_guardian_invoice_detail', {
            'guardian': guardian, 'invoice': invoice, 'page_name': 'guardian_invoices',
        })

    # ─────────────────────────────────────────────────────────────
    # Allocations
    # ─────────────────────────────────────────────────────────────
    @http.route('/my/guardian/allocations', type='http', auth='user', website=True)
    def guardian_allocations(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')
        allocations = request.env['dsl.sl.allocation.request'].sudo().search(
            [('student_id', 'in', guardian.student_ids.ids)], order='id desc')
        renewals = request.env['dsl.sl.allocation.renew'].sudo().search(
            [('student_id', 'in', guardian.student_ids.ids)], order='id desc')
        cancellations = request.env['dsl.sl.allocation.cancel'].sudo().search(
            [('student_id', 'in', guardian.student_ids.ids)], order='id desc')
        return request.render('dsl_sl_guardian_portal.portal_guardian_allocations', {
            'guardian':      guardian,
            'allocations':   allocations,
            'renewals':      renewals,
            'cancellations': cancellations,
            'page_name':     'guardian_allocations',
        })

    # ─────────────────────────────────────────────────────────────
    # Complains
    # ─────────────────────────────────────────────────────────────
    @http.route('/my/guardian/complains', type='http', auth='user', website=True)
    def guardian_complains(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')
        complains = request.env['dsl.sl.core.complain'].sudo().search(
            [('student_id', 'in', guardian.student_ids.ids)], order='id desc')
        return request.render('dsl_sl_guardian_portal.portal_guardian_complains', {
            'guardian': guardian, 'complains': complains, 'page_name': 'guardian_complains',
        })

    @http.route('/my/guardian/complain/new', type='http', auth='user', website=True,
                methods=['GET', 'POST'])
    def guardian_complain_new(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')

        categories = request.env['dsl.sl.core.complain.category'].sudo().search([])
        students   = guardian.student_ids
        error = {}
        success = False

        if request.httprequest.method == 'POST':
            name       = kwargs.get('name', '').strip()
            body       = kwargs.get('complain_body', '').strip()
            cat_id     = int(kwargs.get('complain_category_id', 0) or 0)
            student_id = int(kwargs.get('student_id', 0) or 0)

            if not name:
                error['name'] = 'Title is required.'
            if not body:
                error['complain_body'] = 'Details are required.'
            if not cat_id:
                error['complain_category_id'] = 'Category is required.'
            if not student_id or student_id not in students.ids:
                error['student_id'] = 'Please select a valid student.'

            if not error:
                student = request.env['dsl.student'].sudo().browse(student_id)
                allocation = request.env['dsl.sl.allocation.request'].sudo().search([
                    ('student_id', '=', student_id),
                    ('state', '=', 'provost_approved'),
                ], limit=1)
                request.env['dsl.sl.core.complain'].sudo().create({
                    'name':                 name,
                    'complain_body':        body,
                    'complain_category_id': cat_id,
                    'student_id':           student_id,
                    'allocation_id':        allocation.id if allocation else False,
                })
                return request.redirect('/my/guardian/complains')

        return request.render('dsl_sl_guardian_portal.portal_guardian_complain_form', {
            'guardian':   guardian,
            'students':   students,
            'categories': categories,
            'error':      error,
            'page_name':  'guardian_complains',
            'kwargs':     kwargs,
        })

    # ─────────────────────────────────────────────────────────────
    # Profile update
    # ─────────────────────────────────────────────────────────────
    @http.route('/my/guardian/profile', type='http', auth='user', website=True,
                methods=['GET', 'POST'])
    def guardian_profile(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')

        success = False
        error = {}

        if request.httprequest.method == 'POST':
            name   = kwargs.get('name', '').strip()
            mobile = kwargs.get('mobile', '').strip()
            email  = kwargs.get('email', '').strip()

            if not name:
                error['name'] = 'Name is required.'
            if not email:
                error['email'] = 'Email is required.'

            if not error:
                guardian.sudo().write({
                    'name':   name,
                    'mobile': mobile,
                    'email':  email,
                })
                if guardian.partner_id:
                    guardian.partner_id.sudo().write({
                        'name':  name,
                        'email': email,
                        'phone': mobile,
                    })
                success = True

        return request.render('dsl_sl_guardian_portal.portal_guardian_profile', {
            'guardian':   guardian,
            'page_name':  'guardian_profile',
            'success':    success,
            'error':      error,
            'kwargs':     kwargs,
        })

    # ─────────────────────────────────────────────────────────────
    # Change password
    # ─────────────────────────────────────────────────────────────
    @http.route('/my/guardian/security', type='http', auth='user', website=True,
                methods=['GET', 'POST'])
    def guardian_security(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')

        success = False
        error = {}

        if request.httprequest.method == 'POST':
            old_pw  = kwargs.get('old_password', '')
            new_pw  = kwargs.get('new_password', '')
            conf_pw = kwargs.get('confirm_password', '')

            if not old_pw:
                error['old_password'] = 'Current password is required.'
            if not new_pw or len(new_pw) < 6:
                error['new_password'] = 'New password must be at least 6 characters.'
            if new_pw and new_pw != conf_pw:
                error['confirm_password'] = 'Passwords do not match.'

            if not error:
                try:
                    request.env['res.users'].sudo().browse(request.uid).write({
                        'password': new_pw,
                    })
                    success = True
                except Exception as e:
                    error['old_password'] = str(e)

        return request.render('dsl_sl_guardian_portal.portal_guardian_security', {
            'guardian':  guardian,
            'page_name': 'guardian_security',
            'success':   success,
            'error':     error,
        })

    @http.route('/my/guardian/notices', type='http', auth='user', website=True)
    def guardian_notices(self, **kwargs):
        if not self._is_guardian_partner():
            return request.redirect('/my')
        guardian = self._get_guardian()
        if not guardian:
            return request.redirect('/my')
        notices = self._get_relevant_notices(guardian.student_ids)
        return request.render('dsl_sl_guardian_portal.portal_guardian_notices', {
            'guardian': guardian, 'notices': notices, 'page_name': 'guardian_notices',
        })
