# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

try:
    import pymysql
    import pymysql.cursors
except ImportError:
    _logger.warning("PyMySQL is not installed. BioTime DB Syncer requires pymysql.")
    pymysql = None


class BiotimeConnection(models.Model):
    _name = 'biotime.connection'
    _description = 'Biotime DB Connection'
    _order = 'id desc'

    name = fields.Char("Connection Name", required=True, default="BioTime Server")
    host = fields.Char("Host", required=True, default="localhost")
    port = fields.Integer("Port", required=True, default=3306)
    database = fields.Char("Database Name", required=True, default="biotime")
    user = fields.Char("Username", required=True, default="root")
    password = fields.Char("Password", required=True)

    state = fields.Selection([
        ('draft', 'Not Tested'),
        ('connected', 'Connected'),
        ('failed', 'Connection Failed')
    ], string="Status", default='draft', readonly=True, copy=False)

    auto_sync = fields.Boolean("Enable Auto Sync", default=True,
                               help="Include this connection in the scheduled automatic synchronization.")
    sync_batch_size = fields.Integer("Sync Batch Size", default=2000,
                                     help="Maximum number of punch records to fetch per sync query.")
    last_sync_time = fields.Datetime("Last Sync Time", readonly=True, copy=False)
    last_sync_id = fields.Integer("Last Synced ID", default=0, copy=False,
                                  help="Highest transaction ID retrieved from iclock_transaction table.")
    auto_create_attendance = fields.Boolean("Auto Generate Attendance", default=True,
                                            help="Automatically process new punches into Odoo HR Attendances.")
    
    total_data_count = fields.Integer(string="Total Synced Logs", compute="_compute_data_counts")
    unprocessed_data_count = fields.Integer(string="Unprocessed Logs", compute="_compute_data_counts")
    notes = fields.Text("Notes / Log Summary")

    def _compute_data_counts(self):
        data_model = self.env['biotime.data']
        for record in self:
            record.total_data_count = data_model.search_count([('connection_id', '=', record.id)])
            record.unprocessed_data_count = data_model.search_count([
                ('connection_id', '=', record.id),
                ('is_processed', '=', False)
            ])

    def _get_mysql_connection(self):
        """Helper to create and return a PyMySQL connection with a DictCursor."""
        self.ensure_one()
        if not pymysql:
            raise UserError(_("PyMySQL library is not installed in the Python environment. Please install it with 'pip install pymysql'."))
        try:
            connection = pymysql.connect(
                host=self.host,
                port=int(self.port or 3306),
                user=self.user,
                password=self.password or '',
                database=self.database,
                connect_timeout=10,
                cursorclass=pymysql.cursors.DictCursor
            )
            return connection
        except Exception as e:
            _logger.exception("BioTime connection failed for %s: %s", self.name, str(e))
            self.write({'state': 'failed'})
            raise UserError(_("Failed to connect to BioTime MySQL database:\n\n%s") % str(e))

    def action_test_connection(self):
        """Test the MySQL database connection."""
        self.ensure_one()
        conn = self._get_mysql_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 AS test")
                cursor.fetchone()
            self.write({'state': 'connected'})
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Connection Successful"),
                    'message': _("Successfully connected to BioTime database '%s' at %s:%s.") % (self.database, self.host, self.port),
                    'type': 'success',
                    'sticky': False,
                }
            }
        except Exception as e:
            self.write({'state': 'failed'})
            raise UserError(_("Database connected but test query failed:\n%s") % str(e))
        finally:
            conn.close()

    def action_fetch_and_store_data(self):
        """Fetch new punch transactions from iclock_transaction incrementally and store them."""
        self.ensure_one()
        conn = self._get_mysql_connection()
        self.write({'state': 'connected'})

        batch_size = max(int(self.sync_batch_size or 2000), 100)
        current_last_id = self.last_sync_id or 0
        created_records = self.env['biotime.data']

        try:
            with conn.cursor() as cursor:
                # Check whether 'id' column exists for primary key tracking
                query = """
                    SELECT * FROM iclock_transaction 
                    WHERE id > %s 
                    ORDER BY id ASC 
                    LIMIT %s
                """
                cursor.execute(query, (current_last_id, batch_size))
                records = cursor.fetchall()

                if not records:
                    message = _("No new punch records found (checked after transaction ID %s).") % current_last_id
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': _("BioTime Sync"),
                            'message': message,
                            'type': 'info',
                            'sticky': False,
                        }
                    }

                # Prepare values list for bulk insertion
                vals_list = []
                max_fetched_id = current_last_id

                for row in records:
                    row_id = row.get('id', 0)
                    if row_id > max_fetched_id:
                        max_fetched_id = row_id

                    vals_list.append({
                        'connection_id': self.id,
                        'biotime_id': row_id,
                        'emp_code': str(row.get('emp_code') or '').strip(),
                        'punch_time': row.get('punch_time'),
                        'punch_state': str(row.get('punch_state') or '') if row.get('punch_state') is not None else False,
                        'verify_type': row.get('verify_type'),
                        'work_code': str(row.get('work_code') or '') if row.get('work_code') is not None else False,
                        'terminal_sn': str(row.get('terminal_sn') or '') if row.get('terminal_sn') is not None else False,
                        'terminal_alias': str(row.get('terminal_alias') or '') if row.get('terminal_alias') is not None else False,
                        'area_alias': str(row.get('area_alias') or '') if row.get('area_alias') is not None else False,
                        'longitude': float(row.get('longitude') or 0.0),
                        'latitude': float(row.get('latitude') or 0.0),
                        'gps_location': str(row.get('gps_location') or '') if row.get('gps_location') is not None else False,
                        'mobile': str(row.get('mobile') or '') if row.get('mobile') is not None else False,
                        'source': row.get('source'),
                        'purpose': row.get('purpose'),
                        'crc': str(row.get('crc') or '') if row.get('crc') is not None else False,
                        'is_attendance': row.get('is_attendance'),
                        'reserved': str(row.get('reserved') or '') if row.get('reserved') is not None else False,
                        'upload_time': row.get('upload_time'),
                        'sync_status': row.get('sync_status'),
                        'sync_time': row.get('sync_time'),
                        'is_mask': row.get('is_mask'),
                        'temperature': float(row.get('temperature') or 0.0),
                        'emp_id': row.get('emp_id'),
                        'terminal_id': row.get('terminal_id'),
                        'company_code': str(row.get('company_code') or '') if row.get('company_code') is not None else False,
                    })

                # Bulk insert in chunks of 500 for memory and SQL performance
                chunk_size = 500
                for i in range(0, len(vals_list), chunk_size):
                    chunk = vals_list[i:i + chunk_size]
                    created = self.env['biotime.data'].create(chunk)
                    created_records |= created

                # Update watermark and timestamp
                self.write({
                    'last_sync_id': max_fetched_id,
                    'last_sync_time': fields.Datetime.now(),
                })

            conn.close()

            # Automatically process punches to HR Attendance if enabled
            if self.auto_create_attendance and created_records:
                created_records.action_process_to_attendance()

            count = len(created_records)
            _logger.info("BioTime Syncer: Synced %d new records for connection '%s'.", count, self.name)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Sync Successful"),
                    'message': _("Successfully imported %d punch records (up to ID %d).") % (count, max_fetched_id),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as e:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
            _logger.exception("Error syncing data from BioTime database: %s", str(e))
            raise UserError(_("Error during synchronization from BioTime database:\n\n%s") % str(e))

    def action_reset_sync(self):
        """Reset the last synced ID to re-sync records if needed."""
        self.ensure_one()
        self.write({
            'last_sync_id': 0,
            'last_sync_time': False
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Sync Pointer Reset"),
                'message': _("The sync pointer has been reset to 0. Next sync will fetch from the beginning."),
                'type': 'warning',
                'sticky': False,
            }
        }

    def action_view_data(self):
        """Open all punch records imported by this connection."""
        self.ensure_one()
        return {
            'name': _("Synced BioTime Logs - %s") % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'biotime.data',
            'view_mode': 'list,form',
            'domain': [('connection_id', '=', self.id)],
            'context': {'default_connection_id': self.id},
        }

    @api.model
    def cron_sync_biotime(self):
        """Scheduled action to sync all active BioTime connections."""
        active_connections = self.search([('auto_sync', '=', True)])
        _logger.info("BioTime Syncer Cron: Found %d active connections to sync.", len(active_connections))
        for conn in active_connections:
            try:
                conn.action_fetch_and_store_data()
            except Exception as e:
                _logger.error("BioTime Syncer Cron: Failed to sync connection '%s' (ID %d): %s",
                              conn.name, conn.id, str(e))

