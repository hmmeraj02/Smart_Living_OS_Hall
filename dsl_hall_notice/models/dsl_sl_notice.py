# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlNotice(models.Model):
    _inherit = 'dsl.sl.core.notice'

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
