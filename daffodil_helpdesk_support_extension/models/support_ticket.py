# -*- coding: utf-8 -*-
from datetime import datetime
from markupsafe import Markup
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re
import logging

_logger = logging.getLogger(__name__)


class SupportTicket(models.Model):
    _inherit = "support.ticket"
    _description = "Support Tickets"

    category_id = fields.Many2one('support.ticket.type', string="Category")
    team_id = fields.Many2one('support.team', string="Team")
    parent_team_id = fields.Many2one(
        'support.team',
        string="Parent Team",
        related="team_id.parent_team_id",
        readonly=True,
    )
    user_id = fields.Many2one('res.users', string='Responsible', related="team_id.user_id", store=True)
    team_leader_id = fields.Many2one('res.users', string="Team Leader", related="team_id.team_leader", store=True)

    student_id = fields.Char(string="ID")
    is_registration_no = fields.Boolean(
        string="Is Registration No",
        compute="_compute_is_registration_no",
        store=True,
    )
    hall_name = fields.Char(
        string="Hall",
        compute="_compute_hall_name",
        store=True,
        readonly=False,
    )
    room_no = fields.Char(string="Room No")
    seat_no = fields.Char(string="Seat No")

    # -------------------------------------------------------------------------
    # Student, Registration No / ID, and Hall Resolution Helpers
    # -------------------------------------------------------------------------

    def _find_student_record(self, partner_id=False, student_id_str=False, email_from=False):
        """Find matching dsl.student record using partner, student_id/reg_no, or email."""
        if 'dsl.student' not in self.env:
            return False

        Student = self.env['dsl.student'].sudo().with_context(active_test=False)
        student = False

        if partner_id:
            pid = partner_id.id if hasattr(partner_id, 'id') else int(partner_id)
            if pid:
                student = Student.search([
                    '|',
                    ('partner_id', '=', pid),
                    ('user_id.partner_id', '=', pid),
                ], order='active desc, id desc', limit=1)

        if not student and student_id_str:
            val = str(student_id_str).strip()
            if val:
                student = Student.search([
                    '|', '|',
                    ('student_registration_no', '=', val),
                    ('student_id_string', '=', val),
                    ('code', '=', val),
                ], order='active desc, id desc', limit=1)

        if not student and email_from:
            email_val = str(email_from).strip()
            if email_val:
                student = Student.search([
                    ('email', '=ilike', email_val),
                ], order='active desc, id desc', limit=1)

        return student

    @staticmethod
    def _check_is_reg_no_string(val, student=False):
        """Return True if *val* is a Student Registration No (e.g. 263-15-363) rather than a 10+ digit ID."""
        if not val:
            return False
        clean_val = str(val).strip()
        if not clean_val:
            return False

        # 1. Pure 10+ digit numeric string (e.g. 02426105101096) is always Student ID
        if re.match(r'^\d{10,}$', clean_val):
            return False

        # 2. Hyphenated numeric pattern (e.g. 263-15-363, 242-33-220) is Registration No
        if re.match(r'^\d{2,4}-\d{1,4}-\d{1,6}[A-Za-z]?$', clean_val):
            return True

        # 3. Exact match with student's student_registration_no field
        if student and getattr(student, 'student_registration_no', False):
            reg_no = str(student.student_registration_no).strip()
            if reg_no and clean_val == reg_no and not re.match(r'^\d{10,}$', reg_no):
                return True

        # 4. General hyphenated number starting with digits
        if '-' in clean_val and any(c.isdigit() for c in clean_val):
            prefix = clean_val.split('-', 1)[0].strip()
            if prefix.isdigit():
                return True

        return False

    def _resolve_student_reg_or_id(self, student=False, current_student_id=False):
        """Prefer Student Registration No if available on dsl.student, otherwise fallback to Student ID."""
        curr_val = str(current_student_id or '').strip()
        if student:
            reg_no = str(getattr(student, 'student_registration_no', '') or '').strip()
            stu_id = str(getattr(student, 'student_id_string', '') or '').strip()
            if reg_no:
                return reg_no
            if curr_val:
                return curr_val
            if stu_id:
                return stu_id
            return str(getattr(student, 'code', '') or '').strip() or False
        return curr_val or False

    def _resolve_hall_name(self, student=False, room_no=False, team_id=False):
        """Resolve Hall name from student's Hall Allocation, room, or support team."""
        # 1. Student's Hall Allocation (dsl.sl.allocation.request)
        if student and 'dsl.sl.allocation.request' in self.env:
            Allocation = self.env['dsl.sl.allocation.request'].sudo().with_context(active_test=False)
            alloc = Allocation.search([
                ('student_id', '=', student.id),
                ('state', '=', 'provost_approved'),
                ('sl_id', '!=', False),
            ], order='active desc, id desc', limit=1)
            if not alloc:
                alloc = Allocation.search([
                    ('student_id', '=', student.id),
                    ('state', 'in', ['accounts_recommended', 'sl_recommended', 'submitted', 'requested']),
                    ('sl_id', '!=', False),
                ], order='active desc, id desc', limit=1)
            if not alloc:
                alloc = Allocation.search([
                    ('student_id', '=', student.id),
                    ('sl_id', '!=', False),
                ], order='active desc, id desc', limit=1)
            if alloc and alloc.sl_id and alloc.sl_id.name:
                return alloc.sl_id.name

        # 2. Fallback: Match room_no in dsl.room if it uniquely belongs to one Hall
        if room_no and 'dsl.room' in self.env:
            clean_room = str(room_no).strip()
            if clean_room:
                rooms = self.env['dsl.room'].sudo().search([
                    ('name', '=ilike', clean_room),
                    ('sl_id', '!=', False),
                ])
                halls = rooms.mapped('sl_id')
                if len(halls) == 1 and halls.name:
                    return halls.name

        # 3. Fallback: Support Team name
        if team_id:
            team = (
                team_id
                if hasattr(team_id, 'name')
                else self.env['support.team'].sudo().browse(int(team_id)).exists()
            )
            if team and team.name:
                return team.name

        return False

    @api.depends('student_id', 'partner_id', 'email_from')
    def _compute_is_registration_no(self):
        for rec in self:
            student = rec._find_student_record(
                partner_id=rec.partner_id,
                student_id_str=rec.student_id,
                email_from=rec.email_from,
            )
            rec.is_registration_no = self._check_is_reg_no_string(rec.student_id, student=student)

    @api.depends('partner_id', 'student_id', 'email_from', 'room_no', 'team_id')
    def _compute_hall_name(self):
        for rec in self:
            student = rec._find_student_record(
                partner_id=rec.partner_id,
                student_id_str=rec.student_id,
                email_from=rec.email_from,
            )
            resolved_hall = rec._resolve_hall_name(
                student=student,
                room_no=rec.room_no,
                team_id=rec.team_id,
            )
            if resolved_hall or not rec.hall_name:
                rec.hall_name = resolved_hall

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        res = super(SupportTicket, self).onchange_partner_id()
        if self.partner_id:
            student = self._find_student_record(
                partner_id=self.partner_id,
                student_id_str=self.student_id,
                email_from=self.partner_id.email or self.email_from,
            )
            if student:
                self.student_id = self._resolve_student_reg_or_id(student, self.student_id)
                self.phone = self.partner_id.phone or getattr(student, 'phone', False) or getattr(student, 'mobile', False)
                self.email_from = self.partner_id.email or getattr(student, 'email', False)
                if 'dsl.sl.allocation.request' in self.env:
                    alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                        ('student_id', '=', student.id),
                        ('state', 'in', ['provost_approved', 'accounts_recommended', 'sl_recommended', 'submitted']),
                    ], order='id desc', limit=1)
                    if alloc:
                        if alloc.sl_id:
                            self.hall_name = alloc.sl_id.name
                        if alloc.room_id and not self.room_no:
                            self.room_no = alloc.room_id.name
                        if hasattr(alloc, 'seat_id') and alloc.seat_id and not self.seat_no:
                            self.seat_no = alloc.seat_id.name
        return res

    def _prepare_student_and_hall_vals(self, vals):
        """Enrich create/write vals with Registration No (if available) and Hall."""
        vals = dict(vals or {})
        partner_id = vals.get('partner_id')
        student_id_str = vals.get('student_id')
        email_from = vals.get('email_from')
        room_no = vals.get('room_no')
        team_id = vals.get('team_id')

        student = self._find_student_record(
            partner_id=partner_id,
            student_id_str=student_id_str,
            email_from=email_from,
        )
        if student:
            resolved_id = self._resolve_student_reg_or_id(student=student, current_student_id=student_id_str)
            if resolved_id:
                vals['student_id'] = resolved_id

        if not vals.get('hall_name'):
            resolved_hall = self._resolve_hall_name(
                student=student,
                room_no=room_no,
                team_id=team_id,
            )
            if resolved_hall:
                vals['hall_name'] = resolved_hall

        return vals

    def _register_hook(self):
        """Backfill existing tickets with Registration No (if available), is_registration_no, and Hall."""
        res = super()._register_hook()
        try:
            with self.env.cr.savepoint():
                tickets = self.sudo().search([])
                for ticket in tickets:
                    student = ticket._find_student_record(
                        partner_id=ticket.partner_id,
                        student_id_str=ticket.student_id,
                        email_from=ticket.email_from,
                    )
                    updates = {}
                    resolved_id = ticket._resolve_student_reg_or_id(
                        student=student,
                        current_student_id=ticket.student_id,
                    )
                    if resolved_id and resolved_id != (ticket.student_id or ''):
                        updates['student_id'] = resolved_id

                    effective_id = updates.get('student_id', ticket.student_id)
                    expected_is_reg = self._check_is_reg_no_string(effective_id, student=student)
                    if ticket.is_registration_no != expected_is_reg:
                        updates['is_registration_no'] = expected_is_reg

                    if not ticket.hall_name:
                        resolved_hall = ticket._resolve_hall_name(
                            student=student,
                            room_no=ticket.room_no,
                            team_id=ticket.team_id,
                        )
                        if resolved_hall:
                            updates['hall_name'] = resolved_hall

                    if updates:
                        super(SupportTicket, ticket).write(updates)
        except Exception as e:
            _logger.warning("Could not backfill student/hall info on support.ticket: %s", e)
        return res

    def _is_helpdesk_admin(self):
        return self.env.user.has_group('bi_website_support_ticket.group_support_admin')

    def _is_helpdesk_manager(self):
        return self.env.user.has_group('bi_website_support_ticket.group_support_manager')

    def _is_restricted_helpdesk_user(self):
        return (
            self.env.user.has_group('bi_website_support_ticket.group_support_user')
            and not self._is_helpdesk_manager()
            and not self._is_helpdesk_admin()
        )

    def _check_user_team_access(self, team_id):
        if self.env.su or self.env.context.get('allow_team_forward') or not self._is_restricted_helpdesk_user():
            return

        if not team_id:
            raise UserError(_("Please select one of your own helpdesk teams."))

        team = self.env['support.team'].browse(team_id).exists()
        user = self.env.user
        if not team or (
            team.user_id != user
            and team.team_leader != user
            and user not in team.team_member
        ):
            raise UserError(_("You can only create or reassign tickets for your own hall/team."))

    @api.model_create_multi
    def create(self, vals_list):
        enriched_vals_list = []
        for vals in vals_list:
            self._check_user_team_access(vals.get('team_id'))
            enriched_vals_list.append(self._prepare_student_and_hall_vals(vals))
        return super(SupportTicket, self).create(enriched_vals_list)

    def write(self, vals):
        if 'team_id' in vals:
            self._check_user_team_access(vals.get('team_id'))
        if any(k in vals for k in ('partner_id', 'student_id', 'email_from')) and not self.env.context.get('skip_student_resolve'):
            for rec in self:
                rec_vals = dict(vals)
                student = rec._find_student_record(
                    partner_id=rec_vals.get('partner_id', rec.partner_id.id),
                    student_id_str=rec_vals.get('student_id', rec.student_id),
                    email_from=rec_vals.get('email_from', rec.email_from),
                )
                if student and 'student_id' not in vals:
                    resolved_id = rec._resolve_student_reg_or_id(student=student, current_student_id=rec.student_id)
                    if resolved_id:
                        rec_vals['student_id'] = resolved_id
                super(SupportTicket, rec.with_context(skip_student_resolve=True)).write(rec_vals)
            return True
        return super(SupportTicket, self).write(vals)

    def unlink(self):
        if not self.env.su and not self._is_helpdesk_admin():
            raise UserError(_("Only Helpdesk Support Administrators can delete support tickets."))
        return super(SupportTicket, self).unlink()

    def _notify_get_reply_to(self, default=None, **kwargs):
        """Override in Odoo 18 to resolve team reply-to alias via team_id without legacy kwargs."""
        aliases = self.mapped('team_id').sudo()._notify_get_reply_to(default=default)
        res = {ticket.id: aliases.get(ticket.team_id.id) for ticket in self}
        leftover = self.filtered(lambda rec: not rec.team_id)
        if leftover:
            res.update(models.Model._notify_get_reply_to(leftover, default=default))
        return res

    def change_level(self):
        self.ensure_one()
        self.check_access("write")
        current_team = self.team_id or self.support_team_id[:1]
        if not current_team or not current_team.parent_team_id:
            raise UserError(
                _(
                    "No Parent Team is configured for '%s'. Please use 'Forward Ticket' to transfer this ticket to another team.",
                    current_team.display_name if current_team else _("this ticket"),
                )
            )

        parent_team = current_team.parent_team_id
        if parent_team == current_team:
            raise UserError(_("This ticket is already in the Parent Team."))

        ticket_sudo = self.sudo().with_context(allow_team_forward=True)
        ticket_sudo.write({
            "team_id": parent_team.id,
        })

        ticket_sudo.message_post(
            body=Markup(
                _("Ticket escalated from <b>%(from_team)s</b> to parent team <b>%(to_team)s</b> by <b>%(user)s</b>.")
            ) % {
                "from_team": current_team.display_name,
                "to_team": parent_team.display_name,
                "user": self.env.user.display_name,
            },
            subtype_xmlid="mail.mt_note",
        )

        ticket_sudo.send_email_to_team_members(ticket_sudo, parent_team, current_team)

        return self.env["ir.actions.actions"]._for_xml_id("bi_website_support_ticket.action_support_ticket")

    def send_email_to_team_members(self, ticket_id, new_team=False, from_team=False):
        subject = "Support ticket: " + (ticket_id.name or '')
        receipient_partners = list()
        if not new_team:
            team_id = ticket_id.team_id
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
        mail_server_id = self.env['ir.mail_server'].sudo().search([], limit=1).id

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
                """% (str(team_id.name if team_id else ''), str(ticket_id.partner_id.name or ''), str(self.env['ir.config_parameter'].sudo().get_param('web.base.url')), str(ticket_id.id), str(ticket_id.name or ''))
        else:
            reply_to = self.env.user.partner_id.email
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
                """% (str(self.env.user.name), str(from_team.name if from_team else ''), str(new_team.name if new_team else ''), str(ticket_id.partner_id.name or ''), str(self.env['ir.config_parameter'].sudo().get_param('web.base.url')), str(ticket_id.id), str(ticket_id.name or ''))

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


class Website(models.Model):
    _inherit = "website"

    def get_support_team_list(self):
        support_team_ids = super(Website, self).get_support_team_list()
        parent_ids = support_team_ids.mapped('parent_team_id.id')
        return support_team_ids.filtered(lambda t: t.id not in parent_ids)

    
    # @api.onchange('category')
    # def onchange_category(self):
    #     item_list = []
    #     for item in self.category.support_team_ids:
    #         item_list.append(item.id)

    #     if item_list:
    #         self.support_team_id = item_list
    #     # else:
    #     #     self.support_team_id = [6, 0, False]


    # @api.onchange('support_team_id')
    # def onchange_support_team_id(self):
    #     item_list = []
    #     for item in self.support_team_id.support_ticket_type_ids:
    #         item_list.append(item.id)

    #     if item_list:
    #         self.category = item_list
    #     # else:
    #     #     self.category = [6, 0, False]
