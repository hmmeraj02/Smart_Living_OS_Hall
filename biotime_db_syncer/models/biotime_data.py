# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BiotimeData(models.Model):
    _name = 'biotime.data'
    _description = 'BioTime Attendance Log'
    _order = 'punch_time desc, id desc'

    connection_id = fields.Many2one('biotime.connection', string="BioTime Connection", ondelete="cascade", index=True)
    biotime_id = fields.Integer("BioTime ID", index=True, help="Original primary key ID in BioTime iclock_transaction table.")

    emp_code = fields.Char("Employee Code", required=True, index=True)
    employee_id = fields.Many2one('hr.employee', string="Employee", compute='_compute_employee_id', store=True, index=True)
    
    punch_time = fields.Datetime("Punch Time", required=True, index=True)
    punch_state = fields.Char("Punch State (Raw)", index=True)
    punch_type = fields.Selection([
        ('check_in', 'Check-In'),
        ('check_out', 'Check-Out'),
        ('break_out', 'Break-Out'),
        ('break_in', 'Break-In'),
        ('overtime_in', 'Overtime-In'),
        ('overtime_out', 'Overtime-Out'),
        ('other', 'Other / General Punch')
    ], string="Punch Type", compute="_compute_punch_type", store=True, index=True)

    verify_type = fields.Integer("Verify Type")
    verify_method = fields.Char("Verification Method", compute="_compute_verify_method", store=True)
    work_code = fields.Char("Work Code")

    terminal_sn = fields.Char("Terminal Serial Number", index=True)
    terminal_alias = fields.Char("Terminal Alias")
    area_alias = fields.Char("Area Alias")

    longitude = fields.Float("Longitude", digits=(10, 7))
    latitude = fields.Float("Latitude", digits=(10, 7))
    gps_location = fields.Text("GPS Location")
    mobile = fields.Char("Mobile")

    source = fields.Integer("Source")
    purpose = fields.Integer("Purpose")
    crc = fields.Char("CRC")
    is_attendance = fields.Integer("Is Attendance Flag")
    reserved = fields.Char("Reserved")

    upload_time = fields.Datetime("Upload Time")
    sync_status = fields.Integer("Sync Status")
    sync_time = fields.Datetime("Sync Time")
    is_mask = fields.Integer("Mask Detected")
    temperature = fields.Float("Body Temperature", digits=(4, 2))

    emp_id = fields.Integer("BioTime Employee ID")
    terminal_id = fields.Integer("BioTime Terminal ID")
    company_code = fields.Char("Company Code")

    attendance_id = fields.Many2one('hr.attendance', string="HR Attendance", readonly=True, copy=False, index=True)
    is_processed = fields.Boolean("Processed to Attendance", default=False, index=True, copy=False)
    process_error = fields.Text("Processing Note / Error", readonly=True, copy=False)

    _sql_constraints = [
        ('unique_connection_biotime_id', 'unique(connection_id, biotime_id)',
         'A record with this BioTime Transaction ID already exists for this connection!')
    ]

    @api.depends('emp_code')
    def _compute_employee_id(self):
        """Match emp_code against hr.employee barcode, identification_id, device_id, or name."""
        all_codes = list(set([rec.emp_code.strip() for rec in self if rec.emp_code]))
        if not all_codes:
            for rec in self:
                rec.employee_id = False
            return

        Employee = self.env['hr.employee']
        has_device_id = 'device_id' in Employee._fields

        domain = ['|', '|', ('barcode', 'in', all_codes), ('identification_id', 'in', all_codes), ('name', 'in', all_codes)]
        if has_device_id:
            domain = ['|'] + domain + [('device_id', 'in', all_codes)]

        matched_employees = Employee.search(domain)
        emp_lookup = {}
        for emp in matched_employees:
            if emp.barcode:
                emp_lookup[str(emp.barcode).strip()] = emp
            if emp.identification_id:
                emp_lookup[str(emp.identification_id).strip()] = emp
            if has_device_id and emp.device_id:
                emp_lookup[str(emp.device_id).strip()] = emp
            if emp.name:
                emp_lookup[str(emp.name).strip()] = emp

        for rec in self:
            code = (rec.emp_code or '').strip()
            rec.employee_id = emp_lookup.get(code, False)

    @api.depends('punch_state')
    def _compute_punch_type(self):
        """Translate raw BioTime punch_state code to user-friendly selection."""
        state_map = {
            '0': 'check_in',
            '1': 'check_out',
            '2': 'break_out',
            '3': 'break_in',
            '4': 'overtime_in',
            '5': 'overtime_out',
        }
        for rec in self:
            raw_state = str(rec.punch_state or '').strip()
            rec.punch_type = state_map.get(raw_state, 'other')

    @api.depends('verify_type')
    def _compute_verify_method(self):
        """Translate ZKTeco verification method integer to descriptive label."""
        type_map = {
            0: 'Password',
            1: 'Fingerprint',
            2: 'Card / Badge',
            3: 'Password',
            4: 'RFID Card',
            15: 'Face Recognition',
            25: 'Palm Recognition',
        }
        for rec in self:
            rec.verify_method = type_map.get(rec.verify_type, f"Method ({rec.verify_type})" if rec.verify_type else "Normal")

    def action_process_to_attendance(self):
        """Process unprocessed punch logs into native Odoo hr.attendance records."""
        unprocessed = self.filtered(lambda r: not r.is_processed)
        if not unprocessed:
            return True

        Attendance = self.env['hr.attendance']
        # Sort in chronological order so check-in is created before check-out
        sorted_records = unprocessed.sorted(key=lambda r: (r.employee_id.id or 0, r.punch_time))

        for rec in sorted_records:
            if not rec.employee_id:
                rec.write({
                    'process_error': _("No matching Employee found for code '%s'.") % (rec.emp_code or ''),
                })
                continue

            try:
                with self.env.cr.savepoint():
                    emp_id = rec.employee_id.id
                    punch_dt = rec.punch_time
                    p_type = rec.punch_type

                    # Find any open attendance for this employee
                    open_attendance = Attendance.search([
                        ('employee_id', '=', emp_id),
                        ('check_out', '=', False),
                        ('check_in', '<=', punch_dt)
                    ], order='check_in desc', limit=1)

                    if p_type == 'check_out' or (p_type == 'other' and open_attendance):
                        # Close open attendance if available
                        if open_attendance:
                            # Avoid updating if checkout is identical or earlier than checkin
                            if punch_dt > open_attendance.check_in:
                                open_attendance.write({'check_out': punch_dt})
                                rec.write({
                                    'attendance_id': open_attendance.id,
                                    'is_processed': True,
                                    'process_error': False,
                                })
                            else:
                                rec.write({
                                    'is_processed': True,
                                    'process_error': _("Ignored duplicate punch: punch time <= check-in time."),
                                })
                        else:
                            # No open attendance found: create attendance with check_in and check_out at punch_dt
                            att = Attendance.create({
                                'employee_id': emp_id,
                                'check_in': punch_dt,
                                'check_out': punch_dt,
                                'in_mode': 'kiosk',
                                'out_mode': 'kiosk',
                            })
                            rec.write({
                                'attendance_id': att.id,
                                'is_processed': True,
                                'process_error': _("Check-out punch without prior check-in; created closed record."),
                            })

                    else:
                        # Check-in or new cycle
                        if open_attendance:
                            # If punch is on the same day and within 2 minutes of check_in, consider duplicate
                            time_diff = (punch_dt - open_attendance.check_in).total_seconds()
                            if abs(time_diff) < 120:
                                rec.write({
                                    'attendance_id': open_attendance.id,
                                    'is_processed': True,
                                    'process_error': _("Ignored duplicate check-in punch (within 2 minutes)."),
                                })
                                continue
                            else:
                                # Close the dangling previous attendance at current check-in time, then open new
                                open_attendance.write({'check_out': punch_dt})

                        # Create new open attendance
                        new_att = Attendance.create({
                            'employee_id': emp_id,
                            'check_in': punch_dt,
                            'in_mode': 'kiosk',
                        })
                        rec.write({
                            'attendance_id': new_att.id,
                            'is_processed': True,
                            'process_error': False,
                        })

            except Exception as e:
                _logger.warning("Error processing punch ID %d to hr.attendance: %s", rec.id, str(e))
                rec.write({
                    'process_error': str(e),
                })

        return True

