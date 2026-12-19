# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlNoticeStudent(models.Model):
    _inherit = 'dsl.sl.core.notice'

    # ── Extend target Selection ────────────────────────────────────────
    target = fields.Selection(
        selection_add=[
            ('all_students', 'All Students'),
            ('by_student',   'By Student'),
            ('by_gender',    'By Gender'),
        ],
        ondelete={
            'all_students': 'cascade',
            'by_student':   'cascade',
            'by_gender':    'cascade',
        },
    )

    # ── By Student ────────────────────────────────────────────────────
    student_ids = fields.Many2many(
        'dsl.student',
        'dsl_sl_notice_student_rel',
        'notice_id', 'student_id',
        string='Students',
    )

    # ── By Gender ─────────────────────────────────────────────────────
    gender = fields.Selection([
        ('male',    'Male'),
        ('female',  'Female'),
        ('combine', 'Both (Male & Female)'),
    ], string='Gender', tracking=True)

    # ─────────────────────────────────────────────────────────────────
    # Extend compute depends to include new fields
    # ─────────────────────────────────────────────────────────────────
    @api.depends('target', 'sl_ids', 'level_ids', 'room_ids', 'user_ids',
                 'student_ids', 'gender')
    def _compute_recipient_count(self):
        """Re-declare with extended depends so count recalculates when
        student_ids or gender changes."""
        for rec in self:
            rec.recipient_count = len(rec._get_target_users())

    # ─────────────────────────────────────────────────────────────────
    # Extended Targeting Logic
    # ─────────────────────────────────────────────────────────────────
    def _get_target_users(self):
        """Handle student-based targets; fall back to parent for others."""
        if self.target == 'all_students':
            students = self.env['dsl.student'].search([
                ('user_id', '!=', False),
                ('active',  '=', True),
            ])
            return students.mapped('user_id')

        elif self.target == 'by_student':
            if not self.student_ids:
                return self.env['res.users']
            return self.student_ids.filtered('user_id').mapped('user_id')

        elif self.target == 'by_gender':
            domain = [('user_id', '!=', False), ('active', '=', True)]
            if self.gender and self.gender != 'combine':
                domain.append(('gender', '=', self.gender))
            students = self.env['dsl.student'].search(domain)
            return students.mapped('user_id')

        # All room-based targets handled by parent
        return super()._get_target_users()
