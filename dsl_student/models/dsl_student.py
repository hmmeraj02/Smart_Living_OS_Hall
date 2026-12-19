# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import date
import re

import logging
_logger = logging.getLogger(__name__)


class DslStudent(models.Model):
    _name = "dsl.student"
    _description = "Student"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = "name"
    _rec_names_search = ['name', 'student_id_string', 'student_registration_no', 'email', 'mobile', 'phone']
    _order = "code desc"

    # ── Identity ──────────────────────────────────────────────────────────────
    code = fields.Char(
        string="Code",
        default="New",
        readonly=True,
        copy=False,
        tracking=True,
    )
    first_name = fields.Char(string="First Name", tracking=True)
    middle_name = fields.Char(string="Middle Name", tracking=True)
    last_name = fields.Char(string="Last Name", tracking=True)
    name = fields.Char(
        string="Full Name",
        compute="_compute_name",
        store=True,
        tracking=True,
    )
    gender = fields.Selection(
        [
            ("male", "Male"),
            ("female", "Female"),
            ("other", "Other"),
        ],
        string="Gender",
        tracking=True,
    )
    date_of_birth = fields.Date(string="Date of Birth", tracking=True)
    age = fields.Integer(
        string="Age",
        compute="_compute_age",
        store=True,
        tracking=True,
    )
    blood_group = fields.Selection(
        [
            ("a+", "A+"),
            ("a-", "A-"),
            ("b+", "B+"),
            ("b-", "B-"),
            ("ab+", "AB+"),
            ("ab-", "AB-"),
            ("o+", "O+"),
            ("o-", "O-"),
        ],
        string="Blood Group",
        tracking=True,
    )
    nationality = fields.Char(string="Nationality", tracking=True)
    picture = fields.Binary(string="Picture")
    active = fields.Boolean(string="Active", default=True, tracking=True)
    is_alumni = fields.Boolean(string="Is alumni", default=True, tracking=True)

    # ── Medical & Emergency ───────────────────────────────────────────────────
    medical_history = fields.Text(string="Medical History / Health Issues", tracking=True)
    urgent_medicine = fields.Char(string="Urgent / Emergency Medicines", tracking=True)
    medical_allergies = fields.Char(string="Allergies (Medicines / Food)", tracking=True)
    emergency_contact_name = fields.Char(string="Emergency Contact Person", tracking=True)
    emergency_contact_phone = fields.Char(string="Emergency Contact Phone", tracking=True)

    # ── Contact ───────────────────────────────────────────────────────────────
    mobile = fields.Char(string="Mobile", tracking=True)
    phone = fields.Char(string="Phone", tracking=True)
    email = fields.Char(string="Email", tracking=True)
    street = fields.Char(string="Street", tracking=True)
    street2 = fields.Char(string="Street2", tracking=True)
    city = fields.Char(string="City", tracking=True)
    zip = fields.Char(string="ZIP / Postal Code", tracking=True)
    state_id = fields.Many2one(
        "res.country.state",
        string="State",
        tracking=True,
        domain="[('country_id', '=?', country_id)]",
    )
    country_id = fields.Many2one("res.country", string="Country", tracking=True)

    # ── Relations ─────────────────────────────────────────────────────────────
    user_id = fields.Many2one("res.users", string="User", tracking=True)
    partner_id = fields.Many2one("res.partner", string="Partner", tracking=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        tracking=True,
    )

    def _get_year_selection(self):
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(current_year - 10, current_year + 10)]

    # ── Academic ──────────────────────────────────────────────────────────────
    student_id_string = fields.Char(string="Student ID", tracking=True)
    student_registration_no = fields.Char(string="Registration No.", tracking=True)
    semester_type_id = fields.Many2one('dsl.semester.type', string='Semester Type', tracking=True)
    semester_id = fields.Many2one('dsl.semester', string='Semester', tracking=True, domain="[('semester_type_id', '=', semester_type_id)]")
    semester_year = fields.Selection(_get_year_selection, string='Semester Year', tracking=True)

    # ── Financial ─────────────────────────────────────────────────────────────
    move_ids = fields.Many2many(
        "account.move",
        "dsl_student_account_move_rel",
        "student_id",
        "move_id",
        string="Invoices",
        domain="[('move_type', 'in', ['out_invoice', 'out_refund'])]",
        help="All invoices related to this student.",
    )
    total_payable = fields.Float(
        string="Total Payable",
        compute="_compute_invoice_totals",
        store=True,
    )
    total_paid = fields.Float(
        string="Total Paid",
        compute="_compute_invoice_totals",
        store=True,
    )
    total_due = fields.Float(
        string="Total Due",
        compute="_compute_invoice_totals",
        store=True,
    )
    move_count = fields.Integer(
        string="Invoices",
        compute="_compute_move_count",
    )

    # ── Disciplinary ──────────────────────────────────────────────────────────
    disciplinary_note_ids = fields.One2many(
        'dsl.student.disciplinary.line',
        'student_id',
        string='Disciplinary Notes',
    )

    # ── SQL Constraints ───────────────────────────────────────────────────────
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Student code must be unique!'),
        ('student_id_unique', 'unique(student_id_string)', 'Student ID already exists!'),
    ]

    # =========================================================================
    # Computes
    # =========================================================================

    @api.depends("first_name", "middle_name", "last_name")
    def _compute_name(self):
        for rec in self:
            parts = filter(None, [rec.first_name, rec.middle_name, rec.last_name])
            rec.name = " ".join(parts).strip()

    @api.depends("date_of_birth")
    def _compute_age(self):
        today = date.today()
        for rec in self:
            if rec.date_of_birth:
                dob = rec.date_of_birth
                rec.age = (
                    today.year - dob.year
                    - ((today.month, today.day) < (dob.month, dob.day))
                )
            else:
                rec.age = 0

    @api.depends(
        "move_ids",
        "move_ids.amount_total",
        "move_ids.amount_residual",
        "move_ids.payment_state",
        "move_ids.state",
    )
    def _compute_invoice_totals(self):
        for rec in self:
            confirmed_moves = rec.move_ids.filtered(lambda m: m.state == "posted")
            total_payable = sum(confirmed_moves.mapped("amount_total"))
            total_due = sum(confirmed_moves.mapped("amount_residual"))
            rec.total_payable = total_payable
            rec.total_due = total_due
            rec.total_paid = total_payable - total_due

    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    # =========================================================================
    # Helpers
    # =========================================================================

    @staticmethod
    def _get_company_initials(company_name):
        """Return uppercase initials of each word in *company_name*.

        Examples::

            'My Company'   → 'MC'
            'Dhaka Study'  → 'DS'
            'ABC'          → 'ABC'
        """
        words = re.findall(r'[A-Za-z0-9]+', company_name or '')
        return ''.join(w[0].upper() for w in words) or 'STU'

    def _get_student_id_sequence(self, company):
        """Find or lazily create a per-company ir.sequence for student_id_string.

        The sequence code is ``dsl.student.id.<company_id>`` so each company
        gets its own independent counter starting at 0001.
        """
        seq_code = f'dsl.student.id.{company.id}'
        seq = self.env['ir.sequence'].sudo().search(
            [('code', '=', seq_code), ('company_id', '=', company.id)],
            limit=1,
        )
        if not seq:
            prefix = self._get_company_initials(company.name)
            seq = self.env['ir.sequence'].sudo().create({
                'name': f'DSL Student ID - {company.name}',
                'code': seq_code,
                'prefix': f'{prefix}-',
                'padding': 4,
                'number_next': 1,
                'number_increment': 1,
                'company_id': company.id,
            })
            _logger.info(
                'Created student-ID sequence %s (prefix=%s-) for company %s',
                seq_code, prefix, company.name,
            )
        return seq

    # =========================================================================
    # ORM overrides
    # =========================================================================

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Auto-generate code (STU-XXXXX)
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.student') or 'New'
                )
            # Auto-generate student_id_string using company-name initials
            if not vals.get('student_id_string'):
                company_id = vals.get('company_id') or self.env.company.id
                company = self.env['res.company'].browse(company_id)
                seq = self._get_student_id_sequence(company)
                vals['student_id_string'] = seq.next_by_id()
        return super().create(vals_list)

    def write(self, vals):
        """Sync active state to linked user and partner on archive/unarchive.

        WHY flush_all + invalidate_all + _write fallback:
          Odoo's res.partner.write() raises
          "You cannot archive contacts linked to an active user"
          even AFTER we archive the user, because the ORM cache for
          partner.user_ids can stay stale (still showing the user as active).

          Fix sequence for deactivation:
            1. Archive res.users first
            2. flush_all()      — flush pending SQL so DB reflects user inactive
            3. invalidate_all() — wipe ORM cache so partner.user_ids re-reads DB
            4. Archive res.partner via write() — should now pass the check
            5. If (4) still raises, fall back to partner._write() which bypasses
               res.partner.write() entirely, skipping the constraint check.
        """
        if 'active' not in vals:
            return super().write(vals)

        new_active = vals['active']

        # Pre-collect user/partner references BEFORE any changes.
        # After super().write({'active': False}), inactive records become
        # invisible under active_test=True, so grab them now while everything
        # is still active and visible.
        sync_map = []  # [(user|False, partner|False), ...]
        for student in self:
            u = (
                student.user_id.with_context(active_test=False).sudo()
                if student.user_id else False
            )
            p = (
                student.partner_id.with_context(active_test=False).sudo()
                if (student.partner_id and not student.partner_id.is_company)
                else False
            )
            sync_map.append((u, p))

        # ── Step 1 (deactivate only): archive user FIRST ─────────────────────
        if not new_active:
            for u, _p in sync_map:
                if u and u.with_context(active_test=False).active:
                    u.write({'active': False})
            # Flush SQL writes to DB then wipe ORM cache.
            # partner.user_ids will now re-read from DB and see no active user.
            self.env.flush_all()
            self.env.invalidate_all()

        # ── Step 2: archive / unarchive the student record ───────────────────
        res = super().write(vals)

        # ── Step 3: sync partner; re-activate user when unarchiving ──────────
        for u, p in sync_map:
            if not new_active:
                if p and p.with_context(active_test=False).active:
                    try:
                        # Standard path — cache is fresh, check should pass
                        p.with_context(active_test=False).write({'active': False})
                    except Exception:
                        # Last resort: _write() bypasses res.partner.write()
                        # entirely, skipping the active-user constraint check.
                        _logger.warning(
                            'partner.write() still blocked for partner %s — '
                            'falling back to _write().', p.id
                        )
                        p.with_context(active_test=False)._write({'active': False})
            else:
                # Re-activate: partner first (no constraint), then user
                if p and not p.with_context(active_test=False).active:
                    p.with_context(active_test=False).write({'active': True})
                if u and not u.with_context(active_test=False).active:
                    u.with_context(active_test=False).write({'active': True})

        return res

    # =========================================================================
    # Actions
    # =========================================================================

    def toggle_active(self):
        """Archive / Unarchive the student record."""
        for rec in self:
            rec.active = not rec.active

    def action_create_user(self):
        """Create portal users for all selected students (multi-record safe).

        For each student:
        - Skip if user_id is already set.
        - Skip if email is missing.
        - If a res.users with the same login (email) already exists, link it.
        - Otherwise create a new portal user (login=email, password=mobile).
        - Sync partner details and write user_id / partner_id back to student.
        """
        portal_group = self.env.ref('base.group_portal', raise_if_not_found=False)

        created = []
        linked = []
        skipped_no_email = []
        skipped_has_user = []

        for student in self:
            email = (student.email or '').strip()
            mobile = (student.mobile or student.phone or '').strip()
            student_name = student.name or email
            # Already has a linked user → skip
            if student.user_id:
                student.user_id.password = mobile

            if student.partner_id:
                student.partner_id.sl_partner_type = 'student'

            # No email → skip
            if not student.email:
                skipped_no_email.append(student.name or str(student.id))
                continue



            # Check for existing user with the same login (email)
            existing_user = self.env['res.users'].sudo().search(
                [('login', '=ilike', email)], limit=1
            )

            if existing_user:
                existing_user.password = mobile
                # Link the existing user instead of raising an error
                partner = existing_user.partner_id
                partner.sudo().write({
                    'name': student_name,
                    'email': email,
                    'sl_partner_type': 'student',
                    'mobile': mobile or partner.mobile or False,
                    'phone': student.phone or mobile or partner.phone or False,
                    'street': student.street or partner.street or False,
                    'country_id': (
                        student.country_id.id if student.country_id
                        else partner.country_id.id if partner.country_id else False
                    ),
                })
                student.sudo().write({
                    'user_id': existing_user.id,
                    'partner_id': partner.id,
                })

                # Sync active state of the linked user/partner to the student's current state
                if not student.active:
                    existing_user.with_context(active_test=False).sudo().write({'active': False})
                    # Flush SQL + wipe ORM cache so partner.user_ids re-reads DB
                    self.env.flush_all()
                    self.env.invalidate_all()
                    try:
                        partner.with_context(active_test=False).sudo().write({'active': False})
                    except Exception:
                        partner.with_context(active_test=False).sudo()._write({'active': False})

                linked.append(student_name)
                _logger.info(
                    'Linked existing user to student %s (login=%s)', student_name, email
                )

            else:
                # Create new portal user.
                # NOTE: Do NOT include 'password' in create() vals.
                # Odoo's ORM calls _set_password() as an inverse function
                # synchronously inside create(), which reads ir.config_parameter
                # via @ormcache. In a server action (safe_eval) context the
                # ormcache can miss and try to query the DB on a cursor that is
                # already closed, causing: psycopg2.InterfaceError: cursor closed.
                # Setting the password AFTER create() (via _set_password) avoids
                # this because by then all create() hooks have finished.
                user_vals = {
                    'name': student_name,
                    'login': email,
                    'email': email,
                    'password': mobile,
                }
                if student.picture:
                    user_vals['image_1920'] = student.picture
                if portal_group:
                    user_vals['groups_id'] = [(6, 0, [portal_group.id])]

                # no_reset_password=True suppresses the 'New User Invite' email
                user = self.env['res.users'].sudo().with_context(
                    no_reset_password=True
                ).create(user_vals)

                # Set password AFTER user is fully created (safe from cursor issue)
                if mobile:
                    try:
                        user.sudo()._set_password(mobile)
                    except Exception as pwd_err:
                        _logger.warning(
                            'Could not set password for user %s (%s): %s',
                            student_name, email, pwd_err
                        )

                # Sync partner details from student
                user.partner_id.sudo().write({
                    'email': email,
                    'sl_partner_type': 'student',
                    'mobile': mobile or False,
                    'phone': student.phone or mobile or False,
                    'street': student.street or False,
                    'street2': student.street2 or False,
                    'city': student.city or False,
                    'zip': student.zip or False,
                    'state_id': student.state_id.id if student.state_id else False,
                    'country_id': student.country_id.id if student.country_id else False,
                })

                student.sudo().write({
                    'user_id': user.id,
                    'partner_id': user.partner_id.id,
                })

                # If the student is inactive, immediately deactivate the new user & partner
                if not student.active:
                    user.with_context(active_test=False).sudo().write({'active': False})
                    # Flush SQL + wipe ORM cache so partner.user_ids re-reads DB
                    # (without this, partner.write checks stale cache → constraint error)
                    self.env.flush_all()
                    self.env.invalidate_all()
                    try:
                        user.partner_id.with_context(active_test=False).sudo().write({'active': False})
                    except Exception:
                        user.partner_id.with_context(active_test=False).sudo()._write({'active': False})
                    _logger.info(
                        'User and partner deactivated for inactive student %s', student_name
                    )

                created.append(student_name)
                _logger.info(
                    'Portal user created for student %s (login=%s)', student_name, email
                )

        # Build result summary message
        msg_parts = []
        if created:
            msg_parts.append(_('%d user(s) created: %s') % (len(created), ', '.join(created)))
        if linked:
            msg_parts.append(
                _('%d user(s) linked (already existed): %s') % (len(linked), ', '.join(linked))
            )
        if skipped_no_email:
            msg_parts.append(
                _('%d skipped (no email): %s') % (len(skipped_no_email), ', '.join(skipped_no_email))
            )
        if skipped_has_user:
            msg_parts.append(
                _('%d skipped (user already linked): %s') % (len(skipped_has_user), ', '.join(skipped_has_user))
            )
        if not msg_parts:
            msg_parts.append(_('No students were processed.'))

        notif_type = 'success' if (created or linked) else 'warning'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Create Portal Users — Result'),
                'message': ' | '.join(msg_parts),
                'type': notif_type,
                'sticky': True,
            },
        }

    def action_update_student_id(self):
        """Add leading '0' to student_id_string for all selected records.

        Example: 242320005101068 -> 0242320005101068
        """
        updated = []
        skipped_empty = []
        skipped_already_zero = []
        skipped_duplicate = []

        for student in self:
            current_id = (student.student_id_string or '').strip()
            if not current_id:
                skipped_empty.append(student.name or str(student.id))
                continue

            if current_id.startswith('0'):
                skipped_already_zero.append(student.name or str(student.id))
                continue

            new_id = f"0{current_id}"

            # Check if an existing student already uses this new_id to prevent constraint violation
            duplicate = self.sudo().search([
                ('student_id_string', '=', new_id),
                ('id', '!=', student.id),
            ], limit=1)
            if duplicate:
                skipped_duplicate.append(
                    f"{student.name or student.id} (ID '{new_id}' already used by {duplicate.name or duplicate.id})"
                )
                continue

            student.sudo().write({'student_id_string': new_id})
            updated.append(student.name or str(student.id))

        msg_parts = []
        if updated:
            msg_parts.append(_('%d student ID(s) updated successfully.') % len(updated))
        if skipped_already_zero:
            msg_parts.append(_('%d skipped (already starts with 0).') % len(skipped_already_zero))
        if skipped_empty:
            msg_parts.append(_('%d skipped (empty student ID).') % len(skipped_empty))
        if skipped_duplicate:
            msg_parts.append(
                _('%d skipped (duplicate ID conflict): %s')
                % (len(skipped_duplicate), '; '.join(skipped_duplicate))
            )
        if not msg_parts:
            msg_parts.append(_('No students were processed.'))

        notif_type = 'success' if updated else 'warning'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Update Student ID — Result'),
                'message': ' | '.join(msg_parts),
                'type': notif_type,
                'sticky': bool(skipped_duplicate or not updated),
            },
        }

    def action_update_mobile(self):
        """Add leading '0' to mobile for all selected records.

        Example: 1756666749 -> 01756666749
        Also updates the linked partner's mobile if one exists.
        """
        updated = []
        skipped_empty = []
        skipped_already_zero = []

        for student in self:
            current_mobile = (student.mobile or '').strip()
            if not current_mobile:
                skipped_empty.append(student.name or str(student.id))
                continue

            if current_mobile.startswith('0'):
                skipped_already_zero.append(student.name or str(student.id))
                continue

            new_mobile = f"0{current_mobile}"
            student.sudo().write({'mobile': new_mobile})
            if student.partner_id:
                student.partner_id.sudo().write({'mobile': new_mobile})
            updated.append(student.name or str(student.id))

        msg_parts = []
        if updated:
            msg_parts.append(_('%d mobile number(s) updated successfully.') % len(updated))
        if skipped_already_zero:
            msg_parts.append(_('%d skipped (already starts with 0).') % len(skipped_already_zero))
        if skipped_empty:
            msg_parts.append(_('%d skipped (empty mobile).') % len(skipped_empty))
        if not msg_parts:
            msg_parts.append(_('No students were processed.'))

        notif_type = 'success' if updated else 'warning'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Update Mobile — Result'),
                'message': ' | '.join(msg_parts),
                'type': notif_type,
                'sticky': not bool(updated),
            },
        }

    def action_open_invoices(self):
        self.ensure_one()
        if not self.move_ids:
            raise UserError(_("No invoices found for this student."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Invoices"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.move_ids.ids)],
            "context": {"default_partner_id": self.partner_id.id},
            "target": "current",
        }

    # =========================================================================
    # Search & Display Name
    # =========================================================================

    @api.depends('name', 'student_id_string', 'student_registration_no')
    def _compute_display_name(self):
        for rec in self:
            suffix = rec.student_registration_no
            if suffix and rec.name:
                rec.display_name = f"{rec.name} ({suffix})"
            else:
                rec.display_name = rec.name or ""

    @api.model
    def _name_search(self, name='', domain=None, operator='ilike', limit=100, order=None):
        """Search across multiple fields: name, student_id_string,
        student_registration_no, email, mobile, and phone.
        """
        domain = list(domain or [])
        if name:
            domain = [
                '|', '|', '|', '|', '|',
                ('name', operator, name),
                ('student_id_string', operator, name),
                ('student_registration_no', operator, name),
                ('email', operator, name),
                ('mobile', operator, name),
                ('phone', operator, name),
            ] + domain
        return self._search(domain, limit=limit, order=order)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        args = list(args or [])
        if name:
            args = [
                '|', '|', '|', '|', '|',
                ('name', operator, name),
                ('student_id_string', operator, name),
                ('student_registration_no', operator, name),
                ('email', operator, name),
                ('mobile', operator, name),
                ('phone', operator, name),
            ] + args
        records = self.search(args, limit=limit)
        return [(rec.id, rec.display_name) for rec in records]

