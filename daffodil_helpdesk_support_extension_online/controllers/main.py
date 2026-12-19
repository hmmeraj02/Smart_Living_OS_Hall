# -*- coding: utf-8 -*-
import json
import base64
import logging
from datetime import datetime

from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.bi_website_support_ticket.controllers.main import SupportTicket

_logger = logging.getLogger(__name__)


class HelpdeskSupportExtensionPortalController(SupportTicket):

    def _json_response(self, data):
        return request.make_response(
            json.dumps(data),
            headers=[('Content-Type', 'application/json')]
        )

    def _safe_int(self, value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return False

    def _render_submit_form(self, values=None):
        form_values = {
            'partner_id': request.env.user.partner_id.name or '',
            'user_ids': request.env.user.name or '',
            'email': request.env.user.partner_id.email or '',
            'phone': request.env.user.partner_id.phone or '',
            'student_id': '',
            'room_no': '',
            'seat_no': '',
            'error_message': False,
        }
        if values:
            form_values.update(values)
        return request.render('daffodil_helpdesk_support_extension_online.submit_support_ticket_extension', form_values)

    # On Change Functions
    @http.route('/get/category_wise_helpdesk_team', website=True, auth='public', type='http', csrf=False, methods=['POST', 'GET'])
    def get_category_wise_helpdesk_team(self, **kw):
        category_id = kw.get('types')
        team_list = []
        if category_id:
            teams = request.env['support.team'].sudo().search([('support_ticket_type_ids', '=', self._safe_int(category_id))])
            if teams:
                parent_ids = teams.mapped('parent_team_id.id')
                for team in teams:
                    if team.id not in parent_ids:
                        team_list.append({
                            'id': team.id,
                            'name': team.name
                        })
        return self._json_response(team_list)

    @http.route('/get/team_wise_category', website=True, auth='public', type='http', csrf=False, methods=['POST', 'GET'])
    def get_team_wise_category(self, **kw):
        team_id = kw.get('types')
        category_list = []
        if team_id:
            categories = request.env['support.ticket.type'].sudo().search([('support_team_ids', '=', self._safe_int(team_id))])
            if categories:
                for category in categories:
                    category_list.append({
                        'id': category.id,
                        'name': category.name
                    })
        return self._json_response(category_list)

    @http.route('/get/reload_categories', website=True, auth='public', type='http', csrf=False, methods=['POST', 'GET'])
    def reload_category(self, **kw):
        category_list = []
        categories = request.env['support.ticket.type'].sudo().search([])
        for category in categories:
            category_list.append({
                'id': category.id,
                'name': category.name
            })
        return self._json_response(category_list)

    @http.route('/get/reload_teams', website=True, auth='public', type='http', csrf=False, methods=['POST', 'GET'])
    def reload_teams(self, **kw):
        team_list = []
        teams = request.env['support.team'].sudo().search([])
        parent_ids = teams.mapped('parent_team_id.id')
        for team in teams:
            if team.id not in parent_ids:
                team_list.append({
                    'id': team.id,
                    'name': team.name
                })
        return self._json_response(team_list)

    @http.route('/support_ticket', type="http", auth="user", website=True)
    def submit_support_ticket(self, **kw):
        """Lets registered users submit a support ticket."""
        user = request.env.user
        name = user.name
        customer = user.partner_id.name
        email = user.partner_id.email or ''
        phone = user.partner_id.phone or user.partner_id.mobile or ''

        student_id = ''
        room_no = ''
        seat_no = ''

        if user.id:
            # Query dsl.student if available in the system
            if 'dsl.student' in request.env:
                student = request.env['dsl.student'].sudo().search([('user_id', '=', user.id)], limit=1)
                if student:
                    student_id = student.student_id_string or student.code or ''
                    phone = student.phone or student.mobile or phone
                    email = student.email or email
                    if 'dsl.sl.allocation.request' in request.env:
                        allocation = request.env['dsl.sl.allocation.request'].sudo().search([
                            ('student_id', '=', student.id),
                            ('state', 'in', ['provost_approved', 'submitted', 'sl_recommended', 'accounts_recommended'])
                        ], order='id desc', limit=1)
                        if allocation and allocation.room_id:
                            room_no = allocation.room_id.name or ''

        values = {
            'partner_id': customer,
            'user_ids': name,
            'email': email,
            'phone': phone,
            'student_id': student_id,
            'room_no': room_no,
            'seat_no': seat_no,
        }
        return self._render_submit_form(values)

    @http.route('/support_ticket/thanks', type="http", auth="user", website=True)
    def support_ticket_thanks(self, **post):
        """Processes support ticket submission and renders thank you page."""
        user = request.env.user
        partner_id = user.partner_id

        upload_file = post.get('upload')
        category_id = self._safe_int(post.get('ticket_id'))
        team_id = self._safe_int(post.get('support_team_id'))
        required_values = {
            'Category': category_id,
            'Team': team_id,
            'ID': post.get('student_id'),
            'Room No': post.get('room_no'),
            'Mobile': post.get('phone'),
            'Subject': post.get('name'),
        }
        missing_fields = [label for label, value in required_values.items() if not value]
        if missing_fields:
            return self._render_submit_form({
                'error_message': 'Please fill required fields: %s.' % ', '.join(missing_fields),
                'student_id': post.get('student_id') or '',
                'room_no': post.get('room_no') or '',
                'seat_no': post.get('seat_no') or '',
                'phone': post.get('phone') or partner_id.phone,
                'name': post.get('name') or '',
                'description': post.get('description') or '',
            })

        user_id = False
        team_leader_id = False
        if team_id:
            support_team_obj = request.env['support.team'].sudo().browse(team_id)
            if support_team_obj.exists():
                user_id = support_team_obj.user_id.id if support_team_obj.user_id else False
                team_leader_id = support_team_obj.team_leader.id if support_team_obj.team_leader else False

        priority = "2" if post.get('priority') in ('true', '1', True) else "1"
        vals = {
            'name': post.get('name'),
            'description': post.get('description'),
            'email_from': partner_id.email or post.get('email_from'),
            'phone': post.get('phone') or partner_id.phone,
            'category_id': category_id,
            'priority': priority,
            'partner_id': partner_id.id,
            'date_create': datetime.now(),
            'team_id': team_id,
            'user_id': user_id,
            'team_leader_id': team_leader_id,
            'student_id': post.get('student_id'),
            'room_no': post.get('room_no'),
            'seat_no': post.get('seat_no'),
        }

        support_ticket_obj = request.env['support.ticket'].sudo().create(vals)
        try:
            support_ticket_obj.sudo().message_post(
                body=_("Your support ticket %s has been received. Our support team will review it shortly.", support_ticket_obj.sequence),
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=partner_id.id,
            )
        except Exception as e:
            _logger.warning("Could not post message on support ticket: %s", e)

        upload_files = request.httprequest.files.getlist('upload')
        for upload_file in upload_files:
            if upload_file and getattr(upload_file, 'filename', None):
                try:
                    request.env['ir.attachment'].sudo().create({
                        'name': upload_file.filename,
                        'type': 'binary',
                        'datas': base64.b64encode(upload_file.read()),
                        'res_model': 'support.ticket',
                        'res_id': support_ticket_obj.id,
                        'support_ticket_id': support_ticket_obj.id,
                    })
                except Exception as e:
                    _logger.warning("Failed to create attachment: %s", e)

        template = request.env.ref('bi_website_support_ticket.email_template_support_ticket', raise_if_not_found=False)
        if template:
            try:
                template.sudo().send_mail(support_ticket_obj.id, force_send=False)
            except Exception as e:
                _logger.warning("Failed to send support ticket email: %s", e)

        values = {
            'data_list': support_ticket_obj
        }
        return request.render("bi_website_support_ticket.support_thank_you", values)
