# -*- coding: utf-8 -*-
from odoo import fields, models


class DslApiLog(models.Model):
    _name = "dsl.api.log"
    _description = "Integration Hub - API Call Log"
    _order = "create_date desc"
    _rec_name = "endpoint"

    connector_id = fields.Many2one(
        "dsl.api.connector", string="Connector", required=True,
        ondelete="cascade", index=True,
    )
    method = fields.Char(string="HTTP Method")
    endpoint = fields.Char(string="Endpoint")
    status_code = fields.Integer(string="Status Code")
    success = fields.Boolean(string="Success", default=False)
    duration_ms = fields.Integer(string="Duration (ms)")
    request_body = fields.Text(string="Request Body")
    response_body = fields.Text(string="Response Body")
    error = fields.Text(string="Error")
    is_test = fields.Boolean(
        string="Test Call", default=False,
        help="Created by the 'Test Connection' button rather than real traffic.",
    )
