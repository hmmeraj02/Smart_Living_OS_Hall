from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    biotime_id = fields.Char(
        string='BioTime ID',
        index=True,
        copy=False,
        help='Employee ID/code used by BioTime (emp_code). Attendance logs are matched using this value.',
    )

    _sql_constraints = [
        ('unique_biotime_id', 'unique(biotime_id)', 'BioTime ID must be unique per employee.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'biotime_id' in vals:
                vals['biotime_id'] = (vals.get('biotime_id') or '').strip() or False
        records = super().create(vals_list)
        for employee in records.filtered('biotime_id'):
            self.env['biotime.attendance.log'].sudo().process_waiting_logs(employee.biotime_id)
        return records

    def write(self, vals):
        if 'biotime_id' in vals:
            vals['biotime_id'] = (vals.get('biotime_id') or '').strip() or False
        result = super().write(vals)
        if 'biotime_id' in vals and vals.get('biotime_id'):
            for employee in self.filtered('biotime_id'):
                self.env['biotime.attendance.log'].sudo().process_waiting_logs(employee.biotime_id)
        return result


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    biotime_daily_managed = fields.Boolean(
        string='BioTime Daily Attendance', default=False, copy=False, index=True, readonly=True,
        help='Technical flag: this row is managed from BioTime daily first/last punches.',
    )
    biotime_day = fields.Date(
        string='BioTime Day', copy=False, index=True, readonly=True,
        help='Bangladesh calendar day represented by this BioTime attendance row.',
    )
    biotime_in_log_id = fields.Many2one(
        'biotime.attendance.log', string='BioTime First Punch', copy=False,
        ondelete='set null', readonly=True,
    )
    biotime_out_log_id = fields.Many2one(
        'biotime.attendance.log', string='BioTime Last Punch', copy=False,
        ondelete='set null', readonly=True,
    )

    _sql_constraints = [
        (
            'uniq_biotime_daily_attendance',
            'unique(employee_id, biotime_day)',
            'Only one BioTime attendance record is allowed per employee per day.'
        ),
    ]
