# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.
import werkzeug
import json
import base64

import odoo.http as http
from odoo.http import request
from odoo import SUPERUSER_ID
from datetime import datetime, timedelta, time
import logging
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
import odoo.http as http

_logger = logging.getLogger(__name__)

class SupportTicket(CustomerPortal):

    def _ticket_owner_domain(self):
        partner = request.env.user.partner_id
        return ['|', ('partner_id', '=', partner.id), ('user_id', '=', request.env.user.id)]

    def _get_owned_ticket(self, ticket_id):
        return request.env['support.ticket'].sudo().search(
            [('id', '=', ticket_id)] + self._ticket_owner_domain(),
            limit=1
        )

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'ticket_count' in counters:
            values['ticket_count'] = request.env['support.ticket'].search_count(self._ticket_owner_domain())
        return values

    def _prepare_portal_layout_values(self):
        values = super(SupportTicket, self)._prepare_portal_layout_values()
        support_ticket = request.env['support.ticket']
        ticket_count = support_ticket.search_count(self._ticket_owner_domain())
        values.update({
            'ticket_count': ticket_count,
        })
        return values
        
    @http.route(['/my/ticket', '/my/ticket/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_ticket(self, page=1, date_begin=None, date_end=None, sortby=None, **kw):
        values = self._prepare_portal_layout_values()
        support_ticket = request.env['support.ticket']

        domain = self._ticket_owner_domain()
        archive_groups = self._get_archive_groups('support.ticket', domain)
        # count for pager
        ticket_count = support_ticket.search_count(domain)
        # make pager
        pager = portal_pager(
            url="/my/ticket",
            total=ticket_count,
            page=page,
            step=self._items_per_page
        )
        # search the count to display, according to the pager data
        supports = support_ticket.search(domain, order='date_create desc, id desc', limit=self._items_per_page, offset=pager['offset'])
        request.session['my_ticket_history'] = supports.ids[:100]

        values.update({
            'supports': supports.sudo(),
            'page_name': 'ticket',
            'pager': pager,
            'archive_groups': archive_groups,
            'default_url': '/my/ticket',
        })
        return request.render("bi_website_support_ticket.portal_my_ticket", values)
        
        
    @http.route('/support_ticket', type="http", auth="user", website=True)
    def submit_support_ticket(self, **kw):
        """Lets registered users submit a support ticket."""
        name = http.request.env.user.name
        customer = http.request.env.user.partner_id.name
        email = http.request.env.user.partner_id.email
        phone = http.request.env.user.partner_id.phone
        values = {'partner_id' : customer,'user_ids': name,'email':email,'phone':phone,'error_message': False,}
        
        return http.request.render('bi_website_support_ticket.submit_support_ticket', values)
    
    @http.route('/support_ticket/thanks', type="http", auth="user", website=True)
    def support_ticket_thanks(self, **post):
        """Displays a thank you page after the user submits a support ticket"""
        partner_brw = request.env['res.users'].sudo().browse(request._uid)
        partner_id = partner_brw.partner_id

        Attachments = request.env['ir.attachment']
        upload_file = post.get('upload')

        
        try:
            ticket_type_id = int(post.get('ticket_id') or 0)
            support_team_id = int(post.get('support_team_id') or 0)
        except (TypeError, ValueError):
            ticket_type_id = False
            support_team_id = False
        if not ticket_type_id or not support_team_id or not post.get('name') or not post.get('phone'):
            values = {
                'partner_id': partner_id.name,
                'user_ids': request.env.user.name,
                'email': partner_id.email,
                'phone': post.get('phone') or partner_id.phone,
                'error_message': 'Please fill all required fields before submitting a support ticket.',
            }
            return http.request.render('bi_website_support_ticket.submit_support_ticket', values)

        if not support_team_id:
            support_team_obj = False
            user_id = False
            team_leader_id = False
        else:
            support_team_obj = request.env['support.team'].sudo().browse(support_team_id)
            user_id = support_team_obj.user_id.id
            team_leader_id = support_team_obj.user_id.id


        category_list = []
        category_list.append(ticket_type_id)

        support_team_list = []
        support_team_list.append(support_team_id)

        name = post.get('name')
        description = post.get('description')
        email_from = partner_id.email or post.get('email_from')
        phone = partner_id.phone or post.get('phone')
        # category = int(post['ticket_id'])
        priority = post['priority']
        date_create = datetime.now()
        # support_team_id = int(post['support_team_id'])
        
        # vals = {
        #         'name':name,
        #         'description':description,
        #         'email_from': email_from,
        #         'phone': phone,
        #         'category': category,
        #         'priority' : priority,
        #         'partner_id': partner_brw.partner_id.id,
        #         'date_create' : date_create,
        #         'support_team_id' : support_team_id or False,
        #         'user_id' : user_id or False,
        #         'team_leader_id' : team_leader_id or False,
        #         }
        vals = {
            'name': name,
            'description': description,
            'email_from': email_from,
            'phone': phone,
            'category': [(6, 0, [ticket_type_id])] if ticket_type_id else False,
            'priority': priority,
            'partner_id': partner_id.id,
            'date_create': date_create,
            'support_team_id': [(6, 0, [support_team_id])] if support_team_id else False,
            'user_id': user_id or False,
            'team_leader_id': team_leader_id or False,
        }

        support_ticket_obj = request.env['support.ticket'].sudo().create(vals)
        if upload_file and getattr(upload_file, 'filename', None):
            try:
                Attachments.sudo().create({
                    'type': 'binary',
                    'datas': base64.b64encode(upload_file.read()),
                    'name': upload_file.filename,
                    'public': True,
                    'res_model': 'support.ticket',
                    'res_id': support_ticket_obj.id,
                    'support_ticket_id': support_ticket_obj.id,
                })
            except Exception as e:
                _logger.warning("Could not attach uploaded file: %s", e)

        template = request.env.ref('bi_website_support_ticket.email_template_support_ticket', raise_if_not_found=False)
        if template:
            try:
                template.sudo().send_mail(support_ticket_obj.id, force_send=False)
            except Exception as e:
                _logger.warning("Failed to send support ticket email: %s", e)

        return request.render("bi_website_support_ticket.support_thank_you", {
            'data_list': support_ticket_obj,
        })
    
    @http.route('/ticket/view', type="http", auth="user", website=True)
    def ticket_view_list(self, **kw):
        """Displays a list of ticket owned by the logged in user"""
        return http.request.render('bi_website_support_ticket.ticket_view_list')
    
    @http.route(['/ticket/view/detail/<model("support.ticket"):ticket>'],type='http',auth="user",website=True)
    def support_ticket_view(self, ticket, category='', search='', **kwargs):
        ticket = self._get_owned_ticket(ticket.id)
        if not ticket:
            raise werkzeug.exceptions.NotFound()
        access_token = ticket._portal_ensure_token()

        return http.request.render('bi_website_support_ticket.support_ticket_view',{
            'ticket_data_list': ticket,
            'access_token': access_token,
            'token': access_token,
        }) 

    @http.route(['/ticket/message'],type='http',auth="user",website=True)
    def ticket_message(self, **post):
        raise werkzeug.exceptions.Forbidden()
        
    @http.route(['/ticket/comment/<model("support.ticket"):ticket>'],type='http',auth="user",website=True)
    def ticket_comment_page(self, ticket,**post):  
        raise werkzeug.exceptions.Forbidden()
     
    @http.route(['/support_ticket/comment/send'],type='http',auth="user",website=True)
    def ticket_comment(self, **post):
        raise werkzeug.exceptions.Forbidden()
              
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
