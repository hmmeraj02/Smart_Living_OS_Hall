# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError

import logging
_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "eduerp_student_profile"


class OpStudent(models.Model):
    _inherit = "dsl.student"
    _description = 'Students'

    ## Check EduERP registration status for this student, and register if missing.
    def sync_student_profile_data_from_eduerp(self, student_id=None):
        for student in self:
            if student_id is None:
                student_id = student.student_id_string

            if not student_id:
                raise UserError("Student ID is not assign yet.")

            connector = self.env['dsl.api.connector'].sudo().get_connector(CONNECTOR_CODE)

            try:
                response = connector.request('GET', f'/v4/student/basic-info/{student_id}')
                response.raise_for_status()
                already_registered = response.json().get('status') == 'success'
            except Exception as e:
                _logger.info(e)
                raise UserError(str(e))

            if already_registered:
                student.write({'is_sync_eduerp': True})
            else:
                ## Not registered in EduERP yet - push current profile using the shared sync in daffodil_edu_erp_api.
                student.sync_student_profile_data_to_eduerp(student_id=student_id)
