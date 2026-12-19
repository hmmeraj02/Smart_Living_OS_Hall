# -*- coding: utf-8 -*-
from datetime import date
from odoo import models, fields, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    sl_allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Hall Allocation', copy=False)
    sl_allocation_renew_id = fields.Many2one('dsl.sl.allocation.renew', string='Hall Renewal', copy=False)
    sl_transfer_id = fields.Many2one('dsl.sl.room.transfer', string='Room Transfer', copy=False, index=True)
    sl_late_fee_source_move_id = fields.Many2one('account.move', string='Late Fee Source Invoice', copy=False, index=True)
    sl_direct_late_fee_move_id = fields.Many2one('account.move', string='Direct Late Fee Invoice', copy=False, index=True)

    def _get_year_selection(self):
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(2000, current_year + 20)]

    semester_type_id = fields.Many2one('dsl.semester.type', string='Semester Type', tracking=True)
    semester_id = fields.Many2one('dsl.semester', string='Semester', tracking=True, domain="[('semester_type_id', '=', semester_type_id)]")
    semester_year = fields.Selection(_get_year_selection, string='Semester Year', tracking=True)
    start_date = fields.Date(string='Start Date', tracking=True)
    end_date = fields.Date(string='End Date', tracking=True)

    @api.onchange('semester_type_id')
    def _onchange_semester_type_id(self):
        if self.semester_id and self.semester_type_id and self.semester_id.semester_type_id != self.semester_type_id:
            self.semester_id = False

    @api.onchange('sl_allocation_id')
    def _onchange_sl_allocation_id(self):
        if self.sl_allocation_id:
            alloc = self.sl_allocation_id
            if alloc.semester_type_id:
                self.semester_type_id = alloc.semester_type_id
            if alloc.semester_id:
                self.semester_id = alloc.semester_id
            if alloc.semester_year:
                self.semester_year = alloc.semester_year
            if alloc.start_date:
                self.start_date = alloc.start_date
            if alloc.end_date:
                self.end_date = alloc.end_date

    @api.onchange('sl_allocation_renew_id')
    def _onchange_sl_allocation_renew_id(self):
        if self.sl_allocation_renew_id:
            renew = self.sl_allocation_renew_id
            if renew.semester_type_id:
                self.semester_type_id = renew.semester_type_id
            if renew.semester_id:
                self.semester_id = renew.semester_id
            if renew.semester_year:
                self.semester_year = renew.semester_year
            if renew.start_date:
                self.start_date = renew.start_date
            if renew.end_date:
                self.end_date = renew.end_date
