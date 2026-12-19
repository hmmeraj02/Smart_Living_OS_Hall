# -*- coding: utf-8 -*-
import hashlib

from odoo import fields, models

TEST_STUDENT_REF = "DEMO-008"


class DslApiConnector(models.Model):
    _inherit = "dsl.api.connector"

    bank_payment_journal_id = fields.Many2one(
        "account.journal",
        string="Payment Journal",
        domain=[("type", "=", "bank")],
        help="Bank journal used when /v1/payment creates inbound payments for this connector.",
    )

    def _run_self_test(self):
        """bank_api is inbound (the bank calls us) with a computed SHA512
        signature, so it can't be expressed as static config_json - build a
        real, correctly-signed getFeeInfo request and call our own running
        server with it. Read-only: getFeeInfo never mutates data."""
        if self.code != "bank_api":
            return super()._run_self_test()

        # Deliberately NOT web.base.url: this call runs server-side, in the
        # same process as the route it's testing, so it must hit the
        # container-internal address/port - web.base.url is the
        # externally-facing URL (often a different host/port behind a proxy
        # or Docker port mapping) and would not loop back correctly.
        base_url = "http://127.0.0.1:8069"
        random_salt = "hub-self-test"
        password = self.password or ""
        signature = hashlib.sha512(
            f"{password}{random_salt}{TEST_STUDENT_REF}".encode("utf-8")
        ).hexdigest()
        payload = {
            "operation": "FEE_INFO",
            "iid": "dci",
            "referenceId": TEST_STUDENT_REF,
            "random": random_salt,
            "userId": self.username or "",
            "password": signature,
        }
        try:
            self.request(
                "POST", f"{base_url.rstrip('/')}/v1/getFeeInfo",
                json_body=payload, is_test=True,
                # Tells the controller's own inbound logging this is a test
                # call too, so it doesn't create a second, unflagged log row
                # that would pollute real health/success-rate stats.
                headers={"X-Dsl-Hub-Test": "1"},
            )
        except Exception:
            pass  # failure already captured on the log row
        return self.log_ids.sorted("id", reverse=True)[:1]
