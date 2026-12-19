# -*- coding: utf-8 -*-
import json
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "hall_erp_push"


class OpStudent(models.Model):
    _inherit = "dsl.student"
    _description = 'Students'

    is_sync_hallerp = fields.Boolean(string="Sync Hall ERP", default=False)

    def write(self, vals):
        res = super().write(vals)
        ## Sync Student data to Hall ERP - never let a flaky/slow/down remote
        ## system block saving a student record. Any failure is logged to
        ## dsl.api.log (via the connector's own request()) and picked up by
        ## the "Sync Pending Hall ERP Pushes" cron below; nothing is raised
        ## from here, unlike the manual "Sync to Hall ERP" button which
        ## still raises so the user gets immediate feedback.
        if vals.get('student_id_string'):
            self._sync_student_profile_data_to_hallerp_safe(vals['student_id_string'])
        return res

    def _sync_student_profile_data_to_hallerp_safe(self, student_id=None):
        for student in self:
            try:
                student.sync_student_profile_data_to_hallerp(student_id)
            except Exception as e:
                _logger.warning(
                    "hall_erp_push: sync failed for student %s (%s), will retry "
                    "via the pending-sync cron: %s",
                    student.id, student_id or student.student_id_string, e,
                )

    ## Push this student's profile to the central Hall ERP (hall.diu.edu.bd) if
    ## not already registered there. Raises on failure - this is the version
    ## called directly by the "Sync to Hall ERP" button, so an admin sees
    ## exactly why it failed. Automatic triggers (write(), the retry cron)
    ## go through _sync_student_profile_data_to_hallerp_safe instead, which
    ## catches everything this raises.
    def sync_student_profile_data_to_hallerp(self, student_id=None):
        for student in self:
            if student_id is None:
                student_id = student.student_id_string

            if not student_id:
                raise UserError("Student ID is not assign yet.")
            if not student.semester_id:
                raise UserError("Semester is not assign yet.")

            connector = self.env['dsl.api.connector'].sudo().get_connector(CONNECTOR_CODE)
            if not connector.active:
                continue

            try:
                ## Check Student Exist or Not
                ## This endpoint is an Odoo type='json' controller on the remote
                ## side - it requires a JSON-RPC envelope in the body even on a
                ## GET, or it 400s ("Function declared as capable of handling
                ## request of type 'json' but called with a request of type
                ## 'http'"). Without it this always looked like "not
                ## registered" and every write silently re-attempted a create.
                already_registered = False
                response_check = connector.request(
                    'GET', f'/system/student/check/{student_id}',
                    json_body={"jsonrpc": "2.0", "method": "call"},
                )
                if response_check.status_code == 200:
                    result = json.loads(response_check.json().get('result') or '{}')
                    already_registered = bool(result.get('status'))

                if already_registered:
                    student.write({'is_sync_hallerp': True})
                    continue

                payload = {
                    "first_name": student.first_name or "",
                    "middle_name": student.middle_name or "",
                    "last_name": student.last_name or "",
                    "birth_date": student.date_of_birth.strftime("%Y-%m-%d") if student.date_of_birth else None,
                    "email": student.email,
                    "mobile": student.mobile or student.phone,
                    "blood_group": student.blood_group,
                    "gender": student.gender,
                    "student_id": student_id,
                    "student_registration_no": student.student_registration_no,
                    "street": student.street,
                    "street2": student.street2,
                    "city": student.city,
                    "zip": student.zip,
                    "semester_id": student.semester_id.id if student.semester_id else None,
                    "semester_type": student.semester_type_id.id if student.semester_type_id else None,
                    "semester_year": student.semester_year,
                }
                response = connector.request('POST', '/system/student/create', json_body=payload)
                response.raise_for_status()
                student.write({'is_sync_hallerp': True})
            except UserError:
                raise
            except Exception as e:
                _logger.info(e)
                raise UserError(str(e))

    @api.model
    def _cron_sync_pending_hallerp(self, limit=50):
        """Catch-up job: retries any student who has a Student ID and
        Semester set but never made it to the remote Hall ERP - e.g. because
        the host was down or slow when write() first tried. Failures here
        stay silent (logged to dsl.api.log via the connector) and are retried
        again on the next run; this never raises, so a persistently-down
        remote host just means students stay pending, not a broken cron."""
        students = self.search([
            ('is_sync_hallerp', '=', False),
            ('student_id_string', '!=', False),
            ('semester_id', '!=', False),
        ], limit=limit, order='write_date asc, id asc')
        students._sync_student_profile_data_to_hallerp_safe()
