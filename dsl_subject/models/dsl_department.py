# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslDepartment(models.Model):
    _name = 'dsl.department'
    _description = 'Academic Faculty'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'name asc'

    # ── Identity ──────────────────────────────────────────────────────────────
    code = fields.Char(
        string='Code',
        default='New',
        readonly=True,
        copy=False,
        tracking=True,
    )
    department_code = fields.Char(
        string='Faculty Code',
        tracking=True,
        help='Short/manual faculty identifier (e.g. FBE, FE, FSIT).',
    )
    name = fields.Char(
        string='Faculty Name',
        required=True,
        tracking=True,
    )
    note = fields.Text(string='Note', tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)

    # ── Relations ─────────────────────────────────────────────────────────────
    subject_ids = fields.One2many(
        'dsl.subject',
        'department_id',
        string='Programs',
    )
    subject_count = fields.Integer(
        string='Programs',
        compute='_compute_subject_count',
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        tracking=True,
    )

    # ── SQL Constraints ───────────────────────────────────────────────────────
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Faculty code must be unique!'),
    ]

    # ── Computes ──────────────────────────────────────────────────────────────
    @api.depends('subject_ids')
    def _compute_subject_count(self):
        for rec in self:
            rec.subject_count = len(rec.subject_ids)

    # ── ORM ───────────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.department') or 'New'
                )
        return super().create(vals_list)

    # ── Actions ───────────────────────────────────────────────────────────────
    def action_view_subjects(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Programs'),
            'res_model': 'dsl.subject',
            'view_mode': 'list,form',
            'domain': [('department_id', '=', self.id)],
            'context': {'default_department_id': self.id},
        }
