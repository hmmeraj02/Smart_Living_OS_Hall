# -*- coding: utf-8 -*-

import re
from odoo import models, fields, api

MONTH_MAP = {
    1: 'Jan', 2: 'Feb', 3: 'Mar', 4: 'Apr', 5: 'May', 6: 'Jun',
    7: 'Jul', 8: 'Aug', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dec'
}


class BillBudgetRefMixin(models.AbstractModel):
    _name = 'bill.budget.ref.mixin'
    _description = 'Bill and Budget Reference Generator Mixin'

    @api.model
    def _get_ref_code(self, seq_code, prefix, date_val=None):
        """
        Generate auto reference code in format:
        <PREFIX>/CI/<Month>/<YY>-<SERIAL>
        e.g. JOB/CI/Jan/26-0001, BUD/CI/Jan/26-0002
        Serial numbers reset each year.
        """
        if date_val:
            try:
                date_val = fields.Date.to_date(date_val)
            except Exception:
                date_val = None
        if not date_val:
            date_val = fields.Date.today()

        month_str = MONTH_MAP.get(date_val.month, 'Jan')
        year_str = str(date_val.year)[-2:]

        seq = self.env['ir.sequence'].sudo().search([('code', '=', seq_code)], limit=1)
        if not seq:
            seq = self.env['ir.sequence'].sudo().create({
                'name': f"{prefix} Reference Sequence",
                'code': seq_code,
                'padding': 4,
                'number_next': 1,
                'number_increment': 1,
                'use_date_range': True,
                'company_id': False,
            })

        seq_num = seq.next_by_id(sequence_date=date_val) or '0001'
        if seq_num and seq_num.isdigit():
            clean_num = seq_num.zfill(4)
        else:
            digits = re.findall(r'\d+', seq_num or '')
            clean_num = digits[-1].zfill(4) if digits else '0001'

        return f"{prefix}/CI/{month_str}/{year_str}-{clean_num}"

