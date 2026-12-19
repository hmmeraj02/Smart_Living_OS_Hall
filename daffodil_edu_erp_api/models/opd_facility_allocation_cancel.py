# -*- coding: utf-8 -*-
from datetime import datetime, date
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re
import json
from num2words import num2words

import logging
_logger = logging.getLogger(__name__)


class FacilityAllocationCancel(models.Model):
    _inherit = "dsl.sl.allocation.cancel"
    _description = 'Facility Allocation Cancels'

    total_payable_amount = fields.Float(string="EduERP Payable")
    total_paid_amount = fields.Float(string="EduERP Paid")
    total_due_amount = fields.Float(string="EduERP Due")
  
    
    def get_payment_information(self):
        for row in self:
            if not row.student_id:
                raise UserError("Student is not assign yet.")
            if not row.student_id.student_id_string:
                raise UserError("Student ID is not assign yet.")
            
            try:
                ## Summary Information
                connector = self.env['dsl.api.connector'].sudo().get_connector('eduerp_payment_sync')
                student_unique_id = row.student_id.student_registration_no if row.student_id.student_registration_no else row.student_id.student_id_string
                response = connector.request('GET', f'/hall/v1/payment-collection/get-due/student/{student_unique_id}')
                if response.status_code == 200:
                    data = response.json()
                    if data:
                        if data['studentId'] is None:
                            raise UserError("Data not found.")
                        
                        name = str(data['firstName']) if data['firstName'] is not None else ""
                        student_id = str(data['studentId']) if data['studentId'] is not None else ""
                        total_payable_amount = float(data['payable']) if data['payable'] is not None else 0.0
                        total_paid_amount = float(data['paid']) if data['paid'] is not None else 0.0
                        total_due_amount = float(data['due']) if data['due'] is not None else 0.0

                        cancel_request_id = self.env['dsl.sl.allocation.cancel'].sudo().search(['|', '|', ('student_id_string', '=', row.student_id.student_id_string), ('student_id', '=', row.student_id.id), ('student_registration_no', '=', row.student_id.student_registration_no)])
                        if cancel_request_id:
                            for cancel in cancel_request_id:
                                cancel.total_payable_amount = total_payable_amount
                                cancel.total_paid_amount = total_paid_amount
                                cancel.total_due_amount = total_due_amount

                        allocation_request_id = self.env['dsl.sl.allocation.request'].sudo().search(['|', '|', ('student_id_string', '=', row.student_id.student_id_string), ('student_id', '=', row.student_id.id), ('student_registration_no', '=', row.student_id.student_registration_no)])
                        if allocation_request_id:
                            for allocation in allocation_request_id:
                                allocation.total_payable_amount = total_payable_amount
                                allocation.total_paid_amount = total_paid_amount
                                allocation.total_due_amount = total_due_amount

                        renew_request_id = self.env['dsl.sl.allocation.renew'].sudo().search(['|', '|', ('student_id_string', '=', row.student_id.student_id_string), ('student_id', '=', row.student_id.id), ('student_registration_no', '=', row.student_id.student_registration_no)])
                        if renew_request_id:
                            for renew in renew_request_id:
                                renew.total_payable_amount = total_payable_amount
                                renew.total_paid_amount = total_paid_amount
                                renew.total_due_amount = total_due_amount

                        ## Details Information
                        hall_payment_information_lines = []
                        ledger_connector = self.env['dsl.api.connector'].sudo().get_connector('eduerp_hall_ledger_details')
                        ledger_config = ledger_connector.get_config()
                        response_details = ledger_connector.request(
                            'GET', '/smallp/api/StudentHallLedgerAPI',
                            params={'accessKey': ledger_config.get('access_key', ''), 'StudentID': student_unique_id},
                        )
                        if response_details.status_code == 200:
                            data_list = response_details.json()
                            if data_list:
                                for data in data_list:
                                    if data['student_ID'] is None:
                                        raise UserError("Data not found.")
                                
                                    student_id = str(data['student_ID']) if data['student_ID'] is not None else ""
                                    payment_mode = str(data['paymentMode']) if data['paymentMode'] is not None else ""
                                    payment_head = str(data['paY_HEAD']) if data['paY_HEAD'] is not None else ""
                                    payable_date = datetime.strptime(str(data['installmenT_DATE']), "%Y-%m-%dT%H:%M:%S") if data['installmenT_DATE'] is not None else None
                                    if data['installmenT_DATE'] == "1900-01-01T00:00:00":
                                        payable_date = None
                                    payable_amount = float(data['installmenT_AMOUNT']) if data['installmenT_AMOUNT'] is not None else 0.0
                                    payment_amount = float(data['paiedAmount']) if data['paiedAmount'] is not None else 0.0
                                    # payment_date = datetime.strptime(str(data['paymentDate']), "%Y-%m-%dT%H:%M:%S") if data['paymentDate'] is not None else None

                                    # date = False
                                    # debit = 0.0
                                    # if payable_date and payment_date is None:
                                    #     date = payable_date
                                    #     debit = payable_amount
                                    # credit = 0.0
                                    # if payment_date and payable_date is None:
                                    #     date = payment_date
                                    #     credit = payment_amount
                                    
                                    payment_date = None
                                    if data['paymentDate'] is not None:
                                        if '.' in data['paymentDate']:
                                            payment_date = datetime.strptime(str(data['paymentDate']), "%Y-%m-%dT%H:%M:%S.%f")
                                        else:
                                            payment_date = datetime.strptime(str(data['paymentDate']), "%Y-%m-%dT%H:%M:%S")
                                    if data['paymentDate'] == "1900-01-01T00:00:00":
                                        payment_date = None

                                    date = False
                                    debit = 0.0
                                    if payable_amount > 0.0:
                                        date = payable_date
                                        debit = payable_amount
                                    credit = 0.0
                                    if payment_amount > 0.0:
                                        date = payment_date
                                        credit = payment_amount

                                    ## List of Payment Information Wizard Line
                                    hall_payment_information_lines.append((0, 0, {
                                        'student_id': student_id,
                                        'payment_mode': payment_mode,
                                        'payment_head': payment_head,
                                        'payable_date': payable_date,
                                        'payable_amount': payable_amount,
                                        'payment_date': payment_date,
                                        'payment_amount': payment_amount,
                                        'date': date,
                                        'debit': debit,
                                        'credit': credit,
                                    }))

                        ## Open Payment Information Wizard
                        if hall_payment_information_lines == []:
                            return {
                                'name': _('Hall Payment Information'),
                                'type': 'ir.actions.act_window',
                                'view_type': 'form',
                                'view_mode': 'form',
                                'view_id': self.env.ref('daffodil_edu_erp_api.hall_payment_information_wizard_form_view').id,
                                'res_model': 'object',
                                'res_model': 'hall.payment.information.wizard',
                                'target': 'new',
                                'context': {
                                    'default_name': name,
                                    'default_student_id': student_id,
                                    'default_payable_amount': total_payable_amount,
                                    'default_paid_amount': total_paid_amount,
                                    'default_due_amount': total_due_amount,
                                },
                            }
                        else:
                            return {
                                'name': _('Hall Payment Information'),
                                'type': 'ir.actions.act_window',
                                'view_type': 'form',
                                'view_mode': 'form',
                                'view_id': self.env.ref('daffodil_edu_erp_api.hall_payment_information_wizard_form_view').id,
                                'res_model': 'object',
                                'res_model': 'hall.payment.information.wizard',
                                'target': 'new',
                                'context': {
                                    'default_name': name,
                                    'default_student_id': student_id,
                                    'default_payable_amount': total_payable_amount,
                                    'default_paid_amount': total_paid_amount,
                                    'default_due_amount': total_due_amount,
                                    'default_hall_payment_information_line_ids': hall_payment_information_lines,
                                },
                            }
            except Exception as e:
                _logger.info(e)
                raise UserError(str(e))
                pass
