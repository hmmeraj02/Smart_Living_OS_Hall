# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlNotice(models.Model):
    _name = 'dsl.sl.core.notice'
    _description = 'Smart Living Room Notice'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Reference ─────────────────────────────────────────────────────
    code = fields.Char(
        string='Code', required=True, copy=False,
        readonly=True, default='New',
    )
    name = fields.Char(string='Notice Title', required=True, tracking=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string='Internal Note')
    from_date = fields.Date(
        string='From Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    to_date = fields.Date(string='To Date', required=True, tracking=True)
    description = fields.Html(string='Notice Content', sanitize=True)
    is_published = fields.Boolean(string='Published', default=False, tracking=True)

    attachment_ids = fields.Many2many(
        'ir.attachment',
        'dsl_sl_notice_attachment_rel',
        'notice_id', 'attachment_id',
        string='Attachments',
    )

    # ── SL Type ───────────────────────────────────────────────────────
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        tracking=True,
    )
    sl_type_code = fields.Char(
        related='sl_type_id.search_code',
        store=True,
        readonly=True,
        string='SL Type Code',
    )

    # ── Targeting ─────────────────────────────────────────────────────

    target = fields.Selection([
        ('all',      'All Rooms'),
        ('by_hall',  'By Building'),
        ('by_level', 'By Level'),
        ('by_room',  'By Room'),
        ('by_user',  'By User'),
    ], string='Target', required=True, default='all', tracking=True)

    # By Hall
    sl_ids = fields.Many2many(
        'dsl.sl',
        'dsl_sl_notice_sl_rel',
        'notice_id', 'sl_id',
        string='Halls',
    )

    # By Level
    level_ids = fields.Many2many(
        'dsl.level',
        'dsl_sl_notice_level_rel',
        'notice_id', 'level_id',
        string='Levels',
    )

    # By Room
    room_ids = fields.Many2many(
        'dsl.room',
        'dsl_sl_notice_room_rel',
        'notice_id', 'room_id',
        string='Rooms',
    )

    # By User — domain restricted to currently allocated users
    all_allocated_user_ids = fields.Many2many(
        'res.users',
        compute='_compute_all_allocated_user_ids',
        string='All Allocated Users',
    )
    user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_notice_user_rel',
        'notice_id', 'user_id',
        string='Users',
    )


    # ── Stats ─────────────────────────────────────────────────────────
    recipient_count = fields.Integer(
        string='Recipients',
        compute='_compute_recipient_count',
    )

    # ─────────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────────
    def _compute_all_allocated_user_ids(self):
        """Gather all users currently allocated to any room — used as
        the domain restrictor for the by_user selector."""
        all_rooms = self.env['dsl.room'].search([])
        allocated = all_rooms.mapped('allocated_user_ids')
        for rec in self:
            rec.all_allocated_user_ids = allocated

    @api.depends('target', 'sl_ids', 'level_ids', 'room_ids', 'user_ids')
    def _compute_recipient_count(self):
        for rec in self:
            rec.recipient_count = len(rec._get_target_users())

    # ─────────────────────────────────────────────────────────────────
    # Targeting Logic
    # ─────────────────────────────────────────────────────────────────
    def _get_target_users(self):
        """Return a res.users recordset based on the selected target."""
        self.ensure_one()
        Room = self.env['dsl.room']

        if self.target == 'all':
            return Room.search([]).mapped('allocated_user_ids')

        elif self.target == 'by_hall':
            if not self.sl_ids:
                return self.env['res.users']
            return Room.search([('sl_id', 'in', self.sl_ids.ids)]).mapped('allocated_user_ids')

        elif self.target == 'by_level':
            if not self.level_ids:
                return self.env['res.users']
            return Room.search([('level_id', 'in', self.level_ids.ids)]).mapped('allocated_user_ids')

        elif self.target == 'by_room':
            if not self.room_ids:
                return self.env['res.users']
            return self.room_ids.mapped('allocated_user_ids')

        elif self.target == 'by_user':
            return self.user_ids

        elif self.target == 'by_gender':
            all_allocated = Room.search([]).mapped('allocated_user_ids')
            if not all_allocated:
                return self.env['res.users']
            if not self.gender or self.gender == 'combine':
                return all_allocated
            # Filter via dsl.student gender
            students = self.env['dsl.student'].search([
                ('gender', '=', self.gender),
                ('user_id', 'in', all_allocated.ids),
            ])
            return students.mapped('user_id')

        return self.env['res.users']

    # ─────────────────────────────────────────────────────────────────
    # Sequence
    # ─────────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.sl.core.notice') or 'New'
        records = super().create(vals_list)
        records._link_attachments_to_notice()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'attachment_ids' in vals:
            self._link_attachments_to_notice()
        return res

    def _link_attachments_to_notice(self):
        """Link many2many_binary attachments to this notice record so all
        authorized users (not just the uploader or System Admin) can read them."""
        for rec in self:
            unlinked = rec.sudo().attachment_ids.filtered(
                lambda a: a.res_model != rec._name or a.res_id != rec.id
            )
            if unlinked:
                unlinked.write({
                    'res_model': rec._name,
                    'res_id': rec.id,
                })

    @api.model
    def _fix_existing_notice_attachments(self):
        """Idempotent upgrade helper: link existing notice attachments."""
        notices = self.sudo().search([('attachment_ids', '!=', False)])
        notices._link_attachments_to_notice()


    # ─────────────────────────────────────────────────────────────────
    # Constraints
    # ─────────────────────────────────────────────────────────────────
    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for rec in self:
            if rec.from_date and rec.to_date and rec.to_date < rec.from_date:
                raise UserError("'To Date' cannot be before 'From Date'.")

    # ─────────────────────────────────────────────────────────────────
    # Actions
    # ─────────────────────────────────────────────────────────────────
    def action_view_recipients(self):
        self.ensure_one()
        users = self._get_target_users()
        wizard = self.env['dsl.sl.core.notice.recipient.wizard'].create({
            'notice_id': self.id,
            'recipient_user_ids': [(6, 0, users.ids)],
            'recipient_count': len(users),
        })
        return {
            'name': f'Recipients — {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.core.notice.recipient.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_publish(self):
        for rec in self:
            if not rec.description:
                raise UserError("Please add notice content before publishing.")
            rec.is_published = True
            rec._send_notice_emails()

    def action_unpublish(self):
        for rec in self:
            rec.is_published = False

    def _send_notice_emails(self):
        self.ensure_one()
        users = self._get_target_users()
        if not users:
            return

        email_list = [
            u.partner_id.email
            for u in users
            if u.partner_id and u.partner_id.email
        ]
        if not email_list:
            return

        attachment_ids = self.attachment_ids.ids
        for email in email_list:
            self.env['mail.mail'].sudo().create({
                'subject': f'[Notice] {self.name}',
                'body_html': self.description or f'<p>{self.name}</p>',
                'email_to': email,
                'author_id': self.env.user.partner_id.id,
                'attachment_ids': [(6, 0, attachment_ids)],
                'auto_delete': True,
            }).send()

        self.message_post(
            body=f"Notice published and sent to {len(email_list)} user(s).",
            message_type='notification',
        )
