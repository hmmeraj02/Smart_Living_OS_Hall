# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date


class DslStudentHallAllocation(models.Model):
    """Extend dsl.student to add Hall Allocation history smart button and multi-field search."""
    _inherit = 'dsl.student'
    _rec_names_search = ['name', 'student_id_string', 'student_registration_no', 'email', 'mobile', 'phone']

    hall_allocation_ids = fields.One2many(
        'dsl.sl.allocation.request',
        'student_id',
        string='Hall Allocations',
    )
    hall_allocation_count = fields.Integer(
        string='Hall Allocations',
        compute='_compute_hall_allocation_count',
    )

    def _get_year_selection(self):
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(2000, current_year + 20)]

    @api.depends('hall_allocation_ids')
    def _compute_hall_allocation_count(self):
        for rec in self:
            rec.hall_allocation_count = len(rec.hall_allocation_ids)

    def action_open_hall_allocations(self):
        self.ensure_one()
        return {
            'name': 'Hall Allocation History',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.allocation.request',
            'view_mode': 'list,form',
            'domain': [('student_id', '=', self.id)],
            'context': {'default_student_id': self.id},
        }

    # =========================================================================
    # Display Name & Search
    # =========================================================================

    @api.depends('name', 'student_id_string', 'student_registration_no')
    def _compute_display_name(self):
        for rec in self:
            suffix = rec.student_registration_no or rec.student_id_string
            if suffix and rec.name:
                rec.display_name = f"{rec.name} ({suffix})"
            else:
                rec.display_name = rec.name or ""

    @api.model
    def _name_search(self, name='', domain=None, operator='ilike', limit=100, order=None):
        domain = list(domain or [])
        if name:
            domain = [
                '|', '|', '|', '|', '|',
                ('name', operator, name),
                ('student_id_string', operator, name),
                ('student_registration_no', operator, name),
                ('email', operator, name),
                ('mobile', operator, name),
                ('phone', operator, name),
            ] + domain
        return self._search(domain, limit=limit, order=order)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        args = list(args or [])
        if name:
            args = [
                '|', '|', '|', '|', '|',
                ('name', operator, name),
                ('student_id_string', operator, name),
                ('student_registration_no', operator, name),
                ('email', operator, name),
                ('mobile', operator, name),
                ('phone', operator, name),
            ] + args
        records = self.search(args, limit=limit)
        return [(rec.id, rec.display_name) for rec in records]
