# -*- coding: utf-8 -*-
from odoo import models

STUDENT_INPUT = "Student registration no (or ID)"


def _json(response):
    try:
        return response.json()
    except ValueError:
        return None


class DslApiConnector(models.Model):
    _inherit = "dsl.api.connector"

    def _get_test_scenarios(self):
        scenarios = super()._get_test_scenarios()
        hints_auth = {401: "EduERP rejected clientId/clientSecret. Check Extra Headers on this connector.",
                      403: "EduERP rejected clientId/clientSecret. Check Extra Headers on this connector."}
        if self.code == "eduerp_payment_sync":
            return [{
                "key": "get_due", "label": "Get hall due of a student",
                "description": "GET .../hall/v1/payment-collection/get-due/student/{id}: the same call the allocation 'Get Payment Information' button makes. Proves URL, credentials and the student lookup.",
                "input_label": STUDENT_INPUT, "input_default": "DEMO-REG-008", "expected": [200],
                "hints": {**hints_auth, 404: "EduERP does not know this student. Try a registration no that exists there."},
            }]
        if self.code == "eduerp_student_profile":
            return [{
                "key": "basic_info", "label": "Is the student registered in EduERP?",
                "description": "GET .../v4/student/basic-info/{id}: the existence check used before a profile push. Read-only.",
                "input_label": STUDENT_INPUT, "input_default": "DEMO-008", "expected": [200],
                "hints": {404: "EduERP has no such student (a valid answer: the push would register them)."},
            }]
        if self.code == "eduerp_hall_ledger_details":
            return [{
                "key": "ledger", "label": "Hall ledger lines of a student",
                "description": "GET .../StudentHallLedgerAPI with the stored access key: itemised ledger lines for the payment wizard.",
                "input_label": STUDENT_INPUT, "input_default": "DEMO-008", "expected": [200],
                "hints": {401: "The access key was refused. Check 'access_key' in Extra Config.",
                          403: "The access key was refused. Check 'access_key' in Extra Config."},
            }]
        return scenarios

    def _run_test_scenario(self, key, input_value=None):
        if self.code == "eduerp_payment_sync" and key == "get_due":
            return self._scenario_http(
                "GET", f"/hall/v1/payment-collection/get-due/student/{input_value}",
                accept=lambda r: self._edu_note(r, lambda d: f"{d.get('firstName') or 'Student'}: payable {d.get('payable')}, paid {d.get('paid')}, due {d.get('due')}." if isinstance(d, dict) and 'due' in d else "Answered 200 (no due figure in the reply, see Response tab)."),
            )
        if self.code == "eduerp_student_profile" and key == "basic_info":
            return self._scenario_http(
                "GET", f"/v4/student/basic-info/{input_value}",
                accept=lambda r: self._edu_note(r, lambda d: "Student is registered in EduERP." if isinstance(d, dict) and d.get("status") == "success" else "EduERP answered: student not registered yet (a profile push would create them)."),
            )
        if self.code == "eduerp_hall_ledger_details" and key == "ledger":
            cfg = self.get_config()
            return self._scenario_http(
                "GET", "/smallp/api/StudentHallLedgerAPI",
                params={"accessKey": cfg.get("access_key", ""), "StudentID": input_value},
                accept=lambda r: self._edu_note(r, lambda d: f"{len(d)} ledger line(s) returned." if isinstance(d, list) else "Answered 200 (see Response tab)."),
            )
        return super()._run_test_scenario(key, input_value)

    @staticmethod
    def _edu_note(response, describe):
        return True, describe(_json(response))
