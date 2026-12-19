# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlCoreRequisitionHall(models.Model):
    """
    Extends dsl.sl.core.requisition with Hall-specific student and allocation fields.
    Depends on dsl_hall_core for dsl.sl.allocation.request and
    dsl_student for dsl.student.
    user_id is auto-populated from student_id.user_id.
    """
    _inherit = 'dsl.sl.core.requisition'

    # ── Student / Allocation ──────────────────────────────────────────
    student_id = fields.Many2one(
        'dsl.student', string='Student', tracking=True,
    )
    allocation_id = fields.Many2one(
        'dsl.sl.allocation.request',
        string='Allocation',
        domain="[('state', '=', 'provost_approved')]",
        tracking=True,
    )

    # ── Student info (readonly) ───────────────────────────────────────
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

    # # ── Dynamic domain helpers ────────────────────────────────────────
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

    @api.depends('sl_id', 'level_id', 'room_id')
    def _compute_allocated_student_ids(self):
        for rec in self:
            domain = [('state', '=', 'provost_approved')]
            if rec.sl_id:
                domain.append(('sl_id', '=', rec.sl_id.id))
            if rec.level_id:
                domain.append(('level_id', '=', rec.level_id.id))
            if rec.room_id:
                domain.append(('room_id', '=', rec.room_id.id))
            allocations = self.env['dsl.sl.allocation.request'].sudo().search(domain)
            rec.allocated_student_ids = allocations.mapped('student_id')

    @api.depends('sl_id', 'level_id', 'room_id')
    def _compute_filtered_allocation_ids(self):
        for rec in self:
            domain = [('state', '=', 'provost_approved')]
            if rec.sl_id:
                domain.append(('sl_id', '=', rec.sl_id.id))
            if rec.level_id:
                domain.append(('level_id', '=', rec.level_id.id))
            if rec.room_id:
                domain.append(('room_id', '=', rec.room_id.id))
            rec.filtered_allocation_ids = self.env['dsl.sl.allocation.request'].sudo().search(domain)

    # ── Onchange ──────────────────────────────────────────────────────
    @api.onchange('student_id')
    def _onchange_student_id(self):
        """Auto-select the student's active approved allocation."""
        for rec in self:
            if rec.student_id:
                if not rec.allocation_id or rec.allocation_id.student_id != rec.student_id:
                    allocation = self.env['dsl.sl.allocation.request'].search([
                        ('student_id', '=', rec.student_id.id),
                        ('state', '=', 'provost_approved'),
                    ], limit=1)
                    if allocation:
                        rec.allocation_id = allocation
                        # Manually trigger allocation onchange to fill details
                        rec._onchange_allocation_id()
            else:
                rec.allocation_id = False
                rec.user_id = False

    @api.onchange('allocation_id')
    def _onchange_allocation_id(self):
        """Auto-fill sl/level/room, user_id and responsible users from allocation."""
        for rec in self:
            alloc = rec.allocation_id
            if alloc:
                # Sync student
                if rec.student_id != alloc.student_id:
                    rec.student_id = alloc.student_id
                # Fill location
                rec.sl_id = alloc.sl_id
                rec.level_id = alloc.level_id
                rec.room_id = alloc.room_id
                # Auto-fill user_id from student
                if alloc.student_id and alloc.student_id.user_id:
                    rec.user_id = alloc.student_id.user_id
                # Fill responsible users
                if alloc.sl_id and alloc.sl_id.core_requisition_responsible_user_ids:
                    rec.responsible_user_ids = alloc.sl_id.core_requisition_responsible_user_ids
            else:
                rec.sl_id = False
                rec.level_id = False
                rec.room_id = False
                rec.user_id = False
                rec.student_id = False

    @api.onchange('sl_id')
    def _onchange_sl_id(self):
        """
        Override: handles sl_id changes in Hall context.
        - If sl_id changed to a different building than the allocation → clear allocation/student
        - If no allocation → apply base behaviour (reset level/room)
        - Always sync sl_type_id and responsible users from the new sl_id
        """
        if self.allocation_id and self.sl_id != self.allocation_id.sl_id:
            # User manually changed the building — allocation is no longer valid
            self.allocation_id = False
            self.student_id = False
            self.user_id = False
            self.level_id = False
            self.room_id = False
        elif not self.allocation_id:
            # No allocation — reset dependent location fields (base behaviour)
            self.level_id = False
            self.room_id = False

        # Sync sl_type and responsible users from the selected building
        if self.sl_id:
            if self.sl_id.core_requisition_responsible_user_ids:
                self.responsible_user_ids = self.sl_id.core_requisition_responsible_user_ids


    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('default_sl_type_search_code') == 'SH':
            if 'sl_type_id' in fields_list and not res.get('sl_type_id'):
                sh_type = self.env['dsl.sl.type'].search(
                    [('search_code', '=', 'SH')], limit=1
                )
                if sh_type:
                    res['sl_type_id'] = sh_type.id
        return res
