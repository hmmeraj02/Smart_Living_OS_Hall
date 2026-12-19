# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlImage(models.Model):
    _name = 'dsl.sl.image'
    _description = 'Building Image'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    sl_id = fields.Many2one('dsl.sl', string='Smart Living', required=True, ondelete='cascade')
    name = fields.Char(string='Caption')
    image = fields.Image(string='Image', required=True, max_width=1920, max_height=1920)


class DslLevelImage(models.Model):
    _name = 'dsl.level.image'
    _description = 'Level Image'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    level_id = fields.Many2one('dsl.level', string='Level', required=True, ondelete='cascade')
    name = fields.Char(string='Caption')
    image = fields.Image(string='Image', required=True, max_width=1920, max_height=1920)


class DslRoomImage(models.Model):
    _name = 'dsl.room.image'
    _description = 'Room Image'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    room_id = fields.Many2one('dsl.room', string='Room', required=True, ondelete='cascade')
    name = fields.Char(string='Caption')
    image = fields.Image(string='Image', required=True, max_width=1920, max_height=1920)
