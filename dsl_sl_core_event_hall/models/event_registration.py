# -*- coding: utf-8 -*-
from odoo import models, fields, api


class EventRegistration(models.Model):
    _inherit = 'event.registration'

    # ── Student link ─────────────────────────────────────────────────
    sh_student_id = fields.Many2one(
        'dsl.student',
        string='Student',
        tracking=True,
        help='Hall student registering for this event.',
    )

    # ── Domain helper: eligible students (provost-approved Hall alloc) ─
    sh_eligible_student_ids = fields.Many2many(
        'dsl.student',
        string='Eligible Students',
        compute='_compute_sh_eligible_student_ids',
        help='Students with a provost-approved Hall allocation — used as domain.',
    )

    @api.depends('event_id')
    def _compute_sh_eligible_student_ids(self):
        allocs = self.env['dsl.sl.allocation.request'].search([
            ('state', '=', 'provost_approved'),
            ('sl_id.sl_type_id.search_code', '=', 'SH'),
        ])
        student_ids = allocs.mapped('student_id').ids
        for rec in self:
            rec.sh_eligible_student_ids = [(6, 0, student_ids)]

    # ── Allocation (auto-filled from student) ─────────────────────────
    sh_allocation_id = fields.Many2one(
        'dsl.sl.allocation.request',
        string='Hall Allocation',
        readonly=True,
        help='Active provost-approved Hall allocation for this student.',
    )

    # ── Related from allocation / student ────────────────────────────
    sh_sl_id = fields.Many2one(
        'dsl.sl',
        string='Hall',
        related='sh_allocation_id.sl_id',
        store=True,
        readonly=True,
    )
    sh_room_id = fields.Many2one(
        'dsl.room',
        string='Allocated Room',
        related='sh_allocation_id.room_id',
        store=True,
        readonly=True,
    )
    sh_student_registration_no = fields.Char(
        string='Registration No.',
        related='sh_student_id.student_registration_no',
        readonly=True,
    )
    sh_student_phone = fields.Char(
        string='Student Phone',
        related='sh_student_id.phone',
        readonly=True,
    )
    sh_student_email = fields.Char(
        string='Student Email',
        related='sh_student_id.email',
        readonly=True,
    )

    # ── Onchange: auto-fill attendee info + allocation ───────────────
    @api.onchange('sh_student_id')
    def _onchange_sh_student_id(self):
        student = self.sh_student_id
        if not student:
            return

        # Fill base event.registration attendee fields
        self.name = student.name or self.name
        self.email = student.email or self.email
        self.phone = student.phone or self.phone
        if student.partner_id:
            self.partner_id = student.partner_id

        # Find active Hall allocation
        alloc = self.env['dsl.sl.allocation.request'].search([
            ('student_id', '=', student.id),
            ('state', '=', 'provost_approved'),
            ('sl_id.sl_type_id.search_code', '=', 'SH'),
        ], limit=1)
        self.sh_allocation_id = alloc or False
