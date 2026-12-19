# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslHallFacility(models.Model):
    _name = 'dsl.hall.facility'
    _description = 'Hall Facility'
    _order = 'sequence asc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Facility Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    description = fields.Html(string='Description', sanitize=True)
    picture = fields.Image(string='Picture', max_width=1024, max_height=1024)
    page = fields.Selection([
        ('room_facilities', 'Room & Facilities'),
        ('dining', 'Dining and Food'),
        ('maintenance', 'Maintenance'),
        ('utilities', 'Utilities & Smart Hall'),
        ('student_life', 'Student life & Community'),
    ], string='Page', default='room_facilities', required=True, tracking=True)
    publish = fields.Boolean(string='Published', default=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('dsl.hall.facility') or 'New'
        return super().create(vals_list)
