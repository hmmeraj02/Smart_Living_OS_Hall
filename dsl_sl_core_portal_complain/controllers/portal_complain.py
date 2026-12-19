# -*- coding: utf-8 -*-
import base64
from datetime import date
from odoo import http
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController


class ComplainPortalController(SlCorePortalController):
    """
    Base portal controller for student complaint submission and history.

    Handles all three complaint routes:
      GET  /my/complaints              — complaint list
      GET  /my/complaint/new           — unified new complaint form
      POST /my/complaint/new/submit    — create complaint (auto-detects hall/residence)
      GET  /my/complaint/<id>          — complaint detail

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

    def _get_complain_categories(self):
        return request.env['dsl.sl.core.complain.category'].sudo().search([], order='name')

    def _get_user_complaints(self):
        return request.env['dsl.sl.core.complain'].sudo().search(
            [('user_id', '=', request.env.user.id)], order='id desc'
        )

    # ─────────────────────────────────────────────────────────────────
    # Complaint List
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/complaints'], type='http', auth='user', website=True)
    def complaint_list(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        partner = request.env.user.partner_id
        complaints = self._get_user_complaints()
        return request.render(
            'dsl_sl_core_portal_complain.portal_complain_list',
            {
                'partner': partner,
                'complaints': complaints,
                'complaint_count': len(complaints),
                'page_name': 'sl_complaints',
            }
        )

    # ─────────────────────────────────────────────────────────────────
    # New Complaint  —  GET
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/complaint/new'], type='http', auth='user', website=True)
    def complaint_new(self, **kwargs):
        partner = request.env.user.partner_id
        student = self._get_student()
        if not partner.sl_partner_type and not student:
            return request.redirect('/my')

        categories = self._get_complain_categories()

        # Handle level QR code scanning
        scanned_level = None
        level_id = kwargs.get('level_id')
        if level_id:
            try:
                lvl = request.env['dsl.level'].sudo().browse(int(level_id))
                if lvl.exists():
                    scanned_level = lvl
            except (ValueError, TypeError):
                pass

        return request.render(
            'dsl_sl_core_portal_complain.portal_complain_new',
            {
                'partner': partner,
                'student': student,
                'categories': categories,
                'scanned_level': scanned_level,
                'page_name': 'sl_complaints',
                'error': kwargs.get('error', ''),
            }
        )

    def _prepare_complain_vals(self, post, student, vals):
        """Hook for submodules to extend vals with allocation data.
        Submodules call super() first, then handle their own allocation.
        Base implementation handles scanned QR level or optional manual location inputs."""
        if 'sl_id' in vals and 'level_id' in vals:
            return

        level_id = int(post.get('level_id') or 0)
        manual_sl_id = int(post.get('sl_id') or 0)
        manual_room_id = int(post.get('room_id') or 0)

        if level_id:
            lvl = request.env['dsl.level'].sudo().browse(level_id)
            if lvl.exists():
                vals['level_id'] = lvl.id
                if not vals.get('sl_id') and lvl.sl_id:
                    vals['sl_id'] = lvl.sl_id.id
                if lvl.complain_responsible_user_ids and 'responsible_user_ids' not in vals:
                    vals['responsible_user_ids'] = [(6, 0, lvl.complain_responsible_user_ids.ids)]

        if manual_sl_id and not vals.get('sl_id'):
            vals['sl_id'] = manual_sl_id
        if manual_room_id and not vals.get('room_id'):
            vals['room_id'] = manual_room_id

    # ─────────────────────────────────────────────────────────────────
    # New Complaint  —  POST
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/complaint/new/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def complaint_new_submit(self, **post):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        name = (post.get('name') or '').strip()
        complain_body = (post.get('complain_body') or '').strip()
        category_id = int(post.get('category_id') or 0)

        if not name or not complain_body or not category_id:
            return request.redirect('/my/complaint/new?error=Please+fill+all+required+fields.')

        student = self._get_student()
        vals = {
            'name': name,
            'complain_body': complain_body,
            'complain_category_id': category_id,
            'complain_date': date.today(),
            'user_id': request.env.user.id,
        }
        if student:
            vals['student_id'] = student.id

        # ── Let submodules extend vals based on post data ──
        self._prepare_complain_vals(post, student, vals)

        try:
            complaint = request.env['dsl.sl.core.complain'].sudo().create(vals)

            # ── Attachments ───────────────────────────────────────────
            files = request.httprequest.files.getlist('attachments')
            for f in files:
                if f and f.filename:
                    file_data = f.read()
                    if file_data:  # skip empty selections
                        request.env['ir.attachment'].sudo().create({
                            'name': f.filename,
                            'datas': base64.b64encode(file_data),
                            'res_model': 'dsl.sl.core.complain',
                            'res_id': complaint.id,
                            'mimetype': f.content_type or 'application/octet-stream',
                        })

            return request.redirect('/my/complaint/%d' % complaint.id)
        except Exception as e:
            error_msg = str(e)[:120].replace(' ', '+')
            return request.redirect('/my/complaint/new?error=%s' % error_msg)

    # ─────────────────────────────────────────────────────────────────
    # Complaint Detail
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/complaint/<int:complaint_id>'], type='http', auth='user', website=True)
    def complaint_detail(self, complaint_id, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        partner = request.env.user.partner_id
        complaint = request.env['dsl.sl.core.complain'].sudo().browse(complaint_id)
        if not complaint.exists() or complaint.user_id.id != request.env.user.id:
            return request.redirect('/my/complaints')
        # Fetch attachments directly — avoids relying on a model-level attachment_ids field
        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'dsl.sl.core.complain'),
            ('res_id', '=', complaint_id),
        ])
        return request.render(
            'dsl_sl_core_portal_complain.portal_complain_detail',
            {
                'partner': partner,
                'complaint': complaint,
                'attachments': attachments,
                'page_name': 'sl_complaints',
            }
        )
