# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoomType(models.Model):
    _name = 'dsl.room.type'
    _description = 'Room Type'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Room Type Name', required=True, tracking=True)
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')
    capacity = fields.Integer(string='Capacity (persons)', default=1, tracking=True)
    room_count = fields.Integer(string='Rooms', compute='_compute_room_count')
    # SL Type — set directly on room type to control residence visibility
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        tracking=True,
    )
    sl_type_code = fields.Char(
        related='sl_type_id.search_code',
        store=True,
        readonly=True,
        string='SL Type Code',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.room.type') or 'New')
        return super().create(vals_list)

    @api.depends('room_count')
    def _compute_room_count(self):
        Room = self.env['dsl.room']
        for rec in self:
            rec.room_count = Room.search_count([('room_type_id', '=', rec.id)])
