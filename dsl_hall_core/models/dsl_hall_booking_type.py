# -*- coding: utf-8 -*-
from odoo import models, fields


class DslHallBookingType(models.Model):
    _name = 'dsl.hall.booking.type'
    _description = 'Hall Booking Type'
    _order = 'sequence, name'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(string='Code')
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    note = fields.Text(string='Note')
