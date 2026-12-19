# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlCoreComplainHall(models.Model):
    """
    Extends dsl.sl.core.complain with Hall-specific student and allocation fields.
    Depends on dsl_hall_core for dsl.sl.allocation.request and
    dsl_student for dsl.student.
    """
    _inherit = 'dsl.sl.core.complain'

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

    # ─────────────────────────────────────────────────────────────────
    # Onchange
    # ─────────────────────────────────────────────────────────────────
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
        """Auto-fill sl/level/room and responsible users from allocation."""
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
                # Auto-fill user from student
                if alloc.student_id and alloc.student_id.user_id:
                    rec.user_id = alloc.student_id.user_id
                # Fill responsible users
                if alloc.level_id and alloc.level_id.complain_responsible_user_ids:
                    rec.responsible_user_ids = alloc.level_id.complain_responsible_user_ids
            else:
                rec.sl_id = False
                rec.level_id = False
                rec.room_id = False
                rec.user_id = False
                rec.student_id = False
                rec.responsible_user_ids = False

    @api.onchange('sl_id')
    def _onchange_sl_id(self):
        """
        Override: handles sl_id changes in Hall context.
        - If sl_id changed to a different building than the allocation → clear allocation/student
        - If no allocation → apply base behaviour (reset level/room)
        """
        if self.allocation_id and self.sl_id != self.allocation_id.sl_id:
            # User manually changed the building — allocation is no longer valid
            self.allocation_id = False
            self.student_id = False
            self.user_id = False
            self.level_id = False
            self.room_id = False
            self.responsible_user_ids = False
        elif not self.allocation_id:
            # No allocation — reset dependent location fields (base behaviour)
            self.level_id = False
            self.room_id = False
            self.responsible_user_ids = False

    @api.onchange('level_id')
    def _onchange_level_id(self):
        """
        Override: handles level_id changes in Hall context.
        - If level_id changed to a different level than the allocation → clear allocation/student
        - If no allocation → reset dependent room
        - Sync responsible users from the selected level
        """
        if self.allocation_id and self.level_id != self.allocation_id.level_id:
            self.allocation_id = False
            self.student_id = False
            self.user_id = False
            self.room_id = False
        elif not self.allocation_id:
            self.room_id = False

        if self.level_id and self.level_id.complain_responsible_user_ids:
            self.responsible_user_ids = self.level_id.complain_responsible_user_ids
        else:
            self.responsible_user_ids = False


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
