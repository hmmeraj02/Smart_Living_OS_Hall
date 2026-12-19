# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSl(models.Model):
    _name = 'dsl.sl'
    _description = 'Building'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Building Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Building Type ──
    sl_type = fields.Selection([
        ('male', 'Male Building'),
        ('female', 'Female Building'),
        ('combine', 'Combine'),
    ], string='Building Type', required=True, default='male', tracking=True)
    sl_type_id = fields.Many2one(
        'dsl.sl.type', string='SL Type', tracking=True,
        ondelete='set null')
    sl_search_code = fields.Char(related="sl_type_id.search_code")

    # ── Pictures ──
    picture = fields.Image(string='Cover Picture', max_width=512, max_height=512)
    image_ids = fields.One2many('dsl.sl.image', 'sl_id', string='Gallery')

    # ── Relations ──
    level_ids = fields.One2many('dsl.level', 'sl_id', string='Levels')
    room_ids = fields.One2many('dsl.room', 'sl_id', string='Rooms')

    # ── Computed counts ──
    level_count = fields.Integer(string='Levels', compute='_compute_counts', store=True)
    room_count = fields.Integer(string='Rooms', compute='_compute_counts', store=True)
    capacity = fields.Integer(
        string='Total Capacity', compute='_compute_capacity', store=True)

    company_id = fields.Many2one(
        'res.company', string='Company', default=lambda self: self.env.company)


    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl') or 'New')
        return super().create(vals_list)

    @api.depends('level_ids', 'room_ids')
    def _compute_counts(self):
        for rec in self:
            rec.level_count = len(rec.level_ids)
            rec.room_count = len(rec.room_ids)

    @api.depends('room_ids.capacity')
    def _compute_capacity(self):
        for rec in self:
            rec.capacity = sum(rec.room_ids.mapped('capacity'))


