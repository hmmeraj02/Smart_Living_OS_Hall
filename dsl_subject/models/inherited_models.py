# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DslStudentSubjectExt(models.Model):
    """Extends dsl.student with Faculty and Program fields."""
    _inherit = 'dsl.student'

    department_id = fields.Many2one(
        'dsl.department',
        string='Faculty',
        compute='_compute_department_id',
        store=True,
        readonly=False,
        tracking=True,
        index=True,
    )
    subject_id = fields.Many2one(
        'dsl.subject',
        string='Program',
        tracking=True,
        index=True,
    )
    program_name = fields.Char(
        string='Programs',
        related='subject_id.name',
        readonly=True,
    )
    subject_code = fields.Char(
        string='Program Code',
        related='subject_id.subject_code',
        store=True,
        readonly=True,
    )
    subject_ids = fields.Many2many(
        'dsl.subject',
        string='Programs',
        tracking=True,
        domain="[('department_id', '=?', department_id)]",
        index=True,
    )

    @api.depends('subject_id', 'subject_id.department_id')
    def _compute_department_id(self):
        for rec in self:
            rec.department_id = rec.subject_id.department_id

    @api.onchange('subject_id')
    def _onchange_subject_id(self):
        for rec in self:
            rec.department_id = rec.subject_id.department_id




