# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError

import logging
_logger = logging.getLogger(__name__)

CONNECTOR_CODE = "eduerp_student_profile"


class OpStudent(models.Model):
    _inherit = "dsl.student"
    _description = 'Students'

    is_sync_eduerp = fields.Boolean(string="Sync EduERP", default=False)
    is_sync_eduerp_note = fields.Text(string="Sync EduERP Note")

    ## Sync Student data to EduERP
    def sync_student_profile_data_to_eduerp(self, student_id=None, student_registration_no=None):
        for student in self:
            if not student.is_sync_eduerp:
                if student_id is None:
                    student_id = student.student_id_string

                if student_registration_no is None:
                    student_registration_no = student.student_registration_no

                if not student_id:
                    raise UserError("Student ID is not assign yet.")

                connector = self.env['dsl.api.connector'].sudo().get_connector(CONNECTOR_CODE)
                payload = {
                    "id": student.student_registration_no or student.student_id_string,
                    "student_code": student.student_id_string,
                    "person": {
                        "firstName": student.first_name or student.name or "",
                        "lastName": student.last_name or "",
                        "sex": (student.gender or "").upper() or None,
                        "birthDate": f"{student.date_of_birth:%Y-%m-%d}T00:00:00" if student.date_of_birth else None,
                        "email": student.email,
                        "mobile": student.mobile or student.phone,
                        "presentHouse": student.street,
                        "presentStreet": student.street2,
                        "presentCountry": student.country_id.name if student.country_id else None,
                        "presentZipCode": student.zip,
                        "personType": "Student",
                        "nationality": student.nationality,
                        "stuEnabled": 1,
                    },
                }
                try:
                    response = connector.request('POST', '/v1/student', json_body=payload)
                    response.raise_for_status()
                except Exception as e:
                    student.is_sync_eduerp_note = str(e)
                    raise UserError(str(e))
                student.write({
                    'is_sync_eduerp': True,
                    'is_sync_eduerp_note': str(response.json() if response.content else response.text),
                })
