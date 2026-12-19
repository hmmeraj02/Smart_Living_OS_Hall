from odoo import api, fields, models
from datetime import datetime, timedelta
import hashlib
import json
import logging

_logger = logging.getLogger(__name__)

# BioTime values are Bangladesh local time while Odoo stores Datetime in UTC.
BIOTIME_TZ_OFFSET = timedelta(hours=6)


class BiotimeAttendanceLog(models.Model):
    _name = 'biotime.attendance.log'
    _description = 'BioTime Attendance Log'
    _order = 'punch_time desc, id desc'
    _rec_name = 'display_name'

    display_name = fields.Char(compute='_compute_display_name', store=True)
    config_id = fields.Many2one(
        'zkteco.biotime.config', string='BioTime Server', required=True,
        ondelete='cascade', index=True,
    )
    # Backward-compatible alias for an older database view.
    db_id = fields.Many2one(
        'zkteco.biotime.config', string='BioTime Server (Legacy)',
        related='config_id', readonly=True, store=False,
    )
    transaction_key = fields.Char(
        string='Transaction Key', required=True, index=True, readonly=True,
        help='Unique transaction identifier used to prevent duplicate API imports.',
    )
    biotime_transaction_id = fields.Char(string='BioTime Transaction ID', index=True, readonly=True)
    employee_code = fields.Char(
        string='BioTime ID', index=True, readonly=True,
        help='Employee code/ID received from BioTime (emp_code).',
    )
    punch_time = fields.Datetime(string='Punch Time', index=True, readonly=True)
    punch_state = fields.Integer(string='Punch State', readonly=True)
    verify_type = fields.Char(string='Verify Type', readonly=True)
    terminal_sn = fields.Char(string='Terminal SN', readonly=True)
    terminal_alias = fields.Char(string='Terminal', readonly=True)
    area_alias = fields.Char(string='Area', readonly=True)
    upload_time = fields.Datetime(string='Upload Time', readonly=True)
    raw_payload = fields.Text(string='Raw API Payload', readonly=True)
    synced_at = fields.Datetime(string='Synced At', default=fields.Datetime.now, readonly=True)

    employee_id = fields.Many2one('hr.employee', string='Matched Employee', index=True, readonly=True)
    hr_attendance_id = fields.Many2one('hr.attendance', string='HR Attendance', readonly=True, index=True)
    process_state = fields.Selection([
        ('unmatched', 'Unmatched'),
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('skipped', 'Middle Punch'),
        ('error', 'Error'),
    ], string='HR Processing', default='unmatched', required=True, index=True, readonly=True)
    process_message = fields.Char(string='Processing Message', readonly=True)

    _sql_constraints = [
        (
            'uniq_biotime_transaction_per_server',
            'unique(config_id, transaction_key)',
            'This BioTime transaction is already imported for this server.'
        ),
    ]

    @api.depends('employee_code', 'punch_time', 'employee_id.name')
    def _compute_display_name(self):
        for rec in self:
            identity = rec.employee_id.name or rec.employee_code or '?'
            when = fields.Datetime.to_string(rec.punch_time) if rec.punch_time else ''
            rec.display_name = '%s - %s' % (identity, when)

    @api.model
    def make_transaction_key(self, payload):
        remote_id = payload.get('id')
        if remote_id not in (None, False, ''):
            return 'id:%s' % remote_id
        stable = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return 'sha256:%s' % hashlib.sha256(stable.encode('utf-8')).hexdigest()

    @api.model
    def payload_to_vals(self, config, payload):
        """Convert one BioTime API transaction into an immutable raw log row."""
        if not isinstance(payload, dict):
            return False

        emp_code = str(payload.get('emp_code') or '').strip() or False
        punch_time = False
        punch_time_str = payload.get('punch_time')
        if punch_time_str:
            try:
                normalized = str(punch_time_str).replace('T', ' ')[:19]
                punch_time = fields.Datetime.from_string(normalized) - BIOTIME_TZ_OFFSET
            except Exception:
                _logger.exception('Invalid BioTime punch_time: %r', punch_time_str)

        try:
            punch_state = int(payload.get('punch_state'))
        except (TypeError, ValueError):
            punch_state = -1

        upload_time = False
        upload_time_str = payload.get('upload_time')
        if upload_time_str:
            try:
                normalized = str(upload_time_str).replace('T', ' ')[:19]
                upload_time = fields.Datetime.from_string(normalized) - BIOTIME_TZ_OFFSET
            except Exception:
                upload_time = False

        def _as_text(value):
            if isinstance(value, dict):
                return str(value.get('alias') or value.get('name') or value.get('id') or '')
            if value in (None, False):
                return False
            return str(value)

        if not emp_code:
            initial_state = 'unmatched'
            initial_message = 'Raw API log imported; BioTime emp_code is missing.'
        elif not punch_time:
            initial_state = 'error'
            initial_message = 'Raw API log imported; punch_time is missing or invalid.'
        else:
            initial_state = 'unmatched'
            initial_message = 'Waiting for employee BioTime ID match.'

        return {
            'config_id': config.id,
            'transaction_key': self.make_transaction_key(payload),
            'biotime_transaction_id': _as_text(payload.get('id')),
            'employee_code': emp_code,
            'punch_time': punch_time,
            'punch_state': punch_state,
            'verify_type': _as_text(payload.get('verify_type')),
            'terminal_sn': _as_text(payload.get('terminal_sn')),
            'terminal_alias': _as_text(payload.get('terminal_alias') or payload.get('terminal')),
            'area_alias': _as_text(payload.get('area_alias') or payload.get('area')),
            'upload_time': upload_time,
            'raw_payload': json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str),
            'process_state': initial_state,
            'process_message': initial_message,
        }

    @api.model
    def _find_employee_by_code(self, employee_code):
        if not employee_code:
            return self.env['hr.employee']
        return self.env['hr.employee'].sudo().search([
            ('biotime_id', '=', employee_code)
        ], limit=1)

    @api.model
    def _local_date_from_utc(self, punch_time):
        """Return the Bangladesh calendar date for an Odoo UTC Datetime value."""
        if not punch_time:
            return False
        return (punch_time + BIOTIME_TZ_OFFSET).date()

    @api.model
    def _utc_bounds_for_local_date(self, local_date):
        if isinstance(local_date, str):
            local_date = datetime.strptime(local_date, '%Y-%m-%d').date()
        start_local = datetime.combine(local_date, datetime.min.time())
        end_local = start_local + timedelta(days=1)
        return start_local - BIOTIME_TZ_OFFSET, end_local - BIOTIME_TZ_OFFSET

    @api.model
    def _get_day_logs(self, employee_code, local_date):
        start_utc, end_utc = self._utc_bounds_for_local_date(local_date)
        return self.sudo().search([
            ('employee_code', '=', employee_code),
            ('punch_time', '>=', start_utc),
            ('punch_time', '<', end_utc),
        ], order='punch_time asc, id asc')

    @api.model
    def _rebuild_employee_day(self, employee_code, local_date):
        """Build exactly one hr.attendance from one employee's BioTime day.

        Rule:
          * earliest valid punch of the Bangladesh calendar day = Check In
          * latest valid punch of the same day = Check Out
          * every middle punch remains in Attendance Log only

        Rebuilding is intentional. It also collapses attendance rows produced by
        previous alternating-punch versions of this module.
        """
        day_logs = self._get_day_logs(employee_code, local_date)
        if not day_logs:
            return {'processed': 0, 'skipped': 0, 'unmatched': 0, 'error': 0, 'days': 0}

        employee = self._find_employee_by_code(employee_code)
        if not employee:
            day_logs.write({
                'employee_id': False,
                'hr_attendance_id': False,
                'process_state': 'unmatched',
                'process_message': 'No employee has BioTime ID %s.' % employee_code,
            })
            return {
                'processed': 0,
                'skipped': 0,
                'unmatched': len(day_logs),
                'error': 0,
                'days': 1,
            }

        Attendance = self.env['hr.attendance'].sudo()
        first_log = day_logs[0]
        last_log = day_logs[-1]

        start_utc, end_utc = self._utc_bounds_for_local_date(local_date)

        # One managed HR row is allowed per employee/day.
        target = Attendance.search([
            ('employee_id', '=', employee.id),
            ('biotime_daily_managed', '=', True),
            ('biotime_day', '=', local_date),
        ], limit=1)

        # Find all attendance rows whose check_in falls on this local calendar day
        # (including manual/ESS check-ins or duplicate legacy rows).
        same_day_atts = Attendance.search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', start_utc),
            ('check_in', '<', end_utc),
        ], order='check_in asc, id asc')
        if not target and same_day_atts:
            # Absorb the earliest same-day record into this BioTime managed attendance.
            target = same_day_atts[0]

        # Locate legacy or duplicate rows for the same day.
        legacy = day_logs.mapped('hr_attendance_id') | same_day_atts
        if 'biotime_in_log_id' in Attendance._fields:
            legacy |= Attendance.search([('biotime_in_log_id', 'in', day_logs.ids)])
        if 'biotime_out_log_id' in Attendance._fields:
            legacy |= Attendance.search([('biotime_out_log_id', 'in', day_logs.ids)])
        legacy = legacy.filtered(
            lambda a: a.employee_id.id == employee.id
            and (not a.biotime_day or a.biotime_day == local_date)
        )
        if target:
            legacy -= target

        # Remove duplicate/legacy attendance rows for this day.
        if legacy:
            legacy.unlink()

        today_local = (fields.Datetime.now() + BIOTIME_TZ_OFFSET).date()
        is_today = (local_date >= today_local)

        # Auto-close any previous open attendance from past days for this employee
        # to ensure Odoo's unique open-attendance constraint is never violated.
        past_open = Attendance.search([
            ('employee_id', '=', employee.id),
            ('check_in', '<', start_utc),
            ('check_out', '=', False),
        ])
        if past_open:
            for past_att in past_open:
                past_att.write({
                    'check_out': past_att.check_in,
                })

        if len(day_logs) == 1:
            # Preserve a valid manual/HR/ESS check-out on the same local day
            # (strictly after first_log.punch_time and before end_utc, not a multi-day checkout).
            has_valid_manual_checkout = bool(
                target
                and target.check_out
                and target.check_out > first_log.punch_time
                and target.check_out < end_utc
                and (not target.biotime_out_log_id or target.biotime_out_log_id.id != first_log.id)
            )
            if has_valid_manual_checkout:
                check_out_val = target.check_out
                out_log_id = False
                single_state = 'processed'
                single_msg = 'Check In from BioTime; Check Out preserved from manual/ESS checkout.'
            elif is_today:
                # Employee is actively working today; keep check_out open (False)
                # so Odoo and ESS dashboard show "Checked In" and "Present".
                check_out_val = False
                out_log_id = False
                single_state = 'pending'
                single_msg = 'Check In recorded; actively working today, waiting for Check Out punch.'
            else:
                # Past day with forgotten check-out: close with same punch to prevent blocking future days.
                check_out_val = first_log.punch_time
                out_log_id = first_log.id
                single_state = 'processed'
                single_msg = 'Single punch on past day; used as both Check In and Check Out.'
        else:
            check_out_val = last_log.punch_time
            out_log_id = last_log.id
            single_state = 'processed'
            single_msg = 'First punch of the day; used as Check In.'

        vals = {
            'employee_id': employee.id,
            'check_in': first_log.punch_time,
            'check_out': check_out_val,
            'biotime_daily_managed': True,
            'biotime_day': local_date,
            'biotime_in_log_id': first_log.id,
            'biotime_out_log_id': out_log_id,
        }
        if 'check_in_location' in Attendance._fields:
            vals['check_in_location'] = 'attendance_device'
        if 'check_out_location' in Attendance._fields:
            if out_log_id:
                vals['check_out_location'] = 'attendance_device'
            elif not check_out_val:
                vals['check_out_location'] = False
        if target:
            target.write(vals)
            attendance = target
        else:
            attendance = Attendance.create(vals)

        # Every raw log remains visible. First/last are the two effective punches;
        # middle records are explicitly marked as ignored for hr.attendance.
        day_logs.write({
            'employee_id': employee.id,
            'hr_attendance_id': attendance.id,
        })

        if len(day_logs) == 1:
            first_log.write({
                'process_state': single_state,
                'process_message': single_msg,
            })
            processed = 1
            skipped = 0
        else:
            middle_logs = day_logs - first_log - last_log
            if middle_logs:
                middle_logs.write({
                    'process_state': 'skipped',
                    'process_message': 'Middle punch retained in Attendance Log; not used in HR Attendance.',
                })
            first_log.write({
                'process_state': 'processed',
                'process_message': 'First punch of the day; used as Check In.',
            })
            last_log.write({
                'process_state': 'processed',
                'process_message': 'Last punch of the day; used as Check Out.',
            })
            processed = 2
            skipped = len(middle_logs)

        return {
            'processed': processed,
            'skipped': skipped,
            'unmatched': 0,
            'error': 0,
            'days': 1,
        }

    def _process_one(self):
        """Compatibility wrapper: rebuilding one log rebuilds its entire local day."""
        self.ensure_one()
        if not self.employee_code:
            self.write({
                'process_state': 'unmatched',
                'process_message': 'BioTime emp_code is missing.',
            })
            return 'unmatched'
        if not self.punch_time:
            self.write({
                'process_state': 'error',
                'process_message': 'Punch time is missing.',
            })
            return 'error'
        local_date = self._local_date_from_utc(self.punch_time)
        result = self._rebuild_employee_day(self.employee_code, local_date)
        if result.get('unmatched'):
            return 'unmatched'
        if result.get('error'):
            return 'error'
        return 'processed'

    def action_process_to_hr_attendance(self, silent=False):
        """Rebuild each selected employee/day once using earliest/latest punch."""
        counts = {
            'processed': 0,
            'unmatched': 0,
            'pending': 0,
            'error': 0,
            'skipped': 0,
            'days': 0,
        }
        groups = set()

        for log in self:
            if not log.employee_code:
                log.sudo().write({
                    'process_state': 'unmatched',
                    'process_message': 'BioTime emp_code is missing.',
                })
                counts['unmatched'] += 1
                continue
            if not log.punch_time:
                log.sudo().write({
                    'process_state': 'error',
                    'process_message': 'Punch time is missing.',
                })
                counts['error'] += 1
                continue
            groups.add((log.employee_code, self._local_date_from_utc(log.punch_time)))

        for employee_code, local_date in sorted(groups, key=lambda x: (x[0], x[1])):
            day_logs = self._get_day_logs(employee_code, local_date)
            try:
                with self.env.cr.savepoint():
                    result = self._rebuild_employee_day(employee_code, local_date)
                for key in ('processed', 'unmatched', 'error', 'skipped', 'days'):
                    counts[key] += result.get(key, 0)
            except Exception as exc:
                _logger.exception(
                    'Failed rebuilding BioTime attendance for %s on %s: %s',
                    employee_code, local_date, exc,
                )
                day_logs.sudo().write({
                    'employee_id': self._find_employee_by_code(employee_code).id or False,
                    'process_state': 'error',
                    'process_message': str(exc)[:250],
                })
                counts['error'] += len(day_logs)
                counts['days'] += 1

        if silent:
            return counts

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'BioTime Daily Attendance Rebuilt',
                'message': (
                    'Days: %(days)s | Effective punches: %(processed)s | '
                    'Middle punches ignored: %(skipped)s | Unmatched: %(unmatched)s | '
                    'Errors: %(error)s' % counts
                ),
                'type': 'success' if not counts['error'] else 'warning',
                'sticky': False,
            },
        }

    @api.model
    def process_waiting_logs(self, employee_code=None):
        """Process waiting/error logs; each hit rebuilds its complete employee/day."""
        domain = [('process_state', 'in', ['unmatched', 'pending', 'error'])]
        if employee_code:
            domain.append(('employee_code', '=', employee_code))
        logs = self.sudo().search(domain, order='employee_code, punch_time, id')
        return logs.action_process_to_hr_attendance(silent=True)
