# -*- coding: utf-8 -*-
from odoo import models, fields


class DslStudentDisciplinaryLine(models.Model):
    _name = 'dsl.student.disciplinary.line'
    _description = 'Student Disciplinary Note'
    _order = 'date desc, id desc'

    student_id = fields.Many2one(
        'dsl.student',
        string='Student',
        required=True,
        ondelete='cascade',
    )

    code = fields.Char(
        string='Code',
        readonly=True,
        copy=False,
        default='New',
    )
    date = fields.Date(
        string='Date',
        required=True,
        default=fields.Date.context_today,
    )
    subject = fields.Char(string='Subject', required=True)
    reference = fields.Char(string='Reference')
    description = fields.Text(string='Description')
    decision = fields.Text(string='Decision')

    # ── Sequence generation ────────────────────────────────────────────────────
    def _generate_code(self):
        return self.env['ir.sequence'].next_by_code('dsl.student.disciplinary') or 'New'

    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self._generate_code()
        return super().create(vals_list)
