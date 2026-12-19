# -*- coding: utf-8 -*-
import base64
from datetime import date
from odoo import http
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController


class RequisitionPortalController(SlCorePortalController):
    """
    Base portal controller for student requisition submission and history.

    Routes:
      GET  /my/requisitions             — requisition list
      GET  /my/requisition/new          — unified new requisition form
      POST /my/requisition/new/submit   — create requisition + lines
      GET  /my/requisition/<id>         — requisition detail

    Hall and Residence modules only inject template fields and register
    their allocation hooks via the class-level registries below.
    """

    # No class-level registries anymore.
    # Hall and Residence modules extend this controller using standard Odoo OOP.

    # ─────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────
    def _is_sl_user(self):
        """Return True for any partner with sl_partner_type set.

        Allocation sub-modules may still populate hall/residence data on the
        form when a student record + allocation exist, but access is not gated
        on having an allocation.
        """
        return bool(request.env.user.partner_id.sl_partner_type)

    # Keep _is_student as an alias so sub-modules that override it still work
    def _is_student(self):
        return self._is_sl_user()

    def _get_student(self):
        return request.env['dsl.student'].sudo().search(
            [('partner_id', '=', request.env.user.partner_id.id)], limit=1
        )

    def _get_sl_products(self):
        """Return all SL-tagged products available for requisition."""
        return request.env['product.product'].sudo().search(
            [('is_sl_product', '=', True)], order='name'
        )

    def _get_user_requisitions(self):
        return request.env['dsl.sl.core.requisition'].sudo().search(
            [('user_id', '=', request.env.user.id)], order='id desc'
        )

    # ─────────────────────────────────────────────────────────────────
    # Requisition List
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/requisitions'], type='http', auth='user', website=True)
    def requisition_list(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        partner = request.env.user.partner_id
        requisitions = self._get_user_requisitions()
        return request.render(
            'dsl_sl_core_portal_requisition.portal_requisition_list',
            {
                'partner': partner,
                'requisitions': requisitions,
                'requisition_count': len(requisitions),
                'page_name': 'sl_requisitions',
            }
        )

    # ─────────────────────────────────────────────────────────────────
    # New Requisition  —  GET
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/requisition/new'], type='http', auth='user', website=True)
    def requisition_new(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        partner = request.env.user.partner_id
        student = self._get_student()
        products = self._get_sl_products()
        
        return request.render(
            'dsl_sl_core_portal_requisition.portal_requisition_new',
            {
                'partner': partner,
                'student': student,
                'products': products,
                'page_name': 'sl_requisitions',
                'error': kwargs.get('error', ''),
            }
        )

    def _prepare_requisition_vals(self, post, student, vals):
        """Hook for submodules to extend vals with allocation data.
        Submodules call super() first, then handle their own allocation.
        Base implementation handles optional manual location inputs only
        when no allocation is being used."""
        if 'allocation_id' in vals or 'residence_allocation_id' in vals:
            return  # Already handled by a submodule
        # Only apply manual location when no allocation ID was submitted
        if post.get('hall_allocation_id') or post.get('residence_allocation_id'):
            return
        manual_sl_id    = int(post.get('sl_id') or 0)
        manual_level_id = int(post.get('level_id') or 0)
        manual_room_id  = int(post.get('room_id') or 0)
        if manual_sl_id:
            vals['sl_id'] = manual_sl_id
        if manual_level_id:
            vals['level_id'] = manual_level_id
        if manual_room_id:
            vals['room_id'] = manual_room_id

    # ─────────────────────────────────────────────────────────────────
    # New Requisition  —  POST
    # Auto-detects hall allocation → SL Type SH
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/requisition/new/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def requisition_new_submit(self, **post):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        name = (post.get('name') or '').strip()

        if not name:
            return request.redirect('/my/requisition/new?error=Please+fill+all+required+fields.')

        student = self._get_student()
        vals = {
            'name': name,
            'note': (post.get('note') or '').strip() or False,
            'requisition_date': date.today(),
            'user_id': request.env.user.id,
        }

        if student:
            vals['student_id'] = student.id

        # ── Let submodules extend vals based on post data ──
        self._prepare_requisition_vals(post, student, vals)

        # ── Line items ────────────────────────────────────────────
        product_ids  = request.httprequest.form.getlist('product_id')
        quantities   = request.httprequest.form.getlist('quantity')
        line_notes   = request.httprequest.form.getlist('line_note')

        # Filter out blank lines (no product selected)
        lines = []
        for pid, qty, lnote in zip(product_ids, quantities, line_notes):
            pid = int(pid) if pid else 0
            if pid:
                try:
                    qty_val = float(qty) if qty else 1.0
                except ValueError:
                    qty_val = 1.0
                lines.append({'product_id': pid, 'quantity': qty_val, 'note': lnote or ''})

        if not lines:
            return request.redirect(
                '/my/requisition/new?error=Please+add+at+least+one+product+line.'
            )

        # ── Allocation POST handlers (registered by sub-modules) ──────────
        # Handled by _prepare_requisition_vals hook now.

        try:
            requisition = request.env['dsl.sl.core.requisition'].sudo().create(vals)

            # ── Create lines ───────────────────────────────────────
            for line in lines:
                request.env['dsl.sl.core.requisition.line'].sudo().create({
                    'requisition_id': requisition.id,
                    'product_id': line['product_id'],
                    'quantity': line['quantity'],
                    'note': line['note'],
                })

            # ── Attachments ────────────────────────────────────────
            files = request.httprequest.files.getlist('attachments')
            for f in files:
                if f and f.filename:
                    file_data = f.read()
                    if file_data:
                        request.env['ir.attachment'].sudo().create({
                            'name': f.filename,
                            'datas': base64.b64encode(file_data),
                            'res_model': 'dsl.sl.core.requisition',
                            'res_id': requisition.id,
                            'mimetype': f.content_type or 'application/octet-stream',
                        })

            return request.redirect('/my/requisition/%d' % requisition.id)
        except Exception as e:
            error_msg = str(e)[:120].replace(' ', '+')
            return request.redirect('/my/requisition/new?error=%s' % error_msg)

    # ─────────────────────────────────────────────────────────────────
    # Requisition Detail
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/requisition/<int:requisition_id>'], type='http', auth='user', website=True)
    def requisition_detail(self, requisition_id, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        partner = request.env.user.partner_id
        requisition = request.env['dsl.sl.core.requisition'].sudo().browse(requisition_id)
        if not requisition.exists() or requisition.user_id.id != request.env.user.id:
            return request.redirect('/my/requisitions')
        # Fetch attachments directly — model does not expose attachment_ids field
        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'dsl.sl.core.requisition'),
            ('res_id', '=', requisition_id),
        ])
        return request.render(
            'dsl_sl_core_portal_requisition.portal_requisition_detail',
            {
                'partner': partner,
                'requisition': requisition,
                'attachments': attachments,
                'page_name': 'sl_requisitions',
            }
        )
