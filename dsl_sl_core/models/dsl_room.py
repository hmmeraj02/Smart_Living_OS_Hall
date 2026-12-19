# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoom(models.Model):
    _name = 'dsl.room'
    _description = 'Room'
    _order = 'sl_id, level_id, name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(string='Room Name / Number', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── Pictures ──
    picture = fields.Image(string='Cover Picture', max_width=512, max_height=512)
    image_ids = fields.One2many('dsl.room.image', 'room_id', string='Gallery')

    # ── Relations ──
    level_id = fields.Many2one(
        'dsl.level', string='Level', required=True,
        ondelete='restrict', tracking=True, index=True)
    sl_id = fields.Many2one(
        'dsl.sl', string='Building', store=True, index=True)
    room_type_id = fields.Many2one(
        'dsl.room.type', string='Room Type',
        required=True, tracking=True, ondelete='restrict')

    sl_type_id = fields.Many2one(
        related="room_type_id.sl_type_id",
    )
    sl_type_code = fields.Char(
        related='room_type_id.sl_type_code',
    )

    # ── Capacity (from Room Type) ──
    capacity = fields.Integer(string='Capacity', related='room_type_id.capacity', store=True, readonly=True)

    allocated_user_ids = fields.Many2many('res.users', 'room_user_rel', 'room_id', 'user_id', string='Allocated User', tracking=True)

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.room') or 'New')
        res = super(DslRoom, self).create(vals_list)
        return res

