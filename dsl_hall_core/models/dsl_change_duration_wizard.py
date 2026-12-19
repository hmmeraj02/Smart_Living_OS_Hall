# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
import calendar

class DslChangeDurationWizard(models.TransientModel):
    _name = 'dsl.change.duration.wizard'
    _description = 'Change Duration Wizard'

    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Allocation', required=True)
    
    def _get_year_selection(self):
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(2000, current_year + 20)]

    semester_type_id = fields.Many2one('dsl.semester.type', string='Semester Type', required=True)
    semester_id = fields.Many2one('dsl.semester', string='Semester', required=True, domain="[('semester_type_id', '=', semester_type_id)]")
    semester_year = fields.Selection(_get_year_selection, string='Semester Year', required=True)
    start_date = fields.Date(string='Start Date', required=True)
    end_date = fields.Date(string='End Date', required=True)

    @api.onchange('semester_id', 'semester_year')
    def _onchange_semester_dates(self):
        if self.semester_id and self.semester_year:
            month_map = {
                'january': 1, 'february': 2, 'march': 3, 'april': 4,
                'may': 5, 'june': 6, 'july': 7, 'august': 8,
                'september': 9, 'october': 10, 'november': 11, 'december': 12
            }
            year = int(self.semester_year)
            if self.semester_id.start_month:
                m = month_map.get(self.semester_id.start_month, 1)
                self.start_date = date(year, m, 1)
                self.end_date = self.start_date + relativedelta(years=4, days=-1)
            elif self.semester_id.end_month:
                m = month_map.get(self.semester_id.end_month, 12)
                last_day = calendar.monthrange(year, m)[1]
                self.end_date = date(year, m, last_day) + relativedelta(years=4)

    def action_confirm(self):
        self.ensure_one()
        if self.allocation_id:
            self.allocation_id.write({
                'semester_type_id': self.semester_type_id.id,
                'semester_id': self.semester_id.id,
                'semester_year': self.semester_year,
                'start_date': self.start_date,
                'end_date': self.end_date,
            })
