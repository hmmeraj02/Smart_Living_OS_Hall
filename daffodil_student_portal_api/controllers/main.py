# -*- coding: utf-8 -*-
import json
import logging
import time

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "student_portal_api"
# Set by dsl.api.connector's self-test on outbound calls to its own routes,
# so this controller's own inbound log entry is flagged is_test too - without
# this, a "Test Connection" click creates a second, unflagged log row that
# would count as real traffic in health/success-rate stats.
SELF_TEST_HEADER = "X-Dsl-Hub-Test"


class StudentPortalAPIController(http.Controller):
    """Authenticated HTTP API letting Daffodil's central Student Portal show
    a student's hall seat status and hall fee dues, backed by dsl_hall_core
    and dsl_smart_billing."""

    @staticmethod
    def _json_response(payload, status=200):
        response = request.make_response(
            json.dumps(payload, ensure_ascii=False, default=str),
            headers=[("Content-Type", "application/json; charset=utf-8")],
        )
        response.status_code = status
        return response

    def _get_connector(self):
        return request.env['dsl.api.connector'].sudo().search([('code', '=', CONNECTOR_CODE)], limit=1)

    def _check_api_key(self, connector, kwargs):
        if not connector or not connector.api_key:
            _logger.error(
                "daffodil_student_portal_api: no api_key configured on the "
                "'%s' connector in the Integration Hub.", CONNECTOR_CODE,
            )
            return False
        return kwargs.get('api_key') == connector.api_key

    @staticmethod
    def _is_self_test():
        return request.httprequest.headers.get(SELF_TEST_HEADER) == "1"

    def _log_inbound(self, connector, endpoint, status_code, success, started_at, kwargs, response_payload, error=None):
        if not connector:
            return
        connector._log_call(
            method="GET", endpoint=endpoint, status_code=status_code, success=success,
            duration_ms=int((time.monotonic() - started_at) * 1000),
            request_body={k: v for k, v in kwargs.items() if k != 'api_key'},
            response_body=response_payload, error=error, is_test=self._is_self_test(),
        )

    def _find_student(self, student_value):
        Student = request.env['dsl.student']
        value = str(student_value or "").strip()
        if not value:
            return Student.browse()
        return Student.sudo().search([
            "|",
            ("student_id_string", "=", value),
            ("student_registration_no", "=", value),
        ], limit=1)

    @http.route('/student/portal/hall/seat', type='http', auth='public', csrf=False, methods=['GET'])
    def student_hall_seat(self, **kwargs):
        started_at = time.monotonic()
        connector = self._get_connector()

        if not connector or not connector.active:
            payload = {"error": "Service temporarily unavailable"}
            self._log_inbound(connector, "/student/portal/hall/seat", 503, False, started_at, kwargs, payload)
            return self._json_response(payload, status=503)

        if not self._check_api_key(connector, kwargs):
            payload = {"error": "Unauthorized"}
            self._log_inbound(connector, "/student/portal/hall/seat", 401, False, started_at, kwargs, payload)
            return self._json_response(payload, status=401)

        student = self._find_student(kwargs.get('student_id'))
        if not student:
            payload = {"error": "Student not found"}
            self._log_inbound(connector, "/student/portal/hall/seat", 404, False, started_at, kwargs, payload)
            return self._json_response(payload, status=404)

        allocation = request.env['dsl.sl.allocation.request'].sudo().search(
            [('student_id', '=', student.id), ('state', '!=', 'cancelled')],
            order='id desc', limit=1,
        )

        data = {
            "student_id": student.student_id_string,
            "registration_no": student.student_registration_no,
            "name": student.name,
            "has_seat": bool(allocation),
        }
        if allocation:
            data.update({
                "allocation_reference": allocation.name,
                "status": allocation.state,
                "hall": allocation.sl_id.name if allocation.sl_id else None,
                "level": allocation.level_id.name if allocation.level_id else None,
                "room": allocation.room_id.name if allocation.room_id else None,
                "semester": allocation.semester_id.name if allocation.semester_id else None,
                "start_date": allocation.start_date,
                "end_date": allocation.end_date,
            })

        self._log_inbound(connector, "/student/portal/hall/seat", 200, True, started_at, kwargs, data)
        return self._json_response(data)

    @http.route('/student/portal/hall/dues', type='http', auth='public', csrf=False, methods=['GET'])
    def student_hall_dues(self, **kwargs):
        started_at = time.monotonic()
        connector = self._get_connector()

        if not connector or not connector.active:
            payload = {"error": "Service temporarily unavailable"}
            self._log_inbound(connector, "/student/portal/hall/dues", 503, False, started_at, kwargs, payload)
            return self._json_response(payload, status=503)

        if not self._check_api_key(connector, kwargs):
            payload = {"error": "Unauthorized"}
            self._log_inbound(connector, "/student/portal/hall/dues", 401, False, started_at, kwargs, payload)
            return self._json_response(payload, status=401)

        student = self._find_student(kwargs.get('student_id'))
        if not student:
            payload = {"error": "Student not found"}
            self._log_inbound(connector, "/student/portal/hall/dues", 404, False, started_at, kwargs, payload)
            return self._json_response(payload, status=404)

        fees = request.env['dsl.smart.billing.fee'].sudo().search(
            [('student_id', '=', student.id)], order='id desc',
        )

        fee_list = [{
            "reference": fee.display_name,
            "semester": fee.semester_id.name if fee.semester_id else None,
            "fee_structure": fee.fee_structure_id.name if fee.fee_structure_id else None,
            "total_amount": fee.total_amount,
            "amount_paid": fee.amount_paid,
            "amount_due": fee.amount_due,
            "due_date": fee.due_date,
            "status": fee.state,
        } for fee in fees]

        data = {
            "student_id": student.student_id_string,
            "registration_no": student.student_registration_no,
            "name": student.name,
            "total_billed": sum(fees.mapped('total_amount')),
            "total_paid": sum(fees.mapped('amount_paid')),
            "total_due": sum(fees.mapped('amount_due')),
            "fees": fee_list,
        }
        self._log_inbound(connector, "/student/portal/hall/dues", 200, True, started_at, kwargs, data)
        return self._json_response(data)
