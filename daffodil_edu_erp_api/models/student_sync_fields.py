# -*- coding: utf-8 -*-
from odoo import fields, models


class DslStudentSyncFields(models.Model):
    _inherit = "dsl.student"

    eduerp_sync_source = fields.Selection(
        [("manual", "Manual Sync"), ("auto", "Auto Sync (nightly)")],
        string="Created by EduERP Sync", readonly=True, copy=False, index=True,
    )
    eduerp_id_review = fields.Boolean(
        string="Verify Student ID", readonly=True, copy=False, index=True,
        help="The long Student ID was derived (or generated) during EduERP sync. Please verify it.",
    )
