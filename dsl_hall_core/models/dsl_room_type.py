# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslRoomRent(models.Model):
    _name = 'dsl.room.rent'
    _description = 'Room Rent Entry'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    room_type_id = fields.Many2one(
        'dsl.room.type', string='Room Type', required=True, ondelete='cascade')
    name = fields.Char(string='Description', required=True)
    amount = fields.Float(string='Amount', required=True, digits=(10, 2))
    booking_type_id = fields.Many2one(
        'dsl.hall.booking.type',
        string='Booking Type',
        required=True,
    )
    semester_type_id = fields.Many2one('dsl.semester.type', string='Semester Type')
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id)
    note = fields.Text(string='Note')
    is_publish = fields.Boolean(default=True, tracking=True)


class DslRoomType(models.Model):
    _inherit = 'dsl.room.type'

    registration_fee = fields.Float(string='Registration Fee', digits=(10, 2), tracking=True)
    rent_ids = fields.One2many('dsl.room.rent', 'room_type_id', string='Rent Entries')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # When creating from Hall Management (SH context), default sl_type_id to Student Hall
        if self.env.context.get('default_sl_type_search_code') == 'SH':
            if 'sl_type_id' in fields_list and not res.get('sl_type_id'):
                sh_type = self.env['dsl.sl.type'].search(
                    [('search_code', '=', 'SH')], limit=1
                )
                if sh_type:
                    res['sl_type_id'] = sh_type.id
        return res


