# -*- coding: utf-8 -*-
from odoo import models

TEST_STUDENT_ID = "DEMO-008"


class DslApiConnector(models.Model):
    _inherit = "dsl.api.connector"

    def _run_self_test(self):
        """student_portal_api is inbound (the Student Portal calls us) and
        authenticates via a query-string api_key rather than a header, so the
        base request()'s header-based api_key auth doesn't apply - build the
        real query string with this connector's own live api_key and call our
        own running server. Read-only: /hall/dues never mutates data."""
        if self.code != "student_portal_api":
            return super()._run_self_test()

        # Deliberately NOT web.base.url: this call runs server-side, in the
        # same process as the route it's testing, so it must hit the
        # container-internal address/port - web.base.url is the
        # externally-facing URL (often a different host/port behind a proxy
        # or Docker port mapping) and would not loop back correctly.
        base_url = "http://127.0.0.1:8069"
        try:
            self.request(
                "GET", f"{base_url.rstrip('/')}/student/portal/hall/dues",
                params={"student_id": TEST_STUDENT_ID, "api_key": self.api_key or ""},
                is_test=True,
                # Tells the controller's own inbound logging this is a test
                # call too, so it doesn't create a second, unflagged log row.
                headers={"X-Dsl-Hub-Test": "1"},
            )
        except Exception:
            pass  # failure already captured on the log row
        return self.log_ids.sorted("id", reverse=True)[:1]
