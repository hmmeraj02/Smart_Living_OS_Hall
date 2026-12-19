# -*- coding: utf-8 -*-
from odoo import models, fields


class DslSlNoticeRecipientWizard(models.TransientModel):
    _name = 'dsl.sl.core.notice.recipient.wizard'
    _description = 'Notice Recipients Preview'

    notice_id = fields.Many2one('dsl.sl.core.notice', string='Notice', readonly=True)
    recipient_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_notice_wizard_user_rel',
        'wizard_id', 'user_id',
        string='Recipients',
        readonly=True,
    )
    recipient_count = fields.Integer(string='Total Recipients', readonly=True)
