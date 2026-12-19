# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class DslSubject(models.Model):
    _name = 'dsl.subject'
    _description = 'Academic Program'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _rec_names_search = ['subject_code', 'name', 'code']
    _order = 'department_id, name asc'

    # ── Identity ──────────────────────────────────────────────────────────────
    code = fields.Char(
        string='Code',
        default='New',
        readonly=True,
        copy=False,
        tracking=True,
    )
    subject_code = fields.Char(
        string='Program Code',
        tracking=True,
        help='Short/manual program identifier (e.g. BBA, CSE, MBA).',
    )
    name = fields.Char(
        string='Program Name',
        required=True,
        tracking=True,
    )
    note = fields.Text(string='Note', tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)

    # ── Relations ─────────────────────────────────────────────────────────────
    department_id = fields.Many2one(
        'dsl.department',
        string='Faculty',
        ondelete='restrict',
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        tracking=True,
    )

    # ── Display ───────────────────────────────────────────────────────────────
    display_name_full = fields.Char(
        string='Full Name',
        compute='_compute_display_name_full',
        store=True,
    )

    # ── SQL Constraints ───────────────────────────────────────────────────────
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Program code must be unique!'),
    ]

    # ── Computes ──────────────────────────────────────────────────────────────
    @api.depends('name', 'subject_code')
    @api.depends_context('show_subject_code_only')
    def _compute_display_name(self):
        show_code_only = self.env.context.get('show_subject_code_only')
        for rec in self:
            if show_code_only:
                rec.display_name = rec.subject_code or rec.name or ''
            else:
                rec.display_name = rec.name or ''

    @api.depends('name', 'subject_code', 'department_id.department_code')
    def _compute_display_name_full(self):
        for rec in self:
            parts = []
            if rec.subject_code:
                parts.append(rec.subject_code)
            parts.append(rec.name or '')
            rec.display_name_full = ' - '.join(filter(None, parts))

    # ── ORM ───────────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.subject') or 'New'
                )
        return super().create(vals_list)
