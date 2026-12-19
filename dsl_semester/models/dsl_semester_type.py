# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class DslSemesterType(models.Model):
    _name = "dsl.semester.type"
    _description = "Semester Type"
    _inherit = ['mail.thread']
    _rec_name = "name"
    _order = "name"

    code = fields.Char(
        string="Code",
        default="New",
        readonly=True,
        copy=False,
        tracking=True,
    )
    name = fields.Char(string="Name", required=True, tracking=True)
    active = fields.Boolean(string="Active", default=True, tracking=True)
    note = fields.Text(string="Note")

    semester_ids = fields.One2many(
        "dsl.semester", "semester_type_id",
        string="Semesters",
    )
    semester_count = fields.Integer(
        string="Semesters",
        compute="_compute_semester_count",
    )

    _sql_constraints = [
        ('name_unique', 'unique(name)', 'Semester type name must be unique!'),
        ('code_unique', 'unique(code)', 'Semester type code must be unique!'),
    ]

    def _compute_semester_count(self):
        for rec in self:
            rec.semester_count = len(rec.semester_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.semester.type') or 'New'
                )
        return super().create(vals_list)

    def toggle_active(self):
        for rec in self:
            rec.active = not rec.active

    def action_open_semesters(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Semesters"),
            "res_model": "dsl.semester",
            "view_mode": "list,form",
            "domain": [("semester_type_id", "=", self.id)],
            "context": {"default_semester_type_id": self.id},
            "target": "current",
        }
