# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlType(models.Model):
    _inherit = 'dsl.sl.type'

    # ── Dining Fields ──
    responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_type_responsible_user_rel',
        'sl_type_id', 'user_id',
        string='Responsible Users',
        domain=[('share', '=', False)],
        help='Only internal users. These users can recommend/approve dining applications.',
    )
    dining_registration_product_id = fields.Many2one(
        'product.product',
        string='Registration Product',
        ondelete='set null',
        help='Product used in invoice for dining registration fee.',
    )
    dining_registration_fee = fields.Float(
        string='Registration Fee',
        help='Amount charged as dining registration fee.',
    )
    dining_meal_product_id = fields.Many2one(
        'product.product',
        string='Meal Product',
        ondelete='set null',
        help='Product used in invoice lines for each session meal amount.',
    )
