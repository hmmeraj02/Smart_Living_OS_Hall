# -*- coding: utf-8 -*-
"""
Hall-specific allocation hooks for the portal requisition controller.

Enforces that only students with an active, Provost-Approved hall allocation
can submit material requisitions from the portal.
"""
from odoo import http
from odoo.http import request
from odoo.addons.dsl_sl_core_portal_requisition.controllers.portal_requisition import RequisitionPortalController

_MODEL = 'dsl.sl.allocation.request'
_STATE = 'provost_approved'


class RequisitionPortalHall(RequisitionPortalController):

    def _get_active_hall_alloc(self, student=None):
        """Retrieve active provost-approved hall allocation for the current student/user."""
        if not student:
            student = self._get_student()
        domain = [('state', '=', _STATE)]
        if student:
            domain.append(('student_id', '=', student.id))
        else:
            domain.append(('user_id', '=', request.env.user.id))

        if _MODEL in request.env:
            return request.env[_MODEL].sudo().search(domain, order='id desc', limit=1)
        return False

    @http.route()
    def requisition_list(self, **kwargs):
        response = super().requisition_list(**kwargs)
        if response.qcontext is not None:
            alloc = self._get_active_hall_alloc()
            response.qcontext.update({
                'has_hall_alloc': bool(alloc),
                'default_hall_alloc': alloc,
                'error': kwargs.get('error', ''),
            })
        return response

    @http.route()
    def requisition_new(self, **kwargs):
        alloc = self._get_active_hall_alloc()
        if not alloc:
            return request.redirect('/my/requisitions?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+create+a+requisition.')

        response = super().requisition_new(**kwargs)
        if response.qcontext is not None:
            response.qcontext.update({
                'hall_allocations': alloc,
                'default_hall_alloc': alloc,
                'has_hall_alloc': True,
            })
        return response

    @http.route()
    def requisition_new_submit(self, **post):
        alloc = self._get_active_hall_alloc()
        if not alloc:
            return request.redirect('/my/requisitions?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+create+a+requisition.')

        return super().requisition_new_submit(**post)

    def _prepare_requisition_vals(self, post, student, vals):
        super()._prepare_requisition_vals(post, student, vals)
        if 'allocation_id' in vals or 'residence_allocation_id' in vals:  # Already handled
            return

        hall_alloc_id = int(post.get('hall_allocation_id') or 0)
        if not hall_alloc_id or _MODEL not in request.env:
            return

        alloc = request.env[_MODEL].sudo().browse(hall_alloc_id)
        if not alloc.exists():
            return
        if student and alloc.student_id and alloc.student_id.id != student.id:
            return
        if not student and alloc.user_id and alloc.user_id.id != request.env.user.id:
            return

        sh_type = request.env['dsl.sl.type'].sudo().search([('search_code', '=', 'SH')], limit=1)
        vals.update({
            'sl_type_id': sh_type.id if sh_type else False,
            'allocation_id': alloc.id,
            'sl_id': alloc.sl_id.id if alloc.sl_id else False,
            'level_id': alloc.level_id.id if alloc.level_id else False,
            'room_id': alloc.room_id.id if alloc.room_id else False,
        })
        if alloc.sl_id and alloc.sl_id.core_requisition_responsible_user_ids:
            vals['responsible_user_ids'] = [(6, 0, alloc.sl_id.core_requisition_responsible_user_ids.ids)]
