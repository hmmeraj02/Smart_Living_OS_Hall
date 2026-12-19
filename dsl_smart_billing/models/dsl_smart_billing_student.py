# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.osv import expression


class DslStudent(models.Model):
    _inherit = "dsl.student"

    billing_fee_line_ids = fields.One2many("dsl.smart.billing.fee.line", "student_id", string="Hall Billing Fee Lines")
    billing_fee_ids = fields.Many2many(
        "dsl.smart.billing.fee",
        "dsl_student_smart_billing_fee_rel",
        "student_id",
        "fee_id",
        string="Hall Billing Fees",
    )

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        if not self.env.context.get("smart_billing_student_search"):
            return super().name_search(name=name, args=args, operator=operator, limit=limit)

        args = args or []
        search_domain = []
        if name:
            search_domain = expression.OR([
                [("name", operator, name)],
                [("student_id_string", operator, name)],
                [("student_registration_no", operator, name)],
            ])
        students = self.search_read(
            expression.AND([args, search_domain]),
            fields=["student_id_string", "student_registration_no", "name"],
            limit=limit,
        )
        return [(student["id"], "%s | %s | %s" % (
            student.get("student_id_string") or "-",
            student.get("student_registration_no") or "-",
            student.get("name") or "-",
        )) for student in students]
