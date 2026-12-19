# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslLevel(models.Model):
    _name = 'dsl.level'
    _description = 'Level / Floor'
    _order = 'sl_id, name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Level Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Pictures ──
    picture = fields.Image(string='Cover Picture', max_width=512, max_height=512)
    image_ids = fields.One2many('dsl.level.image', 'level_id', string='Gallery')

    # ── Relations ──
    sl_id = fields.Many2one(
        'dsl.sl', string='Buidling', required=True,
        ondelete='cascade', tracking=True, index=True)
    room_ids = fields.One2many('dsl.room', 'level_id', string='Rooms')

    # ── Computed ──
    room_count = fields.Integer(string='Rooms', compute='_compute_room_count', store=True)
    capacity = fields.Integer(string='Capacity', compute='_compute_capacity', store=True)


    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.level') or 'New')
        return super().create(vals_list)

    @api.depends('room_ids')
    def _compute_room_count(self):
        for rec in self:
            rec.room_count = len(rec.room_ids)

    @api.depends('room_ids.capacity')
    def _compute_capacity(self):
        for rec in self:
            rec.capacity = sum(rec.room_ids.mapped('capacity'))


