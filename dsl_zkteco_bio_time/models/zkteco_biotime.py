from odoo import api, fields, models
from odoo.exceptions import UserError
from datetime import datetime, timedelta
import calendar
import logging

_logger = logging.getLogger(__name__)

# BioTime server values in this deployment are Bangladesh local time (UTC+6),
# while Odoo stores Datetime values in UTC.
BIOTIME_TZ_OFFSET = timedelta(hours=6)


class ZktecoBiotimeConfig(models.Model):
    _name = 'zkteco.biotime.config'
    _description = 'ZKTeco BioTime Server Connection'
    _rec_name = 'name'

    name = fields.Char(string='Name', required=True, default='BioTime Server')
    server_url = fields.Char(
        string='Server URL', required=True,
        help='Example: http://192.168.99.98:8081',
    )
    username = fields.Char(string='Username', required=True)
    password = fields.Char(string='Password', required=True)
    active = fields.Boolean(string='Active', default=True)

    last_sync = fields.Datetime(string='Last Sync (UTC)', readonly=True)
    last_sync_dhaka = fields.Char(
        string='Last Sync (Dhaka)', compute='_compute_last_sync_dhaka', store=False,
    )
    last_sync_log = fields.Text(string='Last Sync Log', readonly=True)

    sync_year = fields.Integer(string='Year', default=lambda self: fields.Date.today().year)
    sync_month = fields.Selection(
        selection=[
            ('1', 'January'), ('2', 'February'), ('3', 'March'),
            ('4', 'April'), ('5', 'May'), ('6', 'June'),
            ('7', 'July'), ('8', 'August'), ('9', 'September'),
            ('10', 'October'), ('11', 'November'), ('12', 'December'),
        ],
        string='Month',
        default=lambda self: str(fields.Date.today().month),
    )

    company_id = fields.Many2one(
        'res.company', string='Company',
        help='Optional reference only. BioTime raw logs can contain employees from all companies.',
    )

    @api.depends('last_sync')
    def _compute_last_sync_dhaka(self):
        for rec in self:
            if rec.last_sync:
                rec.last_sync_dhaka = (
                    rec.last_sync + BIOTIME_TZ_OFFSET
                ).strftime('%Y-%m-%d %H:%M:%S')
            else:
                rec.last_sync_dhaka = ''

    def _get_session(self):
        """Authenticate to the BioTime web application and return a session."""
        import requests

        self.ensure_one()
        base = (self.server_url or '').strip().rstrip('/')
        if not base:
            raise UserError('Please set the BioTime Server URL.')

        session = requests.Session()
        try:
            login_page = session.get('%s/login/' % base, timeout=15)
            login_page.raise_for_status()
        except requests.RequestException as exc:
            raise UserError('Could not reach BioTime server: %s' % exc)

        csrftoken = session.cookies.get('csrftoken')
        if not csrftoken:
            raise UserError('BioTime login page did not provide a CSRF token.')

        try:
            response = session.post(
                '%s/login/' % base,
                data={
                    'username': self.username,
                    'password': self.password,
                    'login_type': 'pwd',
                    'csrfmiddlewaretoken': csrftoken,
                },
                headers={
                    'X-CSRFToken': csrftoken,
                    'Referer': '%s/login/' % base,
                },
                timeout=15,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise UserError('BioTime login request failed: %s' % exc)

        try:
            result = response.json()
        except ValueError:
            raise UserError('Unexpected response from BioTime while logging in.')

        if result.get('ret') != 0:
            raise UserError(
                'BioTime login failed: %s' % (
                    result.get('message') or 'invalid username or password'
                )
            )
        return session, base

    def _api_get(self, session, url, params=None, timeout=60):
        """GET JSON from BioTime and raise a user-facing error on bad responses."""
        import requests

        try:
            response = session.get(url, params=params or {}, timeout=timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise UserError('BioTime API request failed: %s' % exc)
        try:
            return response.json()
        except ValueError:
            raise UserError('BioTime API returned a non-JSON response for %s.' % url)

    def action_test_connection(self):
        self.ensure_one()
        try:
            session, base = self._get_session()
            data = self._api_get(
                session,
                '%s/personnel/api/employees/' % base,
                params={'page': 1, 'page_size': 1},
                timeout=15,
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Successful',
                    'message': 'Logged in as %s - %s employees on server' % (
                        self.username, data.get('count', 0)
                    ),
                    'type': 'success',
                    'sticky': False,
                },
            }
        except Exception as exc:
            _logger.exception('BioTime connection test failed: %s', exc)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Failed',
                    'message': str(exc),
                    'type': 'danger',
                    'sticky': True,
                },
            }

    def _fetch_store_logs(self, start_dhaka, end_dhaka, page_size=500):
        """Fetch a time range and store EVERY valid BioTime punch in raw logs.

        Employee matching is deliberately not required here. Existing transactions
        are skipped using BioTime transaction ID/fingerprint deduplication.
        """
        self.ensure_one()
        Log = self.env['biotime.attendance.log'].sudo()
        session, base = self._get_session()

        created_ids = []
        imported = duplicate = invalid = failed = 0
        server_count = 0
        page = 1

        while True:
            data = self._api_get(
                session,
                '%s/iclock/api/transactions/' % base,
                params={
                    'start_time': start_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
                    'end_time': end_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
                    'page': page,
                    'page_size': page_size,
                    'ordering': 'punch_time',
                },
                timeout=60,
            )

            if page == 1:
                server_count = data.get('count', 0) or 0

            records = data.get('data') or []
            if not records:
                break

            # One query per page for known transaction keys.
            candidates = []
            keys = []
            for payload in records:
                vals = Log.payload_to_vals(self, payload)
                if not vals:
                    invalid += 1
                    continue
                candidates.append(vals)
                keys.append(vals['transaction_key'])

            existing_keys = set()
            if keys:
                existing_keys = set(
                    Log.search([
                        ('config_id', '=', self.id),
                        ('transaction_key', 'in', keys),
                    ]).mapped('transaction_key')
                )

            seen_page = set(existing_keys)
            vals_list = []
            for vals in candidates:
                key = vals['transaction_key']
                if key in seen_page:
                    duplicate += 1
                    continue
                seen_page.add(key)
                vals_list.append(vals)

            if vals_list:
                try:
                    with self.env.cr.savepoint():
                        logs = Log.create(vals_list)
                    imported += len(logs)
                    created_ids.extend(logs.ids)
                except Exception as exc:
                    # Fall back record-by-record so one malformed transaction does
                    # not lose the rest of the page.
                    _logger.exception('Bulk BioTime log create failed; retrying individually: %s', exc)
                    for vals in vals_list:
                        try:
                            with self.env.cr.savepoint():
                                log = Log.create(vals)
                                imported += 1
                                created_ids.append(log.id)
                        except Exception as row_exc:
                            failed += 1
                            _logger.exception('BioTime raw log create failed: %s', row_exc)

            if not data.get('next'):
                break
            page += 1

        return {
            'server_count': server_count,
            'imported': imported,
            'duplicate': duplicate,
            'invalid': invalid,
            'failed': failed,
            'created_ids': created_ids,
        }

    @api.model
    def cron_sync_attendance(self):
        for config in self.sudo().search([('active', '=', True)]):
            try:
                config.action_sync_attendance()
            except Exception:
                _logger.exception('Scheduled BioTime sync failed for %s', config.name)

    def action_sync_attendance(self):
        """Incrementally pull BioTime API punches into Attendance Log.

        A 10-minute overlap makes recovery safe when a previous run was interrupted;
        transaction-key deduplication prevents duplicate logs. After raw import,
        only logs whose BioTime ID matches hr.employee.biotime_id are processed.
        """
        self.ensure_one()
        log_lines = []
        try:
            end_utc = fields.Datetime.now()
            if self.last_sync:
                start_utc = self.last_sync - timedelta(minutes=10)
            else:
                start_utc = end_utc - timedelta(days=1)

            start_dhaka = start_utc + BIOTIME_TZ_OFFSET
            end_dhaka = end_utc + BIOTIME_TZ_OFFSET
            log_lines.append(
                'Fetching raw BioTime logs: %s to %s (Dhaka)' % (
                    start_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
                    end_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
                )
            )

            result = self._fetch_store_logs(start_dhaka, end_dhaka, page_size=500)
            log_lines.append(
                'API count: %(server_count)s | Imported: %(imported)s | '
                'Duplicates: %(duplicate)s | Invalid: %(invalid)s | Failed: %(failed)s' % result
            )

            # Process only employees touched by this incremental import. Historical
            # unmatched logs are automatically retried when BioTime ID is entered on
            # the employee; this avoids rescanning a potentially huge raw-log table.
            Log = self.env['biotime.attendance.log'].sudo()
            new_logs = Log.browse(result['created_ids'])
            touched_codes = list(set(code for code in new_logs.mapped('employee_code') if code))
            if touched_codes:
                waiting_logs = Log.search([
                    ('employee_code', 'in', touched_codes),
                    ('process_state', 'in', ['unmatched', 'pending', 'error']),
                ], order='employee_code, punch_time, id')
                process_counts = waiting_logs.action_process_to_hr_attendance(silent=True)
            else:
                process_counts = {
                    'processed': 0, 'unmatched': 0, 'pending': 0, 'error': 0,
                    'skipped': 0, 'days': 0,
                }

            log_lines.append(
                'HR daily rebuild - Days: %(days)s | Effective punches: %(processed)s | '
                'Middle punches: %(skipped)s | Unmatched: %(unmatched)s | Errors: %(error)s' % process_counts
            )

            self.write({
                'last_sync': end_utc,
                'last_sync_log': '\n'.join(log_lines),
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'BioTime Sync Completed',
                    'message': (
                        'Raw logs imported: %(imported)s, duplicates: %(duplicate)s. '
                        'Daily rows rebuilt: %(days)s, middle punches ignored: %(skipped)s, '
                        'unmatched: %(unmatched)s, errors: %(error)s.'
                    ) % dict(result, **process_counts),
                    'type': 'success' if not result['failed'] and not process_counts['error'] else 'warning',
                    'sticky': False,
                },
            }
        except Exception as exc:
            _logger.exception('BioTime sync failed: %s', exc)
            self.write({'last_sync_log': '\n'.join(log_lines + ['ERROR: %s' % exc])})
            if isinstance(exc, UserError):
                raise
            raise UserError('BioTime sync failed: %s' % exc)

    def action_sync_month(self):
        """Download all API punches for a selected month into Attendance Log."""
        self.ensure_one()
        if not self.sync_month or not self.sync_year:
            raise UserError('Please select a Month and Year before downloading.')

        month = int(self.sync_month)
        year = int(self.sync_year)
        last_day = calendar.monthrange(year, month)[1]
        start_dhaka = datetime(year, month, 1, 0, 0, 0)
        end_dhaka = datetime(year, month, last_day, 23, 59, 59)
        month_label = dict(self._fields['sync_month']._description_selection(self.env)).get(self.sync_month, self.sync_month)

        log_lines = [
            'Downloading %s %s raw BioTime logs: %s to %s (Dhaka)' % (
                month_label,
                year,
                start_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
                end_dhaka.strftime('%Y-%m-%d %H:%M:%S'),
            )
        ]
        try:
            result = self._fetch_store_logs(start_dhaka, end_dhaka, page_size=1000)
            log_lines.append(
                'API count: %(server_count)s | Imported: %(imported)s | '
                'Duplicates: %(duplicate)s | Invalid: %(invalid)s | Failed: %(failed)s' % result
            )

            Log = self.env['biotime.attendance.log'].sudo()
            month_start_utc = start_dhaka - BIOTIME_TZ_OFFSET
            month_end_utc = end_dhaka - BIOTIME_TZ_OFFSET
            # Rebuild every employee/day in the selected month, including logs
            # already processed by an older module version. This collapses old
            # alternating-punch attendance rows into one first/last daily row.
            month_logs = Log.search([
                ('config_id', '=', self.id),
                ('punch_time', '>=', month_start_utc),
                ('punch_time', '<=', month_end_utc),
            ], order='employee_code, punch_time, id')
            process_counts = month_logs.action_process_to_hr_attendance(silent=True)
            log_lines.append(
                'HR daily rebuild - Days: %(days)s | Effective punches: %(processed)s | '
                'Middle punches: %(skipped)s | Unmatched: %(unmatched)s | Errors: %(error)s' % process_counts
            )

            self.write({
                'last_sync': fields.Datetime.now(),
                'last_sync_log': '\n'.join(log_lines),
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Download Completed - %s %s' % (month_label, year),
                    'message': (
                        'Raw imported: %(imported)s | Duplicate: %(duplicate)s | '
                        'Daily rows rebuilt: %(days)s | Middle punches: %(skipped)s | '
                        'Unmatched: %(unmatched)s'
                    ) % dict(result, **process_counts),
                    'type': 'success' if not result['failed'] and not process_counts['error'] else 'warning',
                    'sticky': False,
                },
            }
        except Exception as exc:
            _logger.exception('BioTime month sync failed: %s', exc)
            self.write({'last_sync_log': '\n'.join(log_lines + ['ERROR: %s' % exc])})
            if isinstance(exc, UserError):
                raise
            raise UserError('BioTime month sync failed: %s' % exc)

    def action_process_waiting_logs(self):
        """Backward-compatible action for waiting/error logs only."""
        self.ensure_one()
        logs = self.env['biotime.attendance.log'].sudo().search([
            ('config_id', '=', self.id),
            ('process_state', 'in', ['unmatched', 'pending', 'error']),
        ], order='employee_code, punch_time, id')
        return logs.action_process_to_hr_attendance()

    def action_rebuild_hr_attendance(self):
        """Rebuild all stored BioTime logs into one HR row per employee/day.

        This is the migration-safe cleanup action after upgrading from the old
        alternating-punch logic. It does not re-download anything from BioTime.
        """
        self.ensure_one()
        logs = self.env['biotime.attendance.log'].sudo().search([
            ('config_id', '=', self.id),
            ('employee_code', '!=', False),
            ('punch_time', '!=', False),
        ], order='employee_code, punch_time, id')
        return logs.action_process_to_hr_attendance()

    def action_open_attendance_logs(self):
        self.ensure_one()
        action = self.env.ref('dsl_zkteco_bio_time.action_biotime_attendance_log').read()[0]
        action['domain'] = [('config_id', '=', self.id)]
        action['context'] = {}
        return action
