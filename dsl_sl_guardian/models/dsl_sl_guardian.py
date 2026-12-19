# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlGuardian(models.Model):
    _name = 'dsl.sl.guardian'
    _description = 'Smart Living Guardian'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_name = 'name'

    # ── Reference ───────────────────────────────────────────────────
    code = fields.Char(
        string='Reference', readonly=True, copy=False, default='New',
    )

    # ── Identity ────────────────────────────────────────────────────
    name = fields.Char(string='Guardian Name', required=True, tracking=True)
    relationship_id = fields.Many2one(
        'dsl.sl.relationship', string='Relationship', tracking=True,
        ondelete='restrict',
    )
    mobile = fields.Char(string='Mobile', tracking=True)
    email = fields.Char(string='Email', tracking=True)
    picture = fields.Binary(string='Photo')

    # ── Students (M2M) ──────────────────────────────────────────────
    student_ids = fields.Many2many(
        'dsl.student',
        'dsl_student_guardian_rel',
        'guardian_id',
        'student_id',
        string='Linked Students',
    )

    # ── Portal ──────────────────────────────────────────────────────
    partner_id = fields.Many2one(
        'res.partner', string='Portal Partner',
        ondelete='set null', copy=False,
        help='The res.partner record that holds this guardian\'s portal login.',
    )
    user_id = fields.Many2one(
        'res.users', string='Portal User',
        compute='_compute_user_id', store=True,
    )
    portal_access = fields.Boolean(
        string='Portal Access', default=False, tracking=True,
        help='When enabled the guardian can log in to the student portal '
             'and view invoices and payment summaries.',
    )

    # ── Computed ────────────────────────────────────────────────────
    student_count = fields.Integer(compute='_compute_student_count', string='Students')

    # ─────────────────────────────────────────────────────────────────
    @api.depends('partner_id')
    def _compute_user_id(self):
        for rec in self:
            if rec.partner_id:
                user = self.env['res.users'].sudo().search(
                    [('partner_id', '=', rec.partner_id.id)], limit=1
                )
                rec.user_id = user
            else:
                rec.user_id = False

    @api.depends('student_ids')
    def _compute_student_count(self):
        for rec in self:
            rec.student_count = len(rec.student_ids)

    # ─────────────────────────────────────────────────────────────────
    # Portal access toggle
    # ─────────────────────────────────────────────────────────────────
    def _get_or_create_partner(self):
        """Return existing partner or create one from the guardian's name/email."""
        self.ensure_one()
        if self.partner_id:
            return self.partner_id
        if not self.email:
            raise UserError(
                'Please set an email address before enabling portal access.'
            )
        partner = self.env['res.partner'].sudo().search(
            [('email', '=', self.email)], limit=1
        )
        if not partner:
            partner = self.env['res.partner'].sudo().create({
                'name':            self.name,
                'email':           self.email,
                'mobile':           self.mobile or False,
                'sl_partner_type': 'guardian',
            })
        else:
            partner.sudo().write({'sl_partner_type': 'guardian'})
        self.sudo().write({'partner_id': partner.id})
        return partner

    def _grant_portal_access(self):
        """Create portal user and grant base.group_portal."""
        self.ensure_one()
        partner = self._get_or_create_partner()
        portal_group = self.env.ref('base.group_portal')
        user = self.env['res.users'].sudo().search(
            [('partner_id', '=', partner.id)], limit=1
        )
        if not user:
            user = self.env['res.users'].sudo().create({
                'name':       self.name,
                'login':      self.email,
                'email':      self.email,
                'password':      self.mobile,
                'partner_id': partner.id,
                'groups_id':  [(6, 0, [portal_group.id])],
            })
        else:
            if portal_group not in user.groups_id:
                user.sudo().write({'groups_id': [(4, portal_group.id)]})
        return user

    def _revoke_portal_access(self):
        """Remove base.group_portal from the guardian's user."""
        self.ensure_one()
        if not self.partner_id:
            return
        user = self.env['res.users'].sudo().search(
            [('partner_id', '=', self.partner_id.id)], limit=1
        )
        if user:
            portal_group = self.env.ref('base.group_portal')
            user.sudo().write({'groups_id': [(3, portal_group.id)]})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('code') or vals['code'] == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.guardian') or 'New'
                )
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if 'portal_access' in vals:
            for rec in self:
                if rec.portal_access:
                    rec._grant_portal_access()
                else:
                    rec._revoke_portal_access()
        return res

    # ─────────────────────────────────────────────────────────────────
    # Action buttons
    # ─────────────────────────────────────────────────────────────────
    def action_grant_portal(self):
        self.write({'portal_access': True})

    def action_revoke_portal(self):
        self.write({'portal_access': False})

    def action_view_students(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Linked Students',
            'res_model': 'dsl.student',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.student_ids.ids)],
        }
