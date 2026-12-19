# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlCoreVenueHall(models.Model):
    """
    Extends dsl.sl.core.venue with Hall-specific student and allocation fields.
    - Only students with a provost-approved allocation in the booked Smart Living
      can submit a venue reservation.
    - Selecting student auto-fills allocation and all location fields.
    - Selecting allocation auto-fills student and all location fields.
    - Changing sl_id / level_id / room_id narrows the student/allocation domain.
    """
    _inherit = 'dsl.sl.core.venue'

    # ── Student / Allocation ────────────────────────────────────────
    student_id = fields.Many2one(
        'dsl.student', string='Student',
        tracking=True,
    )
    allocation_id = fields.Many2one(
        'dsl.sl.allocation.request',
        string='Hall Allocation',
        domain="[('state', '=', 'provost_approved')]",
        tracking=True,
    )

    # ── Student readonly info ───────────────────────────────────────
    student_id_string = fields.Char(
        related='student_id.student_id_string',
        string='Student ID', store=True,
    )
    student_registration_no = fields.Char(
        related='student_id.student_registration_no',
        string='Registration No',
    )
    student_phone = fields.Char(related='student_id.phone', string='Phone')
    student_email = fields.Char(related='student_id.email', string='Email')

    # ── Student's current allocated location (readonly display) ─────
    alloc_sl_id = fields.Many2one(
        'dsl.sl',
        string='Allocated Building',
        related='allocation_id.sl_id',
        readonly=True, store=False,
    )
    alloc_level_id = fields.Many2one(
        'dsl.level',
        string='Allocated Level',
        related='allocation_id.level_id',
        readonly=True, store=False,
    )
    alloc_room_id = fields.Many2one(
        'dsl.room',
        string='Allocated Room',
        related='allocation_id.room_id',
        readonly=True, store=False,
    )

    # ── Student's Current Location filter (drives student/allocation domain) ─
    current_loc_sl_id = fields.Many2one(
        'dsl.sl',
        string='Building (Current)',
        domain="[('sl_search_code', '=', 'SH')]",
        store=False,
        help='Filter students/allocations by the building where the student currently lives.',
    )
    current_loc_level_id = fields.Many2one(
        'dsl.level',
        string='Level (Current)',
        domain="[('sl_id', '=', current_loc_sl_id)]",
        store=False,
    )
    current_loc_room_id = fields.Many2one(
        'dsl.room',
        string='Room (Current)',
        domain="[('level_id', '=', current_loc_level_id)]",
        store=False,
    )


    # ── Dynamic domain helpers ──────────────────────────────────────
    allocated_student_ids = fields.Many2many(
        'dsl.student',
        compute='_compute_allocated_student_ids',
        string='Allocated Students (domain helper)',
    )
    filtered_allocation_ids = fields.Many2many(
        'dsl.sl.allocation.request',
        compute='_compute_filtered_allocation_ids',
        string='Filtered Allocations (domain helper)',
    )

    @api.depends('student_id', 'current_loc_sl_id', 'current_loc_level_id', 'current_loc_room_id')
    def _compute_allocated_student_ids(self):
        """Students with approved allocations, filtered by current location selectors."""
        for rec in self:
            domain = [('state', '=', 'provost_approved')]
            if rec.current_loc_sl_id:
                domain.append(('sl_id', '=', rec.current_loc_sl_id.id))
            if rec.current_loc_level_id:
                domain.append(('level_id', '=', rec.current_loc_level_id.id))
            if rec.current_loc_room_id:
                domain.append(('room_id', '=', rec.current_loc_room_id.id))
            allocations = self.env['dsl.sl.allocation.request'].sudo().search(domain)
            rec.allocated_student_ids = allocations.mapped('student_id')

    @api.depends('student_id', 'current_loc_sl_id', 'current_loc_level_id', 'current_loc_room_id')
    def _compute_filtered_allocation_ids(self):
        """Approved allocations filtered by student and/or current location."""
        for rec in self:
            domain = [('state', '=', 'provost_approved')]
            if rec.student_id:
                domain.append(('student_id', '=', rec.student_id.id))
            if rec.current_loc_sl_id:
                domain.append(('sl_id', '=', rec.current_loc_sl_id.id))
            if rec.current_loc_level_id:
                domain.append(('level_id', '=', rec.current_loc_level_id.id))
            if rec.current_loc_room_id:
                domain.append(('room_id', '=', rec.current_loc_room_id.id))
            rec.filtered_allocation_ids = self.env['dsl.sl.allocation.request'].sudo().search(domain)

    # ── Location filter onchanges (cascade clearing) ────────────────
    # @api.onchange('current_loc_sl_id')
    # def _onchange_current_loc_sl_id(self):
    #     self.current_loc_level_id = False
    #     self.current_loc_room_id = False
    #
    # @api.onchange('current_loc_level_id')
    # def _onchange_current_loc_level_id(self):
    #     self.current_loc_room_id = False


    # ── Onchange ───────────────────────────────────────────────────
    @api.onchange('student_id')
    def _onchange_student_id_hall(self):
        """Student → find their approved allocation; does NOT touch venue location."""
        for rec in self:
            if rec.student_id:
                if (not rec.allocation_id
                        or rec.allocation_id.student_id != rec.student_id):
                    alloc = self.env['dsl.sl.allocation.request'].search([
                        ('student_id', '=', rec.student_id.id),
                        ('state', '=', 'provost_approved'),
                    ], limit=1)
                    rec.allocation_id = alloc or False
                if rec.student_id.user_id:
                    rec.user_id = rec.student_id.user_id
            else:
                rec.allocation_id = False
                rec.user_id = False

    @api.onchange('allocation_id')
    def _onchange_allocation_id_hall(self):
        """Allocation → sync student, user_id AND current location display."""
        for rec in self:
            alloc = rec.allocation_id
            if alloc:
                if alloc.student_id and rec.student_id != alloc.student_id:
                    rec.student_id = alloc.student_id
                if alloc.student_id and alloc.student_id.user_id:
                    rec.user_id = alloc.student_id.user_id
                # Populate current location from allocation
                rec.current_loc_sl_id = alloc.sl_id
                rec.current_loc_level_id = alloc.level_id
                rec.current_loc_room_id = alloc.room_id
            else:
                rec.user_id = False
                rec.student_id = False
                rec.current_loc_sl_id = False
                rec.current_loc_level_id = False
                rec.current_loc_room_id = False

    # ── Eligibility validation ─────────────────────────────────────
    def _validate_hall_eligibility(self):
        """Raise if the student has no provost-approved allocation in the booked SL."""
        for rec in self:
            if rec.sl_type_code == 'SH':
                if not rec.student_id:
                    raise UserError(
                        "Please select a student before submitting a venue booking."
                    )
                if not rec.sl_id:
                    raise UserError(
                        "Please select a Smart Living (Hall) before submitting."
                    )
                alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                    ('student_id', '=', rec.student_id.id),
                    ('sl_id', '=', rec.sl_id.id),
                    ('state', '=', 'provost_approved'),
                ], limit=1)
                if not alloc:
                    raise UserError(
                        f"Student '{rec.student_id.name}' does not have an approved "
                        f"allocation in '{rec.sl_id.name}'. "
                        f"Only students residing in this hall can book venue rooms."
                    )


    # ── Override action_submit ─────────────────────────────────────
    def action_submit(self):
        """Validate hall eligibility then delegate to base action_submit."""
        self._validate_hall_eligibility()
        self.current_loc_sl_id = self.allocation_id.sl_id
        self.current_loc_level_id = self.allocation_id.level_id
        self.current_loc_room_id = self.allocation_id.room_id
        return super().action_submit()

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # When creating from Hall Management (SH context), default sl_type_id to Student Hall
        if self.env.context.get('default_sl_type_search_code') == 'SH':
            if 'sl_type_id' in fields_list and not res.get('sl_type_id'):
                sh_type = self.env['dsl.sl.type'].search(
                    [('search_code', '=', 'SH')], limit=1
                )
                if sh_type:
                    res['sl_type_id'] = sh_type.id
        return res

    # ── Dashboard data API ──────────────────────────────────────────
    @api.model
    def get_hall_venue_dashboard_data(self):
        """Return venue booking summary for the Hall backend dashboard.
        Scoped to venues belonging to Hall-type Smart Livings (SH).
        Returns dict with pending_verify, pending_approve, allocated lists.
        """
        base_domain = [('sl_id.sl_type_id.search_code', '=', 'SH')]

        def _fmt(recs):
            return [{
                'id':      r.id,
                'name':    r.name or '',
                'student': r.student_id.name if r.student_id else '',
                'room':    r.room_id.name if r.room_id else '',
                'hall':    r.sl_id.name if r.sl_id else '',
                'start':   str(r.start_datetime) if r.start_datetime else '',
            } for r in recs]

        pending_verify  = self.search(base_domain + [('state', '=', 'submit')],  order='id desc', limit=20)
        pending_approve = self.search(base_domain + [('state', '=', 'verify')],  order='id desc', limit=20)
        allocated       = self.search(base_domain + [('state', '=', 'allocate')], order='id desc', limit=20)

        return {
            'pending_verify':  _fmt(pending_verify),
            'pending_approve': _fmt(pending_approve),
            'allocated':       _fmt(allocated),
        }