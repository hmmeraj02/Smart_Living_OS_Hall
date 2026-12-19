# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import timedelta, datetime, date, timedelta
from dateutil.relativedelta import relativedelta
from pytz import utc
from odoo import models, fields, api, _
from odoo.http import request
from odoo.tools import float_utils


class StudentAccountDashboard(models.Model):
    _name = "dsl.student.accounts.dashboard"
    _description = "Student Accounts Dashboard"

    active = fields.Boolean(string="Active", default=True)

    count_total_collection = fields.Integer(string='Total Collection', compute='_compute_count_total_collection')
    count_total_collection_amount = fields.Float(string='Total Collection Amount', compute='_compute_count_total_collection_amount')
    count_total_clearance_given = fields.Integer(string='Total Clearance Given', compute='_compute_count_total_clearance_given')

    count_total_cash_collection = fields.Integer(string='Total Cash Collection', compute='_compute_count_total_cash_collection')
    count_total_bank_collection = fields.Integer(string='Total Bank Collection', compute='_compute_count_total_bank_collection')
    count_total_cash_collection_amount = fields.Float(string='Total Cash Collection Amount', compute='_compute_count_total_cash_collection_amount')
    count_total_bank_collection_amount = fields.Float(string='Total Bank Collection Amount', compute='_compute_count_total_bank_collection_amount')

    count_monthly_total_collection = fields.Integer(string='Total Collection(Monthly)', compute='_compute_count_monthly_total_collection')
    count_monthly_total_collection_amount = fields.Float(string='Total Collection Amount(Monthly)', compute='_compute_count_monthly_total_collection_amount')
    count_monthly_total_clearance_given = fields.Integer(string='Total Clearance Given(Monthly)', compute='_compute_count_monthly_total_clearance_given')



    @api.model
    def student_accounts_check_user_group(self):
        uid = request.session.uid
        user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
        if user.has_group('base.group_user'):
            return True
        else:
            return False

    @api.model
    def get_total_information(self):
        dashboard_table = self.env['dsl.student.accounts.dashboard'].sudo().search([])
        if dashboard_table:
            ledger_data = []
            clearance_data = []
            present_date = datetime.now().strftime("%Y-%m-%d")
            ledger = self.env['opd.payment.ledger.history'].sudo().read_group([('search_date', '=', present_date)],['user_id'],['user_id'])
            for line in ledger:
                rec = {'employee_name': line['user_id'][1],'check_data':line['user_id_count']}
                ledger_data.append(rec)

            clearance = self.env['opd.student.clearance'].sudo().read_group([('create_date', '=like', present_date + "%")],['user_id'],['user_id'])
            for line in clearance:
                rec = {'employee_name': line['user_id'][1],'check_data':line['user_id_count']}
                clearance_data.append(rec)

            return {
                'total_collection': dashboard_table.count_total_collection,
                'total_collection_amount': dashboard_table.count_total_collection_amount,
                'total_clearance_given': dashboard_table.count_total_clearance_given,
                'by_cash': dashboard_table.count_total_cash_collection,
                'by_bank': dashboard_table.count_total_bank_collection,
                'by_cash_amount': dashboard_table.count_total_cash_collection_amount,
                'by_bank_amount': dashboard_table.count_total_bank_collection_amount,
                'total_collection_monthly': dashboard_table.count_monthly_total_collection,
                'total_collection_amount_monthly': dashboard_table.count_monthly_total_collection_amount,
                'total_clearance_given_monthly': dashboard_table.count_monthly_total_clearance_given,
                'ledger_histories': ledger_data,
                'clearance': clearance_data,
            }
        else:
            return False

    # Daily total collection and clearance information
    def _compute_count_total_collection(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%")])
            line.count_total_collection = len(total_collection)

    def _compute_count_total_collection_amount(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%")])
            total_amount = 0
            for amount in total_collection:
                total_amount = total_amount + amount.total_paid
            line.count_total_collection_amount = format(float(total_amount), '.2f')

    def _compute_count_total_clearance_given(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_clearance = self.env['opd.student.clearance'].sudo().search([('user_id', '=', user.id), ('create_date', '=like', present_date + "%")])
            line.count_total_clearance_given = len(total_clearance)


    # Monthly total collection and clearance information
    def _compute_count_monthly_total_collection(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            date = datetime.now() + timedelta(hours=6)
            total_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id)])
            total_amount = 0
            for amount in total_collection:
                collection_date = amount.payment_date + timedelta(hours=6)
                if collection_date.month == date.month:
                    total_amount = total_amount + 1
            line.count_monthly_total_collection = total_amount

    def _compute_count_monthly_total_collection_amount(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            date = datetime.now() + timedelta(hours=6)
            total_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id)])
            total_amount = 0
            for amount in total_collection:
                collection_date = amount.payment_date + timedelta(hours=6)
                if collection_date.month == date.month:
                    total_amount = total_amount + amount.total_paid
            line.count_monthly_total_collection_amount = format(float(total_amount), '.2f')

    def _compute_count_monthly_total_clearance_given(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            date = datetime.now() + timedelta(hours=6)
            total_clearance_ids = self.env['opd.student.clearance'].sudo().search([('user_id', '=', user.id)])
            total_clearance = 0
            for clearance in total_clearance_ids:
                clearance_date = clearance.create_date + timedelta(hours=6)
                if clearance_date.month == date.month:
                    total_clearance = total_clearance + 1
            line.count_monthly_total_clearance_given = total_clearance


    # Total Daily Collection (Journal-wise)
    def _compute_count_total_cash_collection(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_cash_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%"), ('journal_id.name', '=', 'Cash')])
            line.count_total_cash_collection = len(total_cash_collection)

    def _compute_count_total_bank_collection(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_bank_collection = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%"), ('journal_id.name', '=', 'Bank')])
            line.count_total_bank_collection = len(total_bank_collection)

    def _compute_count_total_cash_collection_amount(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_cash_collection_amount = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%"), ('journal_id.name', '=', 'Cash')])
            total_amount = 0
            for amount in total_cash_collection_amount:
                total_amount = total_amount + amount.total_paid
            line.count_total_cash_collection_amount = format(float(total_amount), '.2f')

    def _compute_count_total_bank_collection_amount(self):
        for line in self:
            uid = request.session.uid
            user = self.env['res.users'].sudo().search([('id', '=', uid)], limit=1)
            present_date = datetime.now().strftime("%Y-%m-%d")
            total_bank_collection_amount = self.env['opd.payment.collection'].sudo().search([('user_id', '=', user.id), ('payment_date', '=like', present_date + "%"), ('journal_id.name', '=', 'Bank')])
            total_amount = 0
            for amount in total_bank_collection_amount:
                total_amount = total_amount + amount.total_paid
            line.count_total_bank_collection_amount = format(float(total_amount), '.2f')
