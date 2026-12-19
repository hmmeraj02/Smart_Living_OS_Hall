# -*- coding: utf-8 -*-
from odoo import http, fields
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController


class SlNoticePortalController(SlCorePortalController):
    """
    Portal controller for Smart Living Notices.

    Routes:
      GET  /my/sl/notices            — notice list (published, within date, user is target)
      GET  /my/sl/notice/<id>        — notice detail with attachments

    The dashboard notice count is injected by overriding home().
    """

    # ─────────────────────────────────────────────────────────────────
    # Helper — fetch eligible notices for the current user
    # ─────────────────────────────────────────────────────────────────
    def _get_eligible_notices(self):
        """Return all published notices visible to the current user and within date range."""
        user = request.env.user
        today = fields.Date.today()

        all_published = request.env['dsl.sl.core.notice'].sudo().search([
            ('is_published', '=', True),
            ('from_date', '<=', today),
            ('to_date', '>=', today),
        ], order='id desc')

        return all_published.filtered(lambda n: user in n._get_target_users())

    # ─────────────────────────────────────────────────────────────────
    # Dashboard — inject notice count into qcontext
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my', '/my/home'], type='http', auth='user', website=True)
    def home(self, **kwargs):
        response = super().home(**kwargs)
        if hasattr(response, 'qcontext') and response.qcontext is not None:
            if request.env.user.partner_id.sl_partner_type:
                try:
                    notices = self._get_eligible_notices()
                    response.qcontext['sl_notice_count'] = len(notices)
                    response.qcontext['sl_notices_recent'] = notices[:3]
                except Exception:
                    response.qcontext['sl_notice_count'] = 0
                    response.qcontext['sl_notices_recent'] = []
        return response

    # ─────────────────────────────────────────────────────────────────
    # Notice List
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/notices'], type='http', auth='user', website=True)
    def sl_notice_list(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        notices = self._get_eligible_notices()

        # Pre-compute plain-text previews (safe, no QWeb filter issues)
        import re
        def _strip_html(html):
            if not html:
                return ''
            text = re.sub(r'<[^>]+>', ' ', str(html))
            text = re.sub(r'\s+', ' ', text).strip()
            return text[:160] + '…' if len(text) > 160 else text

        notices_data = [{
            'record': n,
            'preview': _strip_html(n.description),
        } for n in notices]

        return request.render('dsl_sl_notice_portal.portal_sl_notice_list', {
            'notices': notices,
            'notices_data': notices_data,
            'notice_count': len(notices),
            'today': fields.Date.today(),
            'page_name': 'sl_notices',
            'partner': request.env.user.partner_id,
        })

    # ─────────────────────────────────────────────────────────────────
    # Notice Detail
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/notice/<int:notice_id>'], type='http', auth='user', website=True)
    def sl_notice_detail(self, notice_id, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        today = fields.Date.today()
        notice = request.env['dsl.sl.core.notice'].sudo().search([
            ('id', '=', notice_id),
            ('is_published', '=', True),
            ('from_date', '<=', today),
            ('to_date', '>=', today),
        ], limit=1)

        user = request.env.user
        if not notice or user not in notice._get_target_users():
            return request.redirect('/my/sl/notices')

        attachments = notice.attachment_ids.sudo()

        return request.render('dsl_sl_notice_portal.portal_sl_notice_detail', {
            'notice': notice,
            'attachments': attachments,
            'today': today,
            'page_name': 'sl_notices',
            'partner': request.env.user.partner_id,
        })
