# -*- coding: utf-8 -*-
from datetime import date
import calendar as cal_module

from odoo import http
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController

# Partner types handled by this module for residence routes
RESIDENCE_TYPES = ('user', 'faculty', 'admin', 'guest', 'guardian', 'student')

# Map sl_partner_type → residence_type on the dsl.residence.allocation model
PARTNER_TO_RESIDENCE_TYPE = {
    'user':     'guest',
    'faculty':  'faculty',
    'admin':    'admin',
    'guest':    'guest',
    'guardian': 'guest',
    'student':  'student',
}

# Types whose /my home is NOT served by the residence module.
# guardian keeps its own module; student now goes to dsl_sl_core_portal.portal_student_home
OWN_HOME_TYPES = ('guardian', 'student')


class ResidencePortalController(SlCorePortalController):
    """
    Extends SlCorePortalController:
    - Overrides /my home for faculty/admin/guest partners to add residence summary.
    - Adds residence-specific routes: allocation list, new allocation form,
      cancellation list, new cancellation form.
    """

    # ─────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────
    def _is_residence_partner(self):
        """True for all partner types that may access residence routes."""
        sl_type = request.env.user.partner_id.sl_partner_type
        return sl_type in RESIDENCE_TYPES

    def _is_user_partner(self):
        """Override: all residence types are also 'user' portal types."""
        sl_type = request.env.user.partner_id.sl_partner_type
        return sl_type in RESIDENCE_TYPES

    def _get_residence_type(self):
        sl_type = request.env.user.partner_id.sl_partner_type
        return PARTNER_TO_RESIDENCE_TYPE.get(sl_type, sl_type)

    def _get_allocations(self):
        return request.env['dsl.residence.allocation'].sudo().search(
            [('user_id', '=', request.env.user.id)], order='id desc'
        )

    def _get_cancellations(self):
        return request.env['dsl.residence.allocation.cancel'].sudo().search(
            [('user_id', '=', request.env.user.id)], order='id desc'
        )

    def _get_active_allocation(self):
        return request.env['dsl.residence.allocation'].sudo().search([
            ('user_id', '=', request.env.user.id),
            ('state', '=', 'approved'),
        ], limit=1)

    # ─────────────────────────────────────────────────────
    # /my  →  enhanced dashboard for residence partners
    # ─────────────────────────────────────────────────────
    @http.route(['/my', '/my/home'], type='http', auth='user', website=True)
    def home(self, **kwargs):
        partner = request.env.user.partner_id
        sl_type = partner.sl_partner_type

        # student/guardian have their own portal home — chain to SlCorePortalController
        if sl_type in OWN_HOME_TYPES:
            return super().home(**kwargs)

        # Non-portal types → Odoo default
        if sl_type not in ('user',) + RESIDENCE_TYPES:
            return super(SlCorePortalController, self).home(**kwargs)

        # Base values (invoices, profile, etc.)
        invoices, total_payable, total_paid, total_due = self._get_invoice_summary(partner)

        values = {
            'partner':       partner,
            'invoices':      invoices[:5],
            'invoice_count': len(invoices),
            'total_payable': total_payable,
            'total_paid':    total_paid,
            'total_due':     total_due,
            'page_name':     'sl_user_home',
        }

        # Residence summary for faculty/admin/guest/user
        if sl_type in RESIDENCE_TYPES:
            allocations   = self._get_allocations()
            cancellations = self._get_cancellations()
            active_alloc  = self._get_active_allocation()
            renewals      = self._get_renewals()
            values.update({
                'is_residence_partner': True,
                'allocations':          allocations[:5],
                'alloc_count':          len(allocations),
                'cancellations':        cancellations[:5],
                'cancel_count':         len(cancellations),
                'active_allocation':    active_alloc,
                'renewals':             renewals[:5],
                'renew_count':          len(renewals),
                'can_apply':            not bool(active_alloc) and not any(
                    a.state in ('requested', 'submitted', 'recommended')
                    for a in allocations
                ),
            })
            return request.render('dsl_sl_core_portal_residence.portal_residence_home', values)

        return request.render('dsl_sl_core_portal.portal_user_home', values)

    # ─────────────────────────────────────────────────────
    # Allocation list
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/allocations'], type='http', auth='user', website=True)
    def residence_allocations(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')
        partner = request.env.user.partner_id
        allocations = self._get_allocations()
        active_alloc = self._get_active_allocation()
        can_apply = not bool(active_alloc) and not any(
            a.state in ('requested', 'submitted', 'recommended') for a in allocations
        )
        return request.render('dsl_sl_core_portal_residence.portal_residence_allocations', {
            'partner':           partner,
            'allocations':       allocations,
            'active_allocation': active_alloc,
            'can_apply':         can_apply,
            'page_name':         'residence_allocations',
        })

    # ─────────────────────────────────────────────────────
    # New Allocation (GET)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/allocation/new'], type='http', auth='user', website=True)
    def residence_allocation_new(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')

        active_alloc = self._get_active_allocation()
        if active_alloc:
            return request.redirect('/my/residence/allocations?error=You+already+have+an+active+allocation.')

        pending = request.env['dsl.residence.allocation'].sudo().search_count([
            ('user_id', '=', request.env.user.id),
            ('state', 'in', ['requested', 'submitted', 'recommended']),
        ])
        if pending:
            return request.redirect('/my/residence/allocations?error=You+already+have+a+pending+allocation+request.')

        buildings = request.env['dsl.sl'].sudo().search([
            ('sl_type_id.search_code', '=', 'UR')
        ])
        return request.render('dsl_sl_core_portal_residence.portal_residence_allocation_form', {
            'partner':         request.env.user.partner_id,
            'buildings':       buildings,
            'residence_type':  self._get_residence_type(),
            'error':           kwargs.get('error', ''),
            'page_name':       'residence_allocations',
        })

    # JSON helpers (called by form JS)
    @http.route(['/my/residence/get_levels'], type='json', auth='user', website=True)
    def residence_get_levels(self, sl_id=None):
        if not sl_id:
            return []
        levels = request.env['dsl.level'].sudo().search([('sl_id', '=', int(sl_id))])
        return [{'id': l.id, 'name': l.name} for l in levels]

    @http.route(['/my/residence/get_rooms'], type='json', auth='user', website=True)
    def residence_get_rooms(self, level_id=None):
        if not level_id:
            return []
        rooms = request.env['dsl.room'].sudo().search([
            ('level_id', '=', int(level_id)),
            ('residence_available_count', '>', 0),
        ])
        return [{'id': r.id, 'name': r.name, 'available': r.residence_available_count} for r in rooms]

    # ─────────────────────────────────────────────────────
    # New Allocation (POST — submit)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/allocation/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def residence_allocation_submit(self, **post):
        if not self._is_residence_partner():
            return request.redirect('/my')

        sl_id    = int(post.get('sl_id', 0) or 0)
        level_id = int(post.get('level_id', 0) or 0)
        room_id  = int(post.get('room_id', 0) or 0)
        start    = post.get('start_date', '')
        end      = post.get('end_date', '')
        note     = post.get('note', '')

        if not room_id:
            return request.redirect('/my/residence/allocation/new?error=Please+select+a+room.')

        try:
            vals = {
                'user_id':         request.env.user.id,
                'residence_type':  self._get_residence_type(),
                'request_type':    'online',
                'booking_type':    'normal',
                'sl_id':           sl_id or False,
                'level_id':        level_id or False,
                'room_id':         room_id,
                'start_date':      start or False,
                'end_date':        end or False,
                'note':            note,
            }
            request.env['dsl.residence.allocation'].sudo().create(vals)
            return request.redirect('/my/residence/allocations?success=1')
        except Exception as e:
            return request.redirect('/my/residence/allocation/new?error=' + str(e)[:120])

    # ─────────────────────────────────────────────────────
    # Cancellation list
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/cancellations'], type='http', auth='user', website=True)
    def residence_cancellations(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')
        partner      = request.env.user.partner_id
        cancellations = self._get_cancellations()
        active_alloc  = self._get_active_allocation()
        can_cancel    = False
        if active_alloc:
            existing = request.env['dsl.residence.allocation.cancel'].sudo().search_count([
                ('user_id', '=', request.env.user.id),
                ('allocation_id', '=', active_alloc.id),
                ('state', 'not in', ['cancelled', 'reject']),
            ])
            can_cancel = existing == 0

        return request.render('dsl_sl_core_portal_residence.portal_residence_cancellations', {
            'partner':           partner,
            'cancellations':     cancellations,
            'active_allocation': active_alloc,
            'can_cancel':        can_cancel,
            'page_name':         'residence_cancellations',
        })

    # ─────────────────────────────────────────────────────
    # New Cancellation (GET)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/cancellation/new'], type='http', auth='user', website=True)
    def residence_cancellation_new(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')

        active_alloc = self._get_active_allocation()
        if not active_alloc:
            return request.redirect('/my/residence/cancellations?error=No+active+allocation+found.')

        existing = request.env['dsl.residence.allocation.cancel'].sudo().search_count([
            ('user_id', '=', request.env.user.id),
            ('allocation_id', '=', active_alloc.id),
            ('state', 'not in', ['cancelled', 'reject']),
        ])
        if existing:
            return request.redirect('/my/residence/cancellations?error=A+cancellation+request+already+exists.')

        reasons = request.env['dsl.residence.cancel.reason'].sudo().search([])
        return request.render('dsl_sl_core_portal_residence.portal_residence_cancellation_form', {
            'partner':           request.env.user.partner_id,
            'active_allocation': active_alloc,
            'reasons':           reasons,
            'today':             date.today().strftime('%Y-%m-%d'),
            'error':             kwargs.get('error', ''),
            'page_name':         'residence_cancellations',
        })

    # ─────────────────────────────────────────────────────
    # New Cancellation (POST — submit)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/cancellation/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def residence_cancellation_submit(self, **post):
        if not self._is_residence_partner():
            return request.redirect('/my')

        alloc_id   = int(post.get('allocation_id', 0) or 0)
        reason_id  = int(post.get('cancel_reason_id', 0) or 0)
        cancel_dt  = post.get('cancel_date', '') or date.today().strftime('%Y-%m-%d')
        note       = post.get('note', '')

        if not alloc_id:
            return request.redirect('/my/residence/cancellation/new?error=Invalid+allocation.')

        alloc = request.env['dsl.residence.allocation'].sudo().browse(alloc_id)
        if not alloc.exists() or alloc.user_id.id != request.env.user.id:
            return request.redirect('/my/residence/cancellations?error=Access+denied.')

        try:
            request.env['dsl.residence.allocation.cancel'].sudo().create({
                'allocation_id':    alloc_id,
                'user_id':          request.env.user.id,
                'cancel_date':      cancel_dt,
                'cancel_reason_id': reason_id or False,
                'request_type':     'online',
                'note':             note,
            })
            return request.redirect('/my/residence/cancellations?success=1')
        except Exception as e:
            return request.redirect('/my/residence/cancellation/new?error=' + str(e)[:120])

    # ─────────────────────────────────────────────────────
    # AJAX helper for semesters
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/get_semesters'], type='json', auth='user', website=True)
    def residence_get_semesters(self, semester_type_id=None):
        if not semester_type_id:
            return []
        semesters = request.env['dsl.semester'].sudo().search([
            ('semester_type_id', '=', int(semester_type_id)),
        ])
        return [{'id': s.id, 'name': s.name} for s in semesters]

    # ─────────────────────────────────────────────────────
    # Renewal helpers
    # ─────────────────────────────────────────────────────
    def _get_renewals(self):
        return request.env['dsl.residence.allocation.renew'].sudo().search(
            [('user_id', '=', request.env.user.id)], order='id desc'
        )

    # ─────────────────────────────────────────────────────
    # Renewal list  GET /my/residence/renewals
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/renewals'], type='http', auth='user', website=True)
    def residence_renewals(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')
        partner      = request.env.user.partner_id
        renewals     = self._get_renewals()
        active_alloc = self._get_active_allocation()
        can_renew    = False
        if active_alloc:
            pending = request.env['dsl.residence.allocation.renew'].sudo().search_count([
                ('user_id', '=', request.env.user.id),
                ('allocation_id', '=', active_alloc.id),
                ('state', 'in', ['requested', 'submitted', 'recommended']),
            ])
            can_renew = pending == 0
        return request.render('dsl_sl_core_portal_residence.portal_residence_renewals', {
            'partner':           partner,
            'renewals':          renewals,
            'active_allocation': active_alloc,
            'can_renew':         can_renew,
            'page_name':         'residence_renewals',
        })

    # ─────────────────────────────────────────────────────
    # New Renewal  GET /my/residence/renewal/new
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/renewal/new'], type='http', auth='user', website=True)
    def residence_renewal_new(self, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')

        active_alloc = self._get_active_allocation()
        if not active_alloc:
            return request.redirect('/my/residence/renewals?error=No+active+approved+allocation+found.')

        pending = request.env['dsl.residence.allocation.renew'].sudo().search_count([
            ('user_id', '=', request.env.user.id),
            ('allocation_id', '=', active_alloc.id),
            ('state', 'in', ['requested', 'submitted', 'recommended']),
        ])
        if pending:
            return request.redirect('/my/residence/renewals?error=You+already+have+a+pending+renewal+request.')

        semester_types = request.env['dsl.semester.type'].sudo().search([])
        return request.render('dsl_sl_core_portal_residence.portal_residence_renewal_form', {
            'partner':           request.env.user.partner_id,
            'active_allocation': active_alloc,
            'semester_types':    semester_types,
            'error':             kwargs.get('error', ''),
            'page_name':         'residence_renewals',
        })

    # ─────────────────────────────────────────────────────
    # New Renewal  POST /my/residence/renewal/submit
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/renewal/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def residence_renewal_new_submit(self, **post):
        if not self._is_residence_partner():
            return request.redirect('/my')

        alloc_id   = int(post.get('allocation_id', 0) or 0)
        start      = post.get('start_date', '')
        end        = post.get('end_date', '')
        note       = post.get('note', '')

        if not alloc_id:
            return request.redirect('/my/residence/renewal/new?error=Invalid+allocation.')

        alloc = request.env['dsl.residence.allocation'].sudo().browse(alloc_id)
        if not alloc.exists() or alloc.user_id.id != request.env.user.id:
            return request.redirect('/my/residence/renewals?error=Access+denied.')

        try:
            vals = {
                'allocation_id':    alloc_id,
                'booking_type':     post.get('booking_type', 'normal'),
                'request_type':     'online',
                'semester_type_id': int(post['semester_type_id']) if post.get('semester_type_id') else False,
                'semester_id':      int(post['semester_id']) if post.get('semester_id') else False,
                'semester_year':    post.get('semester_year') or False,
                'start_date':       start or False,
                'end_date':         end or False,
                'note':             note,
            }
            renew = request.env['dsl.residence.allocation.renew'].sudo().create(vals)
            return request.redirect(f'/my/residence/renewal/{renew.id}')
        except Exception as e:
            return request.redirect('/my/residence/renewal/new?error=' + str(e)[:120])

    # ─────────────────────────────────────────────────────
    # Renewal Detail  GET /my/residence/renewal/<id>
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/renewal/<int:renew_id>'], type='http', auth='user', website=True)
    def residence_renewal_detail(self, renew_id, **kwargs):
        if not self._is_residence_partner():
            return request.redirect('/my')
        renew = request.env['dsl.residence.allocation.renew'].sudo().search([
            ('id', '=', renew_id),
            ('user_id', '=', request.env.user.id),
        ], limit=1)
        if not renew:
            return request.redirect('/my/residence/renewals')
        return request.render('dsl_sl_core_portal_residence.portal_residence_renewal_detail', {
            'partner':   request.env.user.partner_id,
            'renew':     renew,
            'page_name': 'residence_renewals',
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        })

    # ─────────────────────────────────────────────────────
    # Submit renewal for review  POST /my/residence/renewal/<id>/submit
    # ─────────────────────────────────────────────────────
    @http.route(['/my/residence/renewal/<int:renew_id>/submit'], type='http',
                auth='user', website=True, methods=['POST'], csrf=True)
    def residence_renewal_action_submit(self, renew_id, **post):
        if not self._is_residence_partner():
            return request.redirect('/my')
        renew = request.env['dsl.residence.allocation.renew'].sudo().search([
            ('id', '=', renew_id),
            ('user_id', '=', request.env.user.id),
            ('state', '=', 'requested'),
        ], limit=1)
        if renew:
            renew.action_submit()
        return request.redirect(f'/my/residence/renewal/{renew_id}?success=Renewal+submitted+successfully.')
