# -*- coding: utf-8 -*-
"""
Hall-specific allocation hooks for the portal complaint controller.

Enforces that only students with an active, Provost-Approved hall allocation
can submit complaints from the portal.
"""
from odoo import http
from odoo.http import request
from odoo.addons.dsl_sl_core_portal_complain.controllers.portal_complain import ComplainPortalController

_MODEL = 'dsl.sl.allocation.request'
_STATE = 'provost_approved'


class ComplainPortalHall(ComplainPortalController):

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
    def complaint_list(self, **kwargs):
        response = super().complaint_list(**kwargs)
        if response.qcontext is not None:
            alloc = self._get_active_hall_alloc()
            response.qcontext.update({
                'has_hall_alloc': bool(alloc),
                'default_hall_alloc': alloc,
                'error': kwargs.get('error', ''),
            })
        return response

    @http.route()
    def complaint_new(self, **kwargs):
        alloc = self._get_active_hall_alloc()
        if not alloc:
            return request.redirect('/my/complaints?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+complaint.')

        response = super().complaint_new(**kwargs)
        if response.qcontext is not None:
            response.qcontext.update({
                'hall_allocations': alloc,
                'default_hall_alloc': alloc,
                'has_hall_alloc': True,
            })
        return response

    @http.route()
    def complaint_new_submit(self, **post):
        alloc = self._get_active_hall_alloc()
        if not alloc:
            return request.redirect('/my/complaints?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+complaint.')

        return super().complaint_new_submit(**post)

    def _prepare_complain_vals(self, post, student, vals):
        level_id = int(post.get('level_id') or 0)
        hall_alloc_id = int(post.get('hall_allocation_id') or 0)
        room_id = int(post.get('room_id') or 0)

        # ── Handle Level QR Code Scan Submission ─────────────────────
        if level_id:
            level = request.env['dsl.level'].sudo().browse(level_id)
            if level.exists():
                sh_type = request.env['dsl.sl.type'].sudo().search([('search_code', '=', 'SH')], limit=1)
                vals.update({
                    'sl_type_id': sh_type.id if sh_type else False,
                    'level_id': level.id,
                    'sl_id': level.sl_id.id if level.sl_id else False,
                })
                if room_id:
                    vals['room_id'] = room_id
                if level.complain_responsible_user_ids:
                    vals['responsible_user_ids'] = [(6, 0, level.complain_responsible_user_ids.ids)]

                if hall_alloc_id and _MODEL in request.env:
                    alloc = request.env[_MODEL].sudo().browse(hall_alloc_id)
                    if alloc.exists():
                        vals['allocation_id'] = alloc.id
                        if not room_id and alloc.level_id.id == level.id and alloc.room_id:
                            vals['room_id'] = alloc.room_id.id
                return

        # ── Fallback to Student Hall Allocation ──────────────────────
        super()._prepare_complain_vals(post, student, vals)
        if 'allocation_id' in vals or 'residence_allocation_id' in vals:  # Already handled
            return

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
        if alloc.level_id and alloc.level_id.complain_responsible_user_ids:
            vals['responsible_user_ids'] = [(6, 0, alloc.level_id.complain_responsible_user_ids.ids)]
