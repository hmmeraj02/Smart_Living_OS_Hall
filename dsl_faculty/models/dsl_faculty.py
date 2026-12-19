# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import date
import re

import logging
_logger = logging.getLogger(__name__)


class DslFaculty(models.Model):
    _name = "dsl.faculty"
    _description = "Faculty"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = "name"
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

    # ── SQL Constraints ───────────────────────────────────────────────────────
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Faculty code must be unique!'),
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

    # =========================================================================
    # ORM overrides
    # =========================================================================

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Auto-generate code (FAC-XXXXX)
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.faculty') or 'New'
                )
        return super().create(vals_list)

    # =========================================================================
    # Actions
    # =========================================================================

    def toggle_active(self):
        """Archive / Unarchive the faculty record."""
        for rec in self:
            rec.active = not rec.active

    def action_create_user(self):
        """Create a portal user for the faculty member.

        - Login  : faculty email
        - Password: faculty mobile
        - Links  : user_id and partner_id on this record
        """
        self.ensure_one()
        if self.user_id:
            raise UserError(_("A portal user is already linked to this faculty member."))
        if not self.email:
            raise UserError(_("Please set the faculty member's email before creating a user."))
        if not self.mobile:
            raise UserError(_("Please set the faculty member's mobile number before creating a user."))

        # Check for existing user with same login
        existing = self.env['res.users'].sudo().search(
            [('login', '=', self.email)], limit=1
        )
        if existing:
            raise UserError(
                _("A user with email '%s' already exists. Please use a different email.") % self.email
            )

        portal_group = self.env.ref('base.group_portal')
        user = self.env['res.users'].sudo().create({
            'name': self.name or self.email,
            'login': self.email,
            'password': self.mobile,
            'image_1920': self.picture,
            'groups_id': [(6, 0, [portal_group.id])],
        })

        # Sync partner details
        user.partner_id.sudo().write({
            'email': self.email,
            'mobile': self.mobile,
            'phone': self.phone,
            'street': self.street,
            'street2': self.street2,
            'city': self.city,
            'zip': self.zip,
            'state_id': self.state_id.id,
            'country_id': self.country_id.id,
        })

        self.sudo().write({
            'user_id': user.id,
            'partner_id': user.partner_id.id,
        })

        _logger.info('Portal user created for faculty %s (login=%s)', self.name, self.email)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Portal User Created'),
                'message': _('User "%s" created successfully with email as login.') % self.email,
                'type': 'success',
                'sticky': False,
            },
        }

    # =========================================================================
    # Search
    # =========================================================================

    @api.model
    def _name_search(self, name='', domain=None, operator='ilike', limit=100, order=None):
        """Search across multiple fields: name, mobile, and email."""
        domain = list(domain or [])
        if name:
            domain = [
                '|', '|',
                ('name', operator, name),
                ('mobile', operator, name),
                ('email', operator, name),
            ] + domain
        return self._search(domain, limit=limit, order=order)
