# -*- coding: utf-8 -*-
from odoo import models, fields


class DslStudentGuardianInherit(models.Model):
    _inherit = 'dsl.student'

    guardian_ids = fields.Many2many(
        'dsl.sl.guardian',
        'dsl_student_guardian_rel',
        'student_id',
        'guardian_id',
        string='Guardians',
    )
