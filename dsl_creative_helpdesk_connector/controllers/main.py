# -*- coding: utf-8 -*-
import base64
import logging
from datetime import datetime
from odoo import http, _
from odoo.http import request
from odoo.addons.daffodil_helpdesk_support_extension_online.controllers.main import HelpdeskSupportExtensionPortalController

_logger = logging.getLogger(__name__)


class CreativeHelpdeskSupportConnector(HelpdeskSupportExtensionPortalController):
    """Integrates /support_ticket with Creative International website design and redirects /support."""

    def _company_values(self):
        company = request.env.company.sudo()
        hall_phone = company.phone or ""
        hall_email = company.email or ""
        hall_address = ", ".join(filter(None, [company.street, company.street2, company.city, company.state_id.name, company.country_id.name])) or ""
        emergency_phone = company.phone or ""
        whatsapp = company.mobile or ""
        return {
            "company": company,
            "hall_phone": hall_phone,
            "hall_email": hall_email,
            "hall_address": hall_address,
            "emergency_phone": emergency_phone,
            "whatsapp": whatsapp,
        }

    def _render_submit_form(self, values=None):
        form_values = self._company_values()
        form_values.update({
            'partner_id': request.env.user.partner_id.name or '',
            'user_ids': request.env.user.name or '',
            'email': request.env.user.partner_id.email or '',
            'phone': request.env.user.partner_id.phone or request.env.user.partner_id.mobile or '',
            'student_id': '',
            'room_no': '',
            'seat_no': '',
            'error_message': False,
        })
        if values:
            form_values.update(values)
        return request.render('dsl_creative_helpdesk_connector.submit_support_ticket', form_values)

    @http.route('/support_ticket/thanks', type="http", auth="user", website=True)
    def support_ticket_thanks(self, **post):
        user = request.env.user
        partner_id = user.partner_id

        student_id = post.get('student_id')
        room_no = post.get('room_no')
        seat_no = post.get('seat_no')
        category_id = self._safe_int(post.get('ticket_id'))
        team_id = self._safe_int(post.get('support_team_id'))
        phone = post.get('phone') or partner_id.phone or partner_id.mobile or ''
        name = post.get('name')
        description = post.get('description')

        required_values = {
            'Category': category_id,
            'Team': team_id,
            'Student ID': student_id,
            'Room No': room_no,
            'Phone': phone,
            'Subject': name,
        }
        missing_fields = [label for label, val in required_values.items() if not val]
        if missing_fields:
            return self._render_submit_form({
                'error_message': _("Please fill required fields: %s.") % ', '.join(missing_fields),
                'student_id': student_id or '',
                'room_no': room_no or '',
                'seat_no': seat_no or '',
                'phone': phone,
                'name': name or '',
                'description': description or '',
            })

        user_id = False
        team_leader_id = False
        if team_id:
            support_team_obj = request.env['support.team'].sudo().browse(team_id)
            if support_team_obj.exists():
                user_id = support_team_obj.user_id.id if support_team_obj.user_id else False
                team_leader_id = support_team_obj.team_leader.id if support_team_obj.team_leader else False

        priority = "2" if post.get('priority') in ('true', '1', True, 'on') else "1"
        vals = {
            'name': name,
            'description': description,
            'email_from': partner_id.email or post.get('email_from'),
            'phone': phone,
            'category_id': category_id,
            'priority': priority,
            'partner_id': partner_id.id,
            'date_create': datetime.now(),
            'team_id': team_id,
            'user_id': user_id,
            'team_leader_id': team_leader_id,
            'student_id': student_id,
            'room_no': room_no,
            'seat_no': seat_no,
        }

        support_ticket_obj = request.env['support.ticket'].sudo().create(vals)
        if support_ticket_obj:
            try:
                support_ticket_obj.sudo().message_post(
                    body=_("Your support ticket %s has been received. Our support team will review it shortly.", support_ticket_obj.sequence),
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=partner_id.id,
                )
            except Exception as e:
                _logger.warning("Could not post message on support ticket: %s", e)

        # Handle attachment files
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

        # Send email if template exists
        template = request.env.ref('bi_website_support_ticket.email_template_support_ticket', raise_if_not_found=False)
        if template:
            try:
                template.sudo().send_mail(support_ticket_obj.id, force_send=False)
            except Exception as e:
                _logger.warning("Failed to send support ticket email: %s", e)

        values = self._company_values()
        values.update({
            'data_list': support_ticket_obj
        })
        return request.render("dsl_creative_helpdesk_connector.support_ticket_thank_you", values)

    @http.route(["/support", "/support/"], type="http", auth="public", website=True, sitemap=True)
    def support_page_redirect(self, **kw):
        """Redirects legacy /support route directly to /support_ticket."""
        return request.redirect("/support_ticket")

