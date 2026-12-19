# -*- coding: utf-8 -*-
from datetime import datetime, date
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re
import requests
import json
from num2words import num2words

import logging
_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"
    _description = "Invoices"

    test_limit =fields.Integer(string="Test Limit")
    test_offset =fields.Integer(string="Test Offset")

    
    def sync_student_profile_data_from_eduerp(self):
        base_url = "http://api.diu.edu.bd/api/v1/getStudentDetailsByEmail?clientId=CSEApi&clientSecret=fc8cfcc4-5f08-4dd0-9527-6e4367bc02dc"
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
        }

        student_id_assign_list = []
        student_id_not_assign_list = []
        students = self.env['dsl.student'].search([('create_date','<','2021-03-20')], order="id", limit=self.test_limit, offset=self.test_offset)
        # print("===================================Total")
        # print(len(students))
        # print("===================================")
        _logger.info("===================================Total")
        _logger.info(len(students))
        _logger.info("===================================")
        for student in students:
            if student.email:
                url_student_info = str(base_url) + "&email=" + str(student.email)
                try:
                    response_student_info = requests.get(url=url_student_info, headers=headers)
                    if response_student_info.status_code == 200 or response_student_info.status_code == 302:
                        data = response_student_info.json()
                        if data['studentId'] is not None:
                            student.sudo().write({
                                'student_id': str(data['studentId'])
                            })
                            student_id_assign_list.append(student.id)
                except:
                    student_id_not_assign_list.append(student.id)
                    pass
            else:
                student_id_not_assign_list.append(student.id)
        
        # print("===================================Assign")
        # print(student_id_assign_list)
        # print("===================================")
        # print(len(student_id_assign_list))
        # print("===================================")
        _logger.info("===================================Assign")
        _logger.info(len(student_id_assign_list))
        _logger.info(student_id_assign_list)
        _logger.info("===================================")
        # print("===================================Not Assign")
        # print(student_id_not_assign_list)
        # print("===================================")
        # print(len(student_id_not_assign_list))
        # print("===================================")
        _logger.info("===================================Not Assign")
        _logger.info(len(student_id_not_assign_list))
        _logger.info(student_id_not_assign_list)
        _logger.info("===================================")

