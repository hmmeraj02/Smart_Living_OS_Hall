# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Bhagyadev KP (<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
from odoo import http
from odoo.addons.portal.controllers import portal
from odoo.http import request


class TicketPortal(portal.CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        """
        Prepare values for the home portal, including ticket count. Args:
        counters (dict): A dictionary containing counters for various portal
        information. Returns: dict: A dictionary of values for the home portal.
        """
        values = super()._prepare_home_portal_values(counters)
        if 'ticket_count' in counters:
            ticket_count = request.env['ticket.helpdesk'].search_count(
                self._get_tickets_domain()) if request.env[
                'ticket.helpdesk'].check_access_rights(
                'read', raise_exception=False) else 0
            values['ticket_count'] = ticket_count
        return values

    def _get_tickets_domain(self):
        """
        Define the domain for searching tickets related to the current customer.
        Returns:
            list: A list representing the domain for ticket search.
        """
        return [('customer_id', '=', request.env.user.partner_id.id)]

    @http.route(['/my/tickets', '/my/tickets/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_tickets(self, page=1, filter=None, filterby=None, search=None, **kw):
        """
        Route to display the tickets associated with the current customer.
        Returns:
            http.Response: The HTTP response rendering the tickets page.
        """
        partner = request.env.user.partner_id
        active_filter = filter or filterby or kw.get('filter') or 'all'
        search_query = (search or kw.get('search') or '').strip()

        domain = self._get_tickets_domain()
        all_tickets = request.env['ticket.helpdesk'].sudo().search(domain, order='create_date desc, id desc')
        categories = request.env['helpdesk.category'].sudo().search([]) if 'helpdesk.category' in request.env else []
        types = request.env['helpdesk.type'].sudo().search([]) if 'helpdesk.type' in request.env else []

        def is_resolved(t):
            st = (t.stage_id.name or '').lower() if hasattr(t, 'stage_id') and t.stage_id else ''
            return st in ('resolved', 'closed', 'done')

        total_count = len(all_tickets)
        resolved_tickets = [t for t in all_tickets if is_resolved(t)]
        open_tickets = [t for t in all_tickets if not is_resolved(t)]
        resolved_count = len(resolved_tickets)
        open_count = len(open_tickets)

        def is_high_priority(t):
            p = str(getattr(t, 'priority', '1'))
            return p in ('3', '4')

        high_priority_count = len([t for t in all_tickets if is_high_priority(t)])

        if active_filter == 'open':
            tickets = open_tickets
        elif active_filter in ('resolved', 'closed'):
            tickets = resolved_tickets
        else:
            active_filter = 'all'
            tickets = all_tickets

        if search_query:
            q = search_query.lower()
            tickets = [t for t in tickets if (
                q in (t.name or '').lower()
                or q in (t.subject or '').lower()
                or q in (t.description or '').lower()
            )]

        student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if 'dsl.student' in request.env else False
        user_disp_name = partner.name or request.env.user.name or 'Student'
        user_disp_id = (student.student_id_string or student.code) if student else ''
        resolved_avatar_src = ''
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = f"/web/image/dsl.student/{student.id}/picture"
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/image_1920"

        recent_notices = []
        if 'dsl.sl.notice' in request.env:
            try:
                notices = request.env['dsl.sl.notice'].sudo().search(
                    [('active', '=', True)], order='date desc, id desc', limit=5
                )
                for n in notices:
                    recent_notices.append({
                        'id': n.id,
                        'title': n.name,
                        'date': n.date.strftime('%d %b %Y') if n.date else '',
                        'summary': (n.description or '')[:90] + '...' if n.description and len(n.description) > 90 else (n.description or ''),
                    })
            except Exception:
                recent_notices = []

        has_hall_alloc = True
        if 'dsl.sl.allocation.request' in request.env:
            has_hall_alloc = bool(
                student and request.env['dsl.sl.allocation.request'].sudo().search_count([
                    ('student_id', '=', student.id),
                    ('state', '=', 'provost_approved'),
                ])
            )

        values = {
            'default_url':         "/my/tickets",
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'recent_notices':      recent_notices,
            'tickets':             tickets,
            'categories':          categories,
            'types':               types,
            'total_count':         total_count,
            'open_count':          open_count,
            'resolved_count':      resolved_count,
            'high_priority_count': high_priority_count,
            'active_filter':       active_filter,
            'search':              search_query,
            'page_name':           'ticket',
            'has_helpdesk':        True,
            'has_hall_alloc':      has_hall_alloc,
            'error_message':       kw.get('error', ''),
            'success_message':     kw.get('success') == '1',
            'ticket_ref':          kw.get('ticket_ref', ''),
        }

        # If Smart Living core portal view exists, render it; otherwise fallback to odoo_website_helpdesk view
        if request.env['ir.ui.view'].sudo().search([('key', '=', 'dsl_sl_core_portal.portal_user_tickets')], limit=1):
            return request.render("dsl_sl_core_portal.portal_user_tickets", values)
        return request.render("odoo_website_helpdesk.portal_my_tickets", values)

    @http.route(['/my/tickets/<int:id>', '/my/tickets/<int:ticket_id>', '/my/ticket/<int:ticket_id>', '/my/ticket/<int:id>'],
                type='http', auth="public", website=True)
    def portal_tickets_details(self, id=None, ticket_id=None, **kwargs):
        """
        Route to display the details of a specific ticket.
        Args:
            ticket_id (int): The ID of the ticket to be displayed.
        Returns:
            http.Response: The HTTP response rendering the ticket details page.
        """
        tid = id or ticket_id or kwargs.get("id") or kwargs.get("ticket_id")
        if not tid:
            return request.redirect("/my/tickets")

        details = request.env['ticket.helpdesk'].sudo().browse(int(tid))
        if not details.exists():
            return request.redirect("/my/tickets")

        partner = request.env.user.partner_id
        student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if 'dsl.student' in request.env else False
        user_disp_name = partner.name or request.env.user.name or 'Student'
        user_disp_id = (student.student_id_string or student.code) if student else ''
        resolved_avatar_src = ''
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = f"/web/image/dsl.student/{student.id}/picture"
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/image_1920"

        recent_notices = []
        if 'dsl.sl.notice' in request.env:
            try:
                notices = request.env['dsl.sl.notice'].sudo().search(
                    [('active', '=', True)], order='date desc, id desc', limit=5
                )
                for n in notices:
                    recent_notices.append({
                        'id': n.id,
                        'title': n.name,
                        'date': n.date.strftime('%d %b %Y') if n.date else '',
                        'summary': (n.description or '')[:90] + '...' if n.description and len(n.description) > 90 else (n.description or ''),
                    })
            except Exception:
                recent_notices = []

        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'ticket.helpdesk'),
            ('res_id', '=', details.id)
        ])

        data = {
            'page_name':           'ticket',
            'ticket':              details,
            'details':             details,
            'attachments':         attachments,
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'recent_notices':      recent_notices,
        }

        # If Smart Living core portal view exists, render it; otherwise fallback to odoo_website_helpdesk view
        if request.env['ir.ui.view'].sudo().search([('key', '=', 'dsl_sl_core_portal.portal_user_ticket_detail')], limit=1):
            return request.render("dsl_sl_core_portal.portal_user_ticket_detail", data)
        return request.render("odoo_website_helpdesk.portal_ticket_details", data)

    @http.route('/my/tickets/download/<id>', auth='public',
                type='http',
                website=True)
    def ticket_download_portal(self, **kwargs):
        """
        Route to download a PDF version of a specific ticket.
        Args:
            ticket (str): The ID of the ticket to be downloaded.
        Returns:
            http.Response: The HTTP response with the PDF file for download.
        """
        ticket_id = int(kwargs.get('id'))
        data = {
            'help': request.env['ticket.helpdesk'].sudo().browse(ticket_id)}
        report = request.env.ref(
            'odoo_website_helpdesk.report_ticket')
        pdf, _ = report.sudo()._render_qweb_pdf(
            report, res_ids=ticket_id, data=data)
        pdf_http_headers = [('Content-Type', 'application/pdf'),
                            ('Content-Length', len(pdf)),
                            ('Content-Disposition',
                             'attachment; filename="Helpdesk Ticket.pdf"')]
        return request.make_response(pdf, headers=pdf_http_headers)
