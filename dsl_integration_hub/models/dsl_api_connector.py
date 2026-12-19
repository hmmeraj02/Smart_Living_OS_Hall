# -*- coding: utf-8 -*-
import json
import logging
import time

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

BODY_LOG_LIMIT = 5000
HEALTH_SAMPLE_SIZE = 20


class DslApiConnector(models.Model):
    _name = "dsl.api.connector"
    _description = "Integration Hub - API Connector"
    _order = "name"
    _sql_constraints = [
        ("code_unique", "unique(code)", "Connector code must be unique."),
    ]

    code = fields.Char(
        string="Code", required=True, copy=False,
        help="Unique technical key used by the owning module to look up this "
             "connector, e.g. 'eduerp_payment_sync'.",
    )
    name = fields.Char(string="Name", required=True)
    module_name = fields.Char(
        string="Owning Module",
        help="Technical name of the addon that registered this connector. "
             "Informational only.",
    )
    active = fields.Boolean(
        string="Enabled", default=True,
        help="Switch off to stop this integration (crons/controllers should "
             "check this before doing any external call) without uninstalling "
             "the module.",
    )

    base_url = fields.Char(string="Base URL")
    auth_type = fields.Selection(
        [
            ("none", "None"),
            ("api_key", "API Key (header)"),
            ("basic", "Basic Auth"),
            ("custom_header", "Custom Header(s)"),
        ],
        string="Auth Type", default="none", required=True,
    )
    api_key_header = fields.Char(string="API Key Header Name", default="Authorization")
    api_key = fields.Char(string="API Key / Token", groups="base.group_system")
    username = fields.Char(string="Username", groups="base.group_system")
    password = fields.Char(string="Password", groups="base.group_system")
    extra_headers_json = fields.Text(
        string="Extra Headers (JSON)", groups="base.group_system",
        help='e.g. {"clientId": "...", "clientSecret": "..."}',
    )

    timeout = fields.Integer(string="Timeout (s)", default=20)
    retry_count = fields.Integer(string="Retries", default=0)

    config_json = fields.Text(
        string="Extra Config (JSON)",
        help="Free-form settings specific to this integration that the hub "
             "doesn't need to know about in advance, e.g. {\"created_by\": \"710002592\"}.",
    )

    log_ids = fields.One2many("dsl.api.log", "connector_id", string="Call Logs")
    log_count = fields.Integer(string="Calls Logged", compute="_compute_log_count")

    last_call_at = fields.Datetime(string="Last Call", compute="_compute_health", store=False)
    last_call_success = fields.Boolean(string="Last Call Succeeded", compute="_compute_health", store=False)
    calls_today = fields.Integer(string="Calls Today", compute="_compute_health", store=False)
    success_rate = fields.Float(string="Success Rate", compute="_compute_health", store=False)
    health_status = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("no_data", "No Data Yet"),
            ("healthy", "Healthy"),
            ("warning", "Warning"),
            ("error", "Error"),
        ],
        string="Health", compute="_compute_health", store=False,
    )

    @api.depends("log_ids")
    def _compute_log_count(self):
        for rec in self:
            rec.log_count = len(rec.log_ids)

    def _compute_health(self):
        today_start = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        Log = self.env["dsl.api.log"].sudo()
        for rec in self:
            recent = Log.search(
                [("connector_id", "=", rec.id), ("is_test", "=", False)],
                order="create_date desc", limit=HEALTH_SAMPLE_SIZE,
            )
            rec.calls_today = Log.search_count([
                ("connector_id", "=", rec.id), ("create_date", ">=", today_start),
                ("is_test", "=", False),
            ])

            if not recent:
                rec.last_call_at = False
                rec.last_call_success = False
                rec.success_rate = 0.0
                rec.health_status = "disabled" if not rec.active else "no_data"
                continue

            rec.last_call_at = recent[0].create_date
            rec.last_call_success = recent[0].success
            success_count = len(recent.filtered("success"))
            rec.success_rate = (success_count / len(recent)) * 100.0

            if not rec.active:
                rec.health_status = "disabled"
            elif rec.success_rate >= 90:
                rec.health_status = "healthy"
            elif rec.success_rate >= 50:
                rec.health_status = "warning"
            else:
                rec.health_status = "error"

    # ── Adapter-facing API ───────────────────────────────────────────────────

    @api.model
    def get_connector(self, code):
        """Look up a connector by its code, including disabled ones, so the
        caller can tell 'not registered' apart from 'switched off' and react
        accordingly (raise vs skip). Adapters that should hard-fail on a
        disabled connector can just call .request() on the result, which
        raises on its own if the connector is inactive."""
        connector = self.sudo().with_context(active_test=False).search([("code", "=", code)], limit=1)
        if not connector:
            raise UserError(
                f"Integration Hub: no connector registered with code '{code}'. "
                f"Did the owning module ship its connector data file?"
            )
        return connector

    def get_config(self):
        """Return the merged config dict adapters use to build requests."""
        self.ensure_one()
        try:
            extra = json.loads(self.config_json) if self.config_json else {}
        except ValueError:
            extra = {}
        config = {
            "base_url": (self.base_url or "").rstrip("/"),
            "timeout": self.timeout or 20,
        }
        config.update(extra)
        return config

    def _build_headers(self, headers=None):
        self.ensure_one()
        result = dict(headers or {})
        if self.auth_type == "api_key" and self.api_key:
            result[self.api_key_header or "Authorization"] = self.api_key
        elif self.auth_type == "custom_header" and self.extra_headers_json:
            try:
                result.update(json.loads(self.extra_headers_json))
            except ValueError:
                _logger.warning(
                    "dsl.api.connector[%s]: extra_headers_json is not valid JSON", self.code
                )
        return result

    def request(self, method, path="", headers=None, params=None, json_body=None, data=None, is_test=False):
        """Shared HTTP call: applies auth/timeout/retry from the connector's own
        config and logs every attempt to dsl.api.log. Raises UserError if the
        connector is disabled, so adapters don't need to duplicate that guard.
        Pass is_test=True for calls made by the 'Test Connection' button so
        they're flagged on the log and excluded from health/dashboard stats."""
        self.ensure_one()
        if not self.active:
            raise UserError(f"Integration '{self.name}' is currently disabled.")

        url = path if path.startswith("http") else f"{(self.base_url or '').rstrip('/')}/{path.lstrip('/')}"
        request_headers = self._build_headers(headers)
        auth = (self.username, self.password) if self.auth_type == "basic" else None

        attempts = max(1, (self.retry_count or 0) + 1)
        last_exc = None
        for attempt in range(1, attempts + 1):
            start = time.monotonic()
            try:
                response = requests.request(
                    method=method, url=url, headers=request_headers, params=params,
                    json=json_body, data=data, auth=auth, timeout=self.timeout or 20,
                )
                duration_ms = int((time.monotonic() - start) * 1000)
                self._log_call(
                    method=method, endpoint=url, status_code=response.status_code,
                    success=response.ok, duration_ms=duration_ms,
                    request_body=json_body or data, response_body=self._safe_text(response),
                    is_test=is_test,
                )
                return response
            except Exception as exc:
                duration_ms = int((time.monotonic() - start) * 1000)
                last_exc = exc
                self._log_call(
                    method=method, endpoint=url, status_code=0, success=False,
                    duration_ms=duration_ms, request_body=json_body or data,
                    response_body=None, error=str(exc), is_test=is_test,
                )
                if attempt < attempts:
                    continue
        raise UserError(f"{self.name}: request failed after {attempts} attempt(s): {last_exc}")

    @api.model
    def get_dashboard_data(self):
        """Aggregated data for the Integration Hub dashboard client action."""
        connectors = self.with_context(active_test=False).search([])
        connectors._compute_health()  # non-stored compute, force it once up front

        rows = []
        for c in connectors:
            rows.append({
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "module_name": c.module_name or "",
                "base_url": c.base_url or "",
                "active": c.active,
                "health_status": c.health_status,
                "last_call_at": c.last_call_at and fields.Datetime.to_string(c.last_call_at) or None,
                "calls_today": c.calls_today,
                "success_rate": round(c.success_rate, 1),
                "log_count": c.log_count,
            })

        total = len(connectors)
        active_count = len(connectors.filtered("active"))
        attention_count = len(connectors.filtered(lambda c: c.health_status in ("warning", "error")))
        calls_today_total = sum(c.calls_today for c in connectors)

        Log = self.env["dsl.api.log"].sudo()
        recent_failures = Log.search(
            [("success", "=", False), ("is_test", "=", False)],
            order="create_date desc", limit=8,
        )
        failures = [{
            "id": log.id,
            "connector": log.connector_id.name,
            "endpoint": log.endpoint,
            "method": log.method,
            "status_code": log.status_code,
            "error": log.error or (f"HTTP {log.status_code}" if log.status_code else "Failed"),
            "create_date": fields.Datetime.to_string(log.create_date),
        } for log in recent_failures]

        return {
            "kpis": {
                "total": total,
                "active": active_count,
                "attention": attention_count,
                "calls_today": calls_today_total,
            },
            "connectors": rows,
            "recent_failures": failures,
        }

    def action_view_logs(self):
        self.ensure_one()
        return {
            "name": f"Call Logs - {self.name}",
            "type": "ir.actions.act_window",
            "res_model": "dsl.api.log",
            "view_mode": "list,form",
            "domain": [("connector_id", "=", self.id)],
            "context": {"default_connector_id": self.id},
        }

    @staticmethod
    def _safe_text(response):
        try:
            return response.text
        except Exception:
            return None

    def _log_call(self, method, endpoint, status_code, success, duration_ms,
                   request_body=None, response_body=None, error=None, is_test=False):
        self.ensure_one()

        def _trim(value):
            if value is None:
                return False
            text = value if isinstance(value, str) else json.dumps(value, default=str)
            return text[:BODY_LOG_LIMIT]

        return self.env["dsl.api.log"].sudo().create({
            "connector_id": self.id,
            "method": method,
            "endpoint": endpoint,
            "status_code": status_code,
            "success": success,
            "duration_ms": duration_ms,
            "request_body": _trim(request_body),
            "response_body": _trim(response_body),
            "error": error or False,
            "is_test": is_test,
        })

    # ── Test Connection ──────────────────────────────────────────────────────
    # A "test" is a real call through the exact same code path as production
    # traffic (self.request(), or a real HTTP call to our own routes for
    # inbound connectors) - never a mock. A green result means the real path
    # actually works, not that a simulation would have worked. Every test call
    # is flagged is_test=True on its log row and uses a safe, read-only
    # endpoint/payload - it must never create or mutate real data on the far
    # end. Adapters whose auth or safe-test-endpoint can't be expressed as
    # static config (e.g. a computed signature, or an inbound route that needs
    # a locally-known secret) override _run_self_test() by matching on
    # self.code - see dsl_bank_api and daffodil_student_portal_api for
    # examples.

    def action_test_connection(self):
        self.ensure_one()
        if not self.active:
            raise UserError(
                f"'{self.name}' is disabled. Enable it first, then test."
            )
        log = self._run_self_test()
        return {
            "name": f"Test Result - {self.name}",
            "type": "ir.actions.act_window",
            "res_model": "dsl.api.log",
            "res_id": log.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _run_self_test(self):
        """Default test: a generic outbound call built from this connector's
        own config_json ('test_method'/'test_path'/'test_params'/'test_body').
        Returns the dsl.api.log row so the caller can show it. Works
        unmodified for any outbound connector whose adapter declared a safe,
        read-only test recipe in its connector data file - no adapter code
        needed for those. Raises a clear UserError if no recipe is set,
        rather than firing an unpredictable request."""
        self.ensure_one()
        cfg = self.get_config()
        test_path = cfg.get("test_path")
        if test_path is None:
            raise UserError(
                f"No test recipe configured for '{self.name}'. Add "
                f"'test_path' (and optionally 'test_method'/'test_params'/"
                f"'test_body') to its Extra Config, or ask the owning module "
                f"to override _run_self_test()."
            )
        method = cfg.get("test_method", "GET")
        params = cfg.get("test_params")
        body = cfg.get("test_body")
        try:
            response = self.request(method, test_path, params=params, json_body=body, is_test=True)
            response.raise_for_status()
        except Exception:
            pass  # the failure is already captured on the log row by request()
        return self.log_ids.sorted("id", reverse=True)[:1]
