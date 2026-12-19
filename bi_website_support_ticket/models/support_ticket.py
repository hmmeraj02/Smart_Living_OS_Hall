# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, SUPERUSER_ID, _
from datetime import datetime, timedelta
from decimal import Decimal
from odoo.exceptions import UserError, ValidationError, AccessError
from odoo.tools.safe_eval import safe_eval

import logging
_logger = logging.getLogger(__name__)


class support_ticket(models.Model):

    _name = "support.ticket" 
    _inherit = ['portal.mixin', 'rating.mixin', 'mail.activity.mixin', 'utm.mixin', 'mail.thread']
    _order = 'date_create desc, id desc'
    _description = "Support Ticket"     
    
    def set_to_close(self):
        stage_obj = self.env['support.stage'].search([('name','=','Closed')])
        a = self.write({'stage_id':stage_obj.id,'is_ticket_closed':True,'date_close':datetime.now()})
        return a
        
    def set_to_reset(self):
        stage_obj = self.env['support.stage'].search([('name','=','New')])
        a = self.write({'stage_id':stage_obj.id,'is_ticket_closed':False})
        return a        
        
    @api.model 
    def default_get(self, flds): 
        result = super(support_ticket, self).default_get(flds)
        stage_nxt1 = self.env.ref('bi_website_support_ticket.support_stage', raise_if_not_found=False) 
        result['stage_id'] = stage_nxt1.id if stage_nxt1 else False
        result['is_ticket_closed'] = False
        return result
        
    def stage_find(self):
        return self.env['support.stage'].search([], limit=1).id
            
    def _get_attachment_count(self):
        for ticket in self:
            attachment_ids = self.env['ir.attachment'].search([('support_ticket_id','=',ticket.id)])
            ticket.attachment_count = len(attachment_ids)
        
    def attachment_on_support_ticket_button(self):
        self.ensure_one()
        return {
            'name': 'Attachment.Details',
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'ir.attachment',
            'domain': [('support_ticket_id', '=', self.id)],
        }
    
    def _get_invoice_count(self):
        for ticket in self:
            invoice_ids = self.env['account.move'].search([('invoice_support_ticket_id','=',ticket.id)])
            ticket.invoice_count = len(invoice_ids)
        
    def invoice_button(self):
        self.ensure_one()
        return {
            'name': 'Invoice',
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('invoice_support_ticket_id', '=', self.id)],
        }
            
    def _active_ticket(self):
        for s_id in self:
            ticket_ids = self.env['project.task'].search([('ticket_id','=',s_id.id)])
            count = len(ticket_ids)
            s_id.task_count = count
        return
        
    def task(self):
        ticket = {}
        task_obj = self.env['project.task']
        ticket_ids = task_obj.search([('ticket_id','=',self.id)])
        ticket1 = []
        for ticket_id in ticket_ids:
            ticket1.append(ticket_id.id)
        if ticket_ids:
            ticket = self.env.ref('project.action_view_task').read()[0]
            ticket['domain'] = [('id', 'in', ticket1)]
        return ticket
        
    def _get_avg_ticket_rating(self):
        for review_obj in self:
            avg_ticket_rating = 0.0
            total_messages = len( [x.id for x in review_obj.reviews_ids if x.message_rate > 0] )
            if total_messages > 0:
                total_rate = sum( [x.message_rate for x in review_obj.reviews_ids] )
                avg_ticket_rating = Decimal( total_rate ) / Decimal( total_messages )
            review_obj.avg_ticket_rating = avg_ticket_rating
            
    @api.onchange('support_team_id')
    def onchange_team_id(self):
        res = {}
        if self.support_team_id:
            res = {'user_id': self.support_team_id.user_id,'team_leader_id':self.support_team_id.team_leader}
        return {'value': res}

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        res = {}
        if self.partner_id:
            res = {'phone': self.partner_id.phone,'email_from':self.partner_id.email}
        return {'value': res}
        
    def change_level(self):
        val = {}
        healdesk_team_id = self.support_team_id
        if healdesk_team_id.parent_team_id:
            parent_team = healdesk_team_id.parent_team_id
            val = {
                    'user_id' : parent_team.user_id,
                    'level' : parent_team.level,
                    'parent_team_id' : parent_team.parent_team_id,
                    'team_leader' : parent_team.team_leader
            }
            healdesk_team_id.update(val)
            self.user_id = val['user_id']
            self.team_leader_id = val['team_leader']
        else:
            raise UserError(_('You are already in Parent Team...!!'))
        return


    def create_invoice(self):
        account_invoice_obj = self.env['account.move']
        support_invoice_obj = self.env['support.invoice']
        lines = []

        if not self.invoice_option:
            raise UserError(_('Please select Invoice Policy...'))
        else:

            if self.invoice_option == "manual":
                    for inv_line in self.support_invoice_id:
                        lines.append((0,0,{
                                        'product_uom_id': inv_line.uom_id.id,
                                        'name': inv_line.name,
                                        'partner_id':self.partner_id.id,
                                        'quantity':inv_line.quantity,
                                        'price_unit':inv_line.price_unit,
                                        }))
            elif self.invoice_option == "timesheet": 
                if not self.emp_timesheet_cost:
                    raise UserError(_('Please select Timesheet Cost...'))
                else:
                    if not self.timesheet_ids:
                        raise UserError(_('Please Add Employee Timesheet...'))
                    else:
                        if self.emp_timesheet_cost == "employee_cost":
                            for emp_timesheet_id in self.timesheet_ids:
                                lines.append((0,0,{
                                                'product_uom_id': emp_timesheet_id.product_uom_id.id,
                                                'name': emp_timesheet_id.name,
                                                'partner_id':self.partner_id.id,
                                                'quantity':emp_timesheet_id.unit_amount,
                                                'price_unit':emp_timesheet_id.employee_id.timesheet_cost,
                                                }))
                        else:
                            for emp_timesheet_id in self.timesheet_ids:
                                lines.append((0,0,{
                                                'product_uom_id': emp_timesheet_id.product_uom_id.id,
                                                'name': emp_timesheet_id.name,
                                                'partner_id':self.partner_id.id,
                                                'quantity':emp_timesheet_id.unit_amount,
                                                'price_unit':self.manual_cost,
                                                }))                        
            invoice_vals = {
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'currency_id': self.partner_id.currency_id.id,
            'invoice_support_ticket_id':self.id,
            'invoice_line_ids': lines,
            }

            res = self.env['account.move'].create(invoice_vals)
            if res.invoice_support_ticket_id:
                res.invoice_support_ticket_id.write({'invoice_id': res.id})

        return
    
    def _is_assigned_support_ticket(self):
        for rec in self:
            if rec.stage_id.name == "Assigned":
                rec.is_assigned = True
            else:
                rec.is_assigned = False
            return 
    

    def send_email_to_team_members(self, ticket_id, new_team=False, from_team=False):
        # subject
        subject = "Support ticket: "+ ticket_id.name
        
        # receipient_ids
        receipient_partners = list()
        if not new_team:
            team_id = ticket_id.support_team_id[:1] if ticket_id.support_team_id else False
        else:
            team_id = new_team

        if team_id:
            if team_id.team_leader and team_id.team_leader.partner_id:
                receipient_partners.append(team_id.team_leader.partner_id.id)
            if team_id.user_id and team_id.user_id.partner_id:
                receipient_partners.append(team_id.user_id.partner_id.id)
            for team_member in team_id.team_member:
                if team_member.partner_id:
                    receipient_partners.append(team_member.partner_id.id)

        receipient_partners = [p for p in set(receipient_partners) if p]

        # mail_server_id
        mail_server_id = self.env['ir.mail_server'].sudo().search([], limit=1).id

        # body_html
        team_name = team_id.name if team_id else ''
        partner_name = ticket_id.partner_id.name or ''
        ticket_name = ticket_id.name or ''
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')

        if not new_team:
            reply_to = ticket_id.email_from
            body_html = """\
                <html>
                    <body>
                        <p>Dear Team,</p>
                        <p><br></p>
                        <p>A support ticket has been created for your team: <b>%s</b> from the partner: <b>%s</b>.</p>
                        <p>please respond to this support.</p>
                        <p><br></p>
                        <p><a href="%s/mail/view?model=support.ticket&res_id=%s" class="btn btn-alpha" style="background-color:#875a7b;padding:8px 16px 8px 16px;text-decoration:none;color:#fff;border-radius:5px;font-size:13px">Support Ticket: %s</a><br></p>
                    </body>
                </html>
                """ % (str(team_name), str(partner_name), str(base_url), str(ticket_id.id), str(ticket_name))
        else:
            reply_to = self.env.user.partner_id.email
            employee_name = self.env.user.employee_id.name if hasattr(self.env.user, 'employee_id') and self.env.user.employee_id else self.env.user.name
            body_html = """\
                <html>
                    <body>
                        <p>Dear Team,</p>
                        <p><br></p>
                        <p>User: <b>%s</b> from Team: <b>%s</b> have re-assigned this support ticket for your Team: <b>%s</b> which was generated by the partner: <b>%s</b>.</p>
                        <p>please respond to this support.</p>
                        <p><br></p>
                        <p><a href="%s/mail/view?model=support.ticket&res_id=%s" class="btn btn-alpha" style="background-color:#875a7b;padding:8px 16px 8px 16px;text-decoration:none;color:#fff;border-radius:5px;font-size:13px">Support Ticket: %s</a><br></p>
                    </body>
                </html>
                """ % (str(employee_name), str(from_team.name if from_team else ''), str(new_team.name if new_team else ''), str(partner_name), str(base_url), str(ticket_id.id), str(ticket_name))

        if receipient_partners:
            try:
                mail = self.env['mail.mail'].sudo().create({
                    "subject": subject,
                    "recipient_ids": [(6, 0, receipient_partners)],
                    "body_html": body_html,
                    "auto_delete": False,
                    "message_type": 'email',
                    "mail_server_id": mail_server_id,
                    "model": 'support.ticket',
                    "res_id": ticket_id.id,
                    "reply_to": reply_to,
                    "author_id": ticket_id.partner_id.id or self.env.user.partner_id.id,
                    "email_from": ticket_id.email_from or self.env.user.email
                })
                mail.sudo().send()
            except Exception as e:
                _logger.warning("Could not send email to team members: %s", e)



    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            incoming_sequence = vals.get('sequence')
            if not self.env.context.get('allow_ticket_code_write'):
                if incoming_sequence and incoming_sequence != _('Ticket'):
                    _logger.warning(
                        "Blocked incoming support ticket code during create. "
                        "User: %s, attempted code: %s, values: %s, context: %s",
                        self.env.user.id, incoming_sequence, vals, self.env.context,
                    )
                vals['sequence'] = self.env['ir.sequence'].next_by_code('support.ticket') or _('Ticket')
            elif vals.get('sequence', _('Ticket')) == _('Ticket'):
                vals['sequence'] = self.env['ir.sequence'].next_by_code('support.ticket') or _('Ticket')
        records = super(support_ticket, self).create(vals_list)
        for record in records:
            self.send_email_to_team_members(record)
        return records

    def write(self, vals):
        vals = dict(vals or {})
        if 'sequence' in vals and not self.env.context.get('allow_ticket_code_write'):
            _logger.warning(
                "Blocked support ticket code overwrite. User: %s, ticket codes: %s, "
                "attempted code: %s, values: %s, context: %s",
                self.env.user.id,
                {ticket.id: ticket.sequence for ticket in self},
                vals.get('sequence'),
                vals,
                self.env.context,
            )
            raise UserError(_("Ticket code cannot be changed once it has been generated."))

        if 'stage_id' in vals:
            if vals.get('stage_id'):
                stage_id = self.env['support.stage'].browse(vals.get('stage_id'))
                if stage_id.name == "Closed":
                    vals.update({
                        'stage_id' : stage_id.id,
                        'is_ticket_closed':True,
                        'date_close':datetime.now()
                        })

        return super(support_ticket, self).write(vals)        

    @api.depends('timesheet_ids')
    def _calculate_total_hours(self):
        for ticket in self:
            Hours = 0.0
            if ticket.timesheet_ids:
                for line in ticket.timesheet_ids:
                    Hours += line.unit_amount
            ticket.spend_hours = Hours        


    ''' Website support ticket Field '''
    partner_id = fields.Many2one('res.partner', string="Customer")
    sequence = fields.Char(string='Sequence', readonly=True, copy=False, index=True, default=lambda self: _('Ticket'))
    id = fields.Integer('ID', readonly=True)
    email_from = fields.Char('Email', size=128, help="Destination email for email gateway.")
    phone = fields.Char('Phone')


    category = fields.Many2many('support.ticket.type', string="Category")
    support_team_id = fields.One2many('support.team', 'ticket_id', string="Helpdesk Team")


    name = fields.Char('Subject', required=True)
    description = fields.Text('Description')
    priority = fields.Selection([('0', 'Low'), ('1', 'Normal'), ('2', 'High')], 'Priority')
    stage_id = fields.Many2one('support.stage', 'Stage', tracking=True,
                               index=True, group_expand='_read_group_stage_ids')
    user_id = fields.Many2one('res.users', 'Responsible', related="support_team_id.user_id", store=True)
    tag_ids = fields.Many2many('project.tags', string='Tags')



    date_create = fields.Date(string="Create Date", default=lambda self: fields.Datetime.now())
    date_close = fields.Date(string="Close Date")
    task_count = fields.Integer(compute='_active_ticket', string="Tasks")
    timesheet_ids = fields.One2many('account.analytic.line', 'ticket_id', 'Timesheets')
    project_id = fields.Many2one('project.project', string="Project")
    analytic_id = fields.Many2one('account.analytic.account', string="Analytic Account")
    is_ticket_closed = fields.Boolean(string="Is Ticket Closed", readonly=True)
    spend_hours = fields.Monetary("Total Spend Hours", store=True, readonly=True, compute="_calculate_total_hours")
    company_id = fields.Many2one('res.company', string="Company", required=True, default=lambda self: self.env.company)
    attachment_count = fields.Integer('Attachments', compute='_get_attachment_count')
    team_leader_id = fields.Many2one('res.users', string="Team Leader", related="support_team_id.team_leader")
    customer_rating = fields.Selection([('1', 'Poor'), ('2', 'Average'), ('3', 'Good'), ('4', 'Excellent')], 'Customer Rating')
    comment = fields.Text(string="Comment")
    invoice_option = fields.Selection([('timesheet', 'Timesheet'), ('manual', 'Manual')], string="Invoice Policy", default="timesheet")
    emp_timesheet_cost = fields.Selection([('employee_cost', 'Employee Cost'), ('manual_cost', 'Manual Employee Cost')], string="Timesheet Cost", default="employee_cost")
    support_invoice_id = fields.One2many('support.invoice', 'support_invoice_id', string="Invoice")
    manual_cost = fields.Monetary(string="Manual Employee Cost", currency_field='currency_id', default=0.0)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True, store=True)
    invoice_count = fields.Integer('Invoices Count', compute='_get_invoice_count')
    is_assigned = fields.Boolean(compute='_is_assigned_support_ticket', string='Is Assigned', default=False)
    invoice_id = fields.Many2one('account.move', string='Support Invoices', copy=False)

    @api.model
    def _read_group_stage_ids(self, stages, domain, order=None):
        return stages.sudo().search([], order=order or stages._order)

    #DVE FIXME: if partner gets created when sending the message it should be set as partner_id of the ticket.
    def _message_get_suggested_recipients(self):
        recipients = super(support_ticket, self)._message_get_suggested_recipients()
        try:
            for ticket in self:
                if ticket.partner_id and ticket.partner_id.email:
                    ticket._message_add_suggested_recipient(recipients, partner=ticket.partner_id, reason=_('Customer Ticket'))
                elif ticket.email_from:
                    ticket._message_add_suggested_recipient(recipients, email=ticket.email_from, reason=_('Customer Ticket Email'))
        except AccessError:  # no read access rights -> just ignore suggested recipients because this implies modifying followers
            pass
        return recipients

    def _ticket_email_split(self, msg):
        email_list = tools.email_split((msg.get('to') or '') + ',' + (msg.get('cc') or ''))
        # check left-part is not already an alias
        return  [
            x for x in email_list
            if x.split('@')[0] not in self.mapped('support_team_id.alias_name')
        ]


    @api.model
    def message_new(self, msg, custom_values=None):
        model = self._context.get('thread_model') or self._name
        # if not ' ' in msg.get('from'):
        #     user_name= msg.get('from')
        # else:
        #     first_name = msg.get('from').split(" ")[0]
        #     if msg.get('from').split(" ")[1]:
        #         last_name = msg.get('from').split(" ")[1]
        #     fname = first_name.lstrip('"')
        #     lstname = False
        #     if last_name:
        #         lname = last_name.rstrip('"')
        #     else:
        #         lstname = fname.rstrip('"')
        #     if lstname:
        #         user_name = lstname
        #     else:
        #         user_name = fname + " " + lname
        # if not ' ' in msg.get('from'):
        #     user_email= msg.get('from')
        # else:
        #     email = msg.get('from').split(" ")[2]
        #     email1 = email.lstrip('<')
        #     user_email = email1.rstrip('>')
        
        name = msg.get('from')
        name1 = name.lstrip('"')
        user_name = name1.split('"')[0]
        user_email = tools.email_split(msg.get('from')) and tools.email_split(msg.get('from'))[0] or False

        
        if model == 'support.ticket':
            res_partner = self.env['res.partner'].search([('email', '=', user_email),('helpdesk_partner','=',True)])
            config_id = self.env['res.config.settings'].search([],order="id desc",limit = 1)
            support_team = self.env['support.team'].search([('alias_name','=',msg.get('to').split("@")[0])], limit=1)
            if len(support_team) < 1:
                support_team = self.env['support.team'].search([('id','=',config_id.support_team_id.id)])
            
            search_follower = self.env['mail.followers'].search([('res_model','=',model),('partner_id','=',res_partner.id)])
            res_user_obj = self.env['res.users'].search([('partner_id','=',res_partner.id)])
            
            if res_partner:
                values = dict(custom_values or {}, email_from=res_partner.email, phone=res_partner.phone, partner_id=res_partner.id, support_team_id = support_team.id)
            else:
                partner_id = self.env['res.partner'].create({
                            'name' : str(user_name),
                            'email': str(user_email),
                            'helpdesk_partner': True,
                            })    
                values = dict(custom_values or {}, email_from=user_email, partner_id=partner_id.id, support_team_id = support_team.id)
        return super(support_ticket, self).message_new(msg, custom_values=values)

    def message_update(self, msg, update_vals=None):
        partner_ids = [x for x in self._mail_find_partner_from_emails(self._ticket_email_split(msg)) if x]
        if partner_ids:
            self.message_subscribe(partner_ids)
        return super(support_ticket, self).message_update(msg, update_vals=update_vals)

    def _message_post_after_hook(self, message, *args, **kwargs):
        if self.email_from and self.partner_id and not self.partner_id.email:
            self.partner_id.email = self.email_from

        if self.email_from and not self.partner_id:
            # we consider that posting a message with a specified recipient (not a follower, a specific one)
            # on a document without customer means that it was created through the chatter using
            # suggested recipients. This heuristic allows to avoid ugly hacks in JS.
            new_partner = message.partner_ids.filtered(lambda partner: partner.email == self.email_from)
            if new_partner:
                self.search([
                    ('partner_id', '=', False),
                    ('email_from', '=', new_partner.email),
                    ('stage_id.fold', '=', False)]).write({'partner_id': new_partner.id})
        return super(support_ticket, self)._message_post_after_hook(message, *args, **kwargs)


    @api.model
    def get_empty_list_help(self, help):
        help_title, sub_title = "", ""
        if self._context.get('default_type') == 'lead':
            help_title = _('Create a new lead')
        else:
            help_title = _('Create an opportunity in your pipeline')
        alias_record = self.env['mail.alias'].search([
            ('alias_name', '!=', False),
            ('alias_name', '!=', ''),
            ('alias_model_id.model', '=', 'support.ticket'),
            ('alias_parent_model_id.model', '=', 'support.team'),
            ('alias_force_thread_id', '=', False)
        ], limit=1)
        if alias_record and alias_record.alias_domain and alias_record.alias_name:
            email = '%s@%s' % (alias_record.alias_name, alias_record.alias_domain)
            email_link = "<a href='mailto:%s'>%s</a>" % (email, email)
            sub_title = _('or send an email to %s') % (email_link)
        return '<p class="o_view_nocontent_smiling_face">%s</p><p class="oe_view_nocontent_alias">%s</p>' % (help_title, sub_title)


    def _notify_get_reply_to(self, default=None, **kwargs):
        """ Override to set alias of tickets to their team if any. """
        aliases = self.mapped('support_team_id').sudo()._notify_get_reply_to(default=default)
        res = {ticket.id: aliases.get(ticket.support_team_id[:1].id) for ticket in self}
        leftover = self.filtered(lambda rec: not rec.support_team_id)
        if leftover:
            res.update(super(support_ticket, leftover)._notify_get_reply_to(default=default))
        return res
