# -*- coding: utf-8 -*-
from datetime import datetime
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


class HallPaymentInformationWizard(models.TransientModel):
    _name = "hall.payment.information.wizard"
    _description = "Hall Payment Information Wizard"

    is_search = fields.Boolean(string="Is Search", default=False)
    search_student_id = fields.Char(string="Student ID")
    name = fields.Char(string="Name")
    student_id = fields.Char(string="Student ID")
    student_registration_no = fields.Char(string="Student Reg. No")
    payable_amount = fields.Float(string="Payable Amount")
    paid_amount = fields.Float(string="Paid Amount")
    due_amount = fields.Float(string="Due Amount")
    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    currency_id = fields.Many2one(comodel_name="res.currency", string="Currency", related="company_id.currency_id")
    hall_payment_information_line_ids = fields.One2many(comodel_name='hall.payment.information.wizard.line', inverse_name='hall_payment_information_id', string="Lines")


    @api.onchange('search_student_id')
    def onchange_search_student_id(self):
        for line in self:
            if line.search_student_id:
                self.get_payment_information()
  
    
    def get_payment_information(self):
        for row in self:
            if not row.search_student_id:
                raise UserError("Student ID is empty.")
            
            try:
                ## Summary Information
                base_url_summary = "http://apps.diu.edu.bd:8043/rest/hall/v1/payment-collection/get-due/student/"
                headers = {
                    "Content-Type": "application/json;charset=UTF-8",
                    "Accept": "application/json",
                    "clientId": "6ea9ab1baa0efb9e19094440c317e21b",
                    "clientSecret": "bf222fb5-b155-50d5-b8c9-940df99dc580",
                }
                url_summary = str(base_url_summary) + str(row.search_student_id)
                response_summary = requests.get(url=url_summary, headers=headers)
                if response_summary.status_code == 200:
                    data = response_summary.json()
                    if data:
                        if data['studentId'] is None:
                            raise UserError("Data not found.")
                        
                        name = str(data['firstName']) if data['firstName'] is not None else ""
                        student_id = str(data['studentId']) if data['studentId'] is not None else ""
                        total_payable_amount = float(data['payable']) if data['payable'] is not None else 0.0
                        total_paid_amount = float(data['paid']) if data['paid'] is not None else 0.0
                        total_due_amount = float(data['due']) if data['due'] is not None else 0.0

                        cancel_request_id = self.env['dsl.sl.allocation.cancel'].sudo().search(['|', ('student_id_string', '=', row.search_student_id), ('student_registration_no', '=', row.search_student_id)])
                        if cancel_request_id:
                            for cancel in cancel_request_id:
                                cancel.total_payable_amount = total_payable_amount
                                cancel.total_paid_amount = total_paid_amount
                                cancel.total_due_amount = total_due_amount

                        allocation_request_id = self.env['dsl.sl.allocation.request'].sudo().search(['|', ('student_id_string', '=', row.search_student_id), ('student_registration_no', '=', row.search_student_id)])
                        if allocation_request_id:
                            for allocation in allocation_request_id:
                                allocation.total_payable_amount = total_payable_amount
                                allocation.total_paid_amount = total_paid_amount
                                allocation.total_due_amount = total_due_amount

                        renew_request_id = self.env['dsl.sl.allocation.renew'].sudo().search(['|', ('student_id_string', '=', row.search_student_id), ('student_registration_no', '=', row.search_student_id)])
                        if renew_request_id:
                            for renew in renew_request_id:
                                renew.total_payable_amount = total_payable_amount
                                renew.total_paid_amount = total_paid_amount
                                renew.total_due_amount = total_due_amount

                        ## Set Payment Information in this Wizard Relative Fields
                        row.name = name
                        row.student_id = student_id
                        row.payable_amount = total_payable_amount
                        row.paid_amount = total_paid_amount
                        row.due_amount = total_due_amount
                
                ## Details Information
                base_url_details = "http://billapi.daffodilvarsity.edu.bd/smallp/api/StudentHallLedgerAPI?accessKey=$2a$04$egJTWBpqdzgeXDYkym/0l.l7aZCF8b4b9rPFji3E2zZHZiNc.f.z2&StudentID="
                url_details = str(base_url_details) + str(row.search_student_id)
                response_details = requests.get(url=url_details, headers=headers)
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

                            ## Create Payment Information Wizard Line
                            self.env['hall.payment.information.wizard.line'].sudo().create({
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
                                'hall_payment_information_id': row.id,
                            })
            except Exception as e:
                _logger.info(e)
                raise UserError(str(e))
                pass


class HallPaymentInformationWizardLine(models.TransientModel):
    _name = "hall.payment.information.wizard.line"
    _description = "Hall Payment Information Wizard Line"

    student_id = fields.Char(string="Student ID")
    payment_mode = fields.Char(string="Payment Mode")
    payment_head = fields.Char(string="Payment Head")
    payable_date = fields.Datetime(string="Payable Date")
    payable_amount = fields.Float(string="Payable Amount")
    payment_date = fields.Datetime(string="Payment Date")
    payment_amount = fields.Float(string="Payment Amount")
    date = fields.Datetime(string="Date")
    debit = fields.Float(string="Debit")
    credit = fields.Float(string="Credit")
    company_id = fields.Many2one(comodel_name="res.company", string="Company", default=lambda self: self.env.user.company_id.id)
    currency_id = fields.Many2one(comodel_name="res.currency", string="Currency", related="company_id.currency_id")
    hall_payment_information_id = fields.Many2one(comodel_name="hall.payment.information.wizard", string="Payment Information")

