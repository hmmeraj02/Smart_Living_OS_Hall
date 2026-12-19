# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlCoreRequisition(models.Model):
    """Extends dsl.sl with core requisition responsible users."""
    _inherit = 'dsl.sl'

    core_requisition_responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_core_req_responsible_users_rel',
        'sl_id',
        'user_id',
        string='Requisition Responsible Users',
        domain="[('share', '=', False)]",
        help='Users responsible for handling core requisitions from this Smart Living.',
    )
