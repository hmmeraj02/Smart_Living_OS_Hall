# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


MONTH_SELECTION = [
    ('january', 'January'),
    ('february', 'February'),
    ('march', 'March'),
    ('april', 'April'),
    ('may', 'May'),
    ('june', 'June'),
    ('july', 'July'),
    ('august', 'August'),
    ('september', 'September'),
    ('october', 'October'),
    ('november', 'November'),
    ('december', 'December'),
]


class DslSemester(models.Model):
    _name = "dsl.semester"
    _description = "Semester"
    _inherit = ['mail.thread']
    _rec_name = "display_name"
    _order = "semester_no"

    code = fields.Char(
        string="Code",
        default="New",
        readonly=True,
        copy=False,
        tracking=True,
    )
    name = fields.Char(string="Name", required=True, tracking=True)
    semester_no = fields.Integer(string="Semester No.", tracking=True)
    semester_type_id = fields.Many2one(
        "dsl.semester.type",
        string="Semester Type",
        required=True,
        tracking=True,
    )
    start_month = fields.Selection(
        MONTH_SELECTION,
        string="Start Month",
        tracking=True,
    )
    end_month = fields.Selection(
        MONTH_SELECTION,
        string="End Month",
        tracking=True,
    )
    active = fields.Boolean(string="Active", default=True, tracking=True)
    note = fields.Text(string="Note")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        tracking=True,
    )

    display_name = fields.Char(
        string="Display Name",
        compute="_compute_display_name",
        store=True,
    )

    @api.depends("name", "semester_type_id", "semester_type_id.name")
    def _compute_display_name(self):
        for rec in self:
            if rec.name and rec.semester_type_id:
                rec.display_name = f"{rec.name} ({rec.semester_type_id.name})"
            else:
                rec.display_name = rec.name or ""

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.semester') or 'New'
                )
        return super().create(vals_list)

    def toggle_active(self):
        for rec in self:
            rec.active = not rec.active

    @api.model
    def _name_search(self, name='', domain=None, operator='ilike', limit=100, order=None):
        domain = domain or []
        if name:
            domain = [
                '|',
                ('name', operator, name),
                ('semester_type_id.name', operator, name),
            ] + domain
        return self._search(domain, limit=limit, order=order)
