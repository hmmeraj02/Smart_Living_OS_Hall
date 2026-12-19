import json
import logging
import datetime
import hashlib
import time

from odoo import http
from odoo.http import request
from odoo.tools.float_utils import float_compare

_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "bank_api"
# Set by dsl.api.connector's self-test on outbound calls to its own routes,
# so the controller's own inbound log entry is flagged is_test too - without
# this, a "Test Connection" click on an inbound connector creates two log
# rows: the outbound leg (correctly flagged) and this controller's own
# inbound leg (which has no other way to know it wasn't real traffic), which
# would otherwise pollute real health/success-rate stats.
SELF_TEST_HEADER = "X-Dsl-Hub-Test"


class DSLBankAPI(http.Controller):
    """Small authenticated HTTP API for IBBPLC student invoice lookup and IPN payment."""

    DEPARTMENT_FIELD_CANDIDATES = (
        "department_id",
        "student_department_id",
        "student_department",
        "x_department_id",
        "x_studio_department",
        "department",
    )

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

    @staticmethod
    def _is_self_test():
        return request.httprequest.headers.get(SELF_TEST_HEADER) == "1"

    def _log_inbound(self, connector, method, endpoint, status_code, success, started_at, request_body, response_body, error=None):
        if not connector:
            return
        duration_ms = int((time.monotonic() - started_at) * 1000)
        connector._log_call(
            method=method, endpoint=endpoint, status_code=status_code, success=success,
            duration_ms=duration_ms, request_body=request_body, response_body=response_body, error=error,
            is_test=self._is_self_test(),
        )

    def _find_student(self, student_value):
        """Find one student using dsl.student."""
        Student = request.env["dsl.student"]
        value = str(student_value or "").strip()

        if not value:
            return Student, "Student is required."

        # 1) Try to find by student_id_string or student_registration_no
        students = Student.sudo().search([
            "|",
            ("student_id_string", "=", value),
            ("student_registration_no", "=", value)
        ], limit=2)
        if students:
            return students[0], None

        # 2) Odoo database ID
        if value.isdigit():
            student = Student.sudo().browse(int(value)).exists()
            if student:
                return student, None

        # 3) Exact email
        students = Student.sudo().search([("partner_id.email", "=ilike", value)], limit=2)
        if len(students) == 1:
            return students[0], None

        # 4) Exact name
        students = Student.sudo().search([("name", "=", value)], limit=2)
        if len(students) == 1:
            return students[0], None

        return Student, "Student not found."

    def _get_department_name(self, student):
        for field in self.DEPARTMENT_FIELD_CANDIDATES:
            if field in student._fields and getattr(student, field, False):
                dept = getattr(student, field)
                if hasattr(dept, 'name'):
                    return dept.name
                return str(dept)
        return ""

    def _validate_auth(self, connector, payload, salt1, salt2):
        """
        Validates the user ID and SHA512 hash against the connector's stored credentials.
        hash = SHA512(plain_password + salt1 + salt2)
        """
        incoming_userid = payload.get("userId", "")
        incoming_hash = payload.get("password", "")

        api_userid = connector.username or ""
        api_password = connector.password or ""

        if not api_userid or not api_password:
            _logger.error("DSL Bank API: credentials are not configured on the 'bank_api' connector.")
            return False, "Configuration error"

        if incoming_userid != api_userid:
            return False, "Invalid userId"

        # Generate expected hash
        plain_string = f"{api_password}{salt1}{salt2}"
        expected_hash = hashlib.sha512(plain_string.encode('utf-8')).hexdigest()

        if incoming_hash != expected_hash:
            return False, "Authentication failed"

        return True, ""

    @http.route(
        "/v1/getFeeInfo",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def post_get_fee_info(self, **kwargs):
        """Step 1 & 2: Fee Info Request."""
        started_at = time.monotonic()
        now_str = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S.000Z")
        connector = self._get_connector()

        def failed_response(msg, status_code=200, system_ok=False):
            # system_ok distinguishes "the system worked correctly and this is
            # a legitimate business answer" (e.g. no unpaid invoice - auth
            # passed, student was found, we just correctly have nothing to
            # report) from an actual system failure (bad request, auth
            # rejected, connector disabled). Both return the bank's
            # responseCode "90" per their protocol - only the internal health
            # log's success flag differs, so a day where several students
            # simply have no dues doesn't make this connector look broken.
            payload = {
                "referenceId": "",
                "dateTime": now_str,
                "responseCode": "90",
                "responseMsg": msg,
                "feeDetails": {
                    "studentId": None,
                    "instituteName": None,
                    "branchName": None,
                    "shift": None,
                    "className": None,
                    "sectionName": None,
                    "invoiceNo": None,
                    "studentName": None,
                    "fatherName": None,
                    "month": None,
                    "academicYear": None,
                    "fee": None,
                    "waiver": None,
                    "totalDue": None
                }
            }
            self._log_inbound(connector, "POST", "/v1/getFeeInfo", status_code, system_ok, started_at,
                               raw_payload, payload, error=None if system_ok else msg)
            return self._json_response(payload)

        try:
            payload = request.get_json_data()
            raw_payload = payload
        except Exception:
            raw_payload = None
            return failed_response("Invalid JSON Payload")

        if not connector or not connector.active:
            return failed_response("Service temporarily unavailable")

        operation = payload.get("operation")
        iid = payload.get("iid")
        reference_id = payload.get("referenceId", "")
        random_val = payload.get("random", "")

        if operation != "FEE_INFO":
            return failed_response("Invalid operation")
        if iid != "dci":
            return failed_response("Invalid iid")

        # Hash verification: SHA512(password + random + referenceId)
        is_valid, auth_msg = self._validate_auth(connector, payload, random_val, reference_id)
        if not is_valid:
            return failed_response(auth_msg)

        student, error = self._find_student(reference_id)
        if error:
            return failed_response("Student not found")

        student_sudo = student.sudo()

        # Find oldest unpaid invoice
        invoice = request.env["account.move"].sudo().search(
            [
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("partner_id", "=", student_sudo.partner_id.id),
                ("payment_state", "in", ["not_paid", "in_payment", "partial"]),
                ("amount_residual", ">", 0),
            ],
            order="invoice_date_due asc, invoice_date asc, id asc",
            limit=1,
        )

        if not invoice:
            return failed_response("No unpaid invoice found", system_ok=True)

        fee = float(invoice.amount_residual)

        response_payload = {
            "referenceId": reference_id,
            "dateTime": now_str,
            "responseCode": "00",
            "responseMsg": "SUCCESS",
            "feeDetails": {
                "studentId": reference_id,
                "instituteName": "Creative International (Daffodil Group)",
                "branchName": "",
                "shift": "",
                "className": self._get_department_name(student_sudo) or "",
                "sectionName": "",
                "invoiceNo": invoice.name,
                "studentName": student_sudo.name or "",
                "fatherName": "",
                "month": "",
                "academicYear": "",
                "fee": fee,
                "waiver": 0.0,
                "totalDue": fee
            }
        }
        self._log_inbound(connector, "POST", "/v1/getFeeInfo", 200, True, started_at, raw_payload, response_payload)
        return self._json_response(response_payload)

    @http.route(
        "/v1/payment",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def post_payment(self, **kwargs):
        """Step 3 & 4: IPN notification."""
        started_at = time.monotonic()
        connector = self._get_connector()
        raw_payload = None

        def ipn_response(code, msg, success=False):
            payload = {"responseCode": code, "responseMsg": msg}
            self._log_inbound(connector, "POST", "/v1/payment", 200, success, started_at,
                               raw_payload, payload, error=None if success else msg)
            return self._json_response(payload)

        try:
            payload = request.get_json_data()
            raw_payload = payload
        except Exception:
            return ipn_response("90", "Invalid JSON Payload")

        if not connector or not connector.active:
            return ipn_response("90", "Service temporarily unavailable")

        iid = payload.get("iid")
        invoice_no = payload.get("invoiceNo", "")
        tr_id = payload.get("trId", "")
        status = payload.get("status")
        cr_amount = payload.get("cr_amount", 0.0)

        if iid != "dci":
            return ipn_response("90", "Invalid iid")

        # Hash verification: SHA512(password + trId + invoiceNo)
        is_valid, auth_msg = self._validate_auth(connector, payload, tr_id, invoice_no)
        if not is_valid:
            return ipn_response("90", auth_msg)

        _logger.info("IBBPLC IPN Received: Invoice=%s TrId=%s Status=%s", invoice_no, tr_id, status)

        # Idempotency Check
        existing_payment = request.env['account.payment'].sudo().search([('payment_reference', '=', tr_id)], limit=1)
        if existing_payment:
            _logger.info("IPN Idempotency: Payment %s already exists.", tr_id)
            return ipn_response("00", "success", success=True)

        if status != "APPROVED":
            # If not approved, we acknowledge receipt but do not create payment.
            return ipn_response("00", "success", success=True)

        # Process Payment
        try:
            paid_amount = float(cr_amount)
        except (ValueError, TypeError):
            return ipn_response("90", "Invalid cr_amount")

        invoice = request.env["account.move"].sudo().search(
            [
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("name", "=", invoice_no)
            ],
            limit=1
        )

        if not invoice:
            return ipn_response("90", "Invoice not found")

        if invoice.payment_state not in ("not_paid", "in_payment", "partial") or not invoice.amount_residual:
            # Invoice is fully paid already. Acknowledge IPN.
            return ipn_response("00", "success", success=True)

        if float_compare(paid_amount, 0.0, precision_rounding=invoice.currency_id.rounding) <= 0:
            return ipn_response("90", "cr_amount must be greater than zero")

        bank_journal = connector.bank_payment_journal_id
        if not bank_journal:
            return ipn_response("90", "Bank payment journal is not configured")

        payment_method_line = bank_journal.inbound_payment_method_line_ids[:1]
        if not payment_method_line:
            return ipn_response("90", "No inbound payment method configured on Bank Journal")

        # Create payment
        payment = request.env["account.payment"].sudo().create({
            "payment_type": "inbound",
            "partner_type": "customer",
            "partner_id": invoice.partner_id.id,
            "amount": paid_amount,
            "journal_id": bank_journal.id,
            "payment_method_line_id": payment_method_line.id,
            "invoice_ids": [(6, 0, [invoice.id])],
            "payment_reference": tr_id,  # Save trId for idempotency and audit
            "memo": f"IBBPLC IPN: {tr_id}",
        })
        payment.action_post()

        invoice_receivable_lines = invoice.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable" and not line.reconciled
        )
        payment_receivable_lines = payment.move_id.line_ids.filtered(
            lambda line: line.account_id == invoice_receivable_lines[:1].account_id and not line.reconciled
        )
        if invoice_receivable_lines and payment_receivable_lines:
            (invoice_receivable_lines + payment_receivable_lines).reconcile()

        # Re-read computed invoice payment fields
        invoice.invalidate_recordset(["amount_residual", "payment_state"])

        return ipn_response("00", "success", success=True)
