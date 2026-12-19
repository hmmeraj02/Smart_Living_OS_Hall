# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.http import Controller, request, route
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from datetime import datetime, date
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, tools

class SSPReviewController(Controller):

    @route('/ssp-review/<int:company_id>/<string:report_type>/<string:start_date>/<string:end_date>', type='http', auth='user')
    def ssp_review(self, company_id, report_type, start_date, end_date, **post):
        if not request.env.user.has_group('dsl_ssp_review_hms.group_ssp_review_dashboard_user'):
            raise Forbidden()
        if company_id not in request.env.companies.ids:
            raise Forbidden()
        try:
            start_date = fields.Date.to_date(start_date)
            end_date = fields.Date.to_date(end_date)
        except (ValueError, TypeError):
            raise BadRequest('Invalid report dates.')
        if not start_date or not end_date or start_date > end_date:
            raise BadRequest('Invalid report date range.')
        company_list = request.env['res.company'].search([
            ('id', 'child_of', company_id), ('id', 'in', request.env.companies.ids),
        ]).ids
        if report_type == "total-invoiced-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Invoice Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Invoice Date',
                'Invoice Number',
                'Customer',
                'Salesman',
                'Invoice Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency'
            ]
            data_line = list()
            total_invoice_amount = 0

            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','>=',start_date),('invoice_date','<=',end_date),('state','in',['posted']),('move_type','=','out_invoice')])
                for invoice in all_invoices:
                    total_invoice_amount += invoice.amount_total
                    data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","",total_invoice_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)

        if report_type == "total-invoice-received-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Invoice Received Amount Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Invoice Number',
                'Customer',
                'Invoice Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_invoice_received_amount = 0

            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','inbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    for invoice_id in payment.reconciled_invoice_ids:
                        if invoice_id.invoice_date and start_date <= invoice_id.invoice_date <= end_date:
                            partials, _exchange_moves = invoice_id._get_reconciled_invoices_partials()
                            amount = sum(amount for partial, amount, line in partials if line.payment_id == payment)
                            total_invoice_received_amount += amount
                            data_line.append((payment.date, payment.name, invoice_id.name, payment.partner_id.name, invoice_id.amount_total, amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_invoice_received_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-invoice-due-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Invoice Due Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Invoice Date',
                'Invoice Number',
                'Customer',
                'Salesman',
                'Invoice Amount',
                'Invoice Due',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_invoice_due_amount = 0

            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','>=',start_date),('invoice_date','<=',end_date),('state','in',['posted']),('move_type','=','out_invoice')])
                for invoice in all_invoices:
                    if invoice.amount_residual>0:
                        total_invoice_due_amount += invoice.amount_residual
                        data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total, invoice.amount_residual))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_invoice_due_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-due-collection-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Invoice Due Collection Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Invoice Number',
                'Customer',
                'Invoiced Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_due_collection_amount = 0

            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','inbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    # invoice_id = payment.reconciled_invoice_ids
                    for invoice_id in payment.reconciled_invoice_ids:
                        payment_amount = 0
                        payment_lines, _exchange_moves = invoice_id._get_reconciled_invoices_partials()
                        for line in payment_lines:
                            if line[2].payment_id.id == payment.id:
                                payment_amount += line[1]

                        if invoice_id and fields.Date.from_string(invoice_id.invoice_date) < start_date:
                            total_due_collection_amount += payment_amount
                            data_line.append((payment.date, payment.name, payment.memo, payment.partner_id.name, invoice_id.amount_total, payment_amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_due_collection_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-received-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Received Payment Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Invoice Number',
                'Customer',
                'Invoiced Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_received_payment_amount = 0

            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','inbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    invoice_id = payment.reconciled_invoice_ids
                    total_received_payment_amount += payment.amount
                    data_line.append((payment.date, payment.name, payment.memo, payment.partner_id.name, sum(invoice_id.mapped('amount_total')), payment.amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_received_payment_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-invoice-refund-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Invoice Refund Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Invoice Date',
                'Invoice Number',
                'Customer',
                'Salesman',
                'Invoice Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            total_invoice_refund_amount = 0
            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','>=',start_date),('invoice_date','<=',end_date),('state','in',['posted']),('move_type','=','out_refund')])
                for invoice in all_invoices:
                    total_invoice_refund_amount += invoice.amount_total
                    data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","",total_invoice_refund_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
    
        ######################## Purchase
        if report_type == "total-bill-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Bill Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Bill Date',
                'Bill Number',
                'Customer',
                'Salesman',
                'Bill Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency'
            ]
            data_line = list()
            total_invoice_amount = 0

            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','>=',start_date),('invoice_date','<=',end_date),('state','in',['posted']),('move_type','=','in_invoice')])
                for invoice in all_invoices:
                    total_invoice_amount += invoice.amount_total
                    data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","",total_invoice_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-bill-paid-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Bill Payments Amount Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Bill Number',
                'Customer',
                'Bill Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_invoice_received_amount = 0
            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','outbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    for invoice_id in payment.reconciled_bill_ids:
                        if invoice_id.invoice_date and start_date <= invoice_id.invoice_date <= end_date:
                            partials, _exchange_moves = invoice_id._get_reconciled_invoices_partials()
                            amount = sum(amount for partial, amount, line in partials if line.payment_id == payment)
                            total_invoice_received_amount += amount
                            data_line.append((payment.date, payment.name, invoice_id.name, payment.partner_id.name, invoice_id.amount_total, amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_invoice_received_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type in ("total-bill-due_amount", "total-bill-due-amount"):
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Bill Due Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Bill Date',
                'Bill Number',
                'Customer',
                'Salesman',
                'Bill Amount',
                'Bill Due',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_invoice_due_amount = 0
            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','>=',start_date),('invoice_date','<=',end_date),('state','in',['posted']),('move_type','=','in_invoice')])
                for invoice in all_invoices:
                    if invoice.amount_residual>0:
                        total_invoice_due_amount += invoice.amount_residual
                        data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total, invoice.amount_residual))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_invoice_due_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-due-paid-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Bill Due Payment Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Bill Number',
                'Customer',
                'Bill Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_due_collection_amount = 0
            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','outbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    # invoice_id = payment.reconciled_bill_ids
                    for invoice_id in payment.reconciled_bill_ids:
                        payment_amount = 0
                        payment_lines, _exchange_moves = invoice_id._get_reconciled_invoices_partials()
                        for line in payment_lines:
                            if line[2].payment_id.id == payment.id:
                                payment_amount += line[1]

                        if invoice_id and fields.Date.from_string(invoice_id.invoice_date) < start_date:
                            total_due_collection_amount += payment_amount
                            data_line.append((payment.date, payment.name, payment.memo, payment.partner_id.name, invoice_id.amount_total, payment_amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_due_collection_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "total-payment-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Payment Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Payment Date',
                'Payment Number',
                'Bill Number',
                'Customer',
                'Bill Amount',
                'Payment Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
                'currency',
            ]
            data_line = list()
            total_received_payment_amount = 0
            for company in company_list:
                all_received_payments = request.env['account.payment'].sudo().with_company(company).search([('company_id','=',company),('date','<=',end_date),('date','>=',start_date),('payment_type','=','outbound'),('state','in',['in_process', 'paid'])])
                for payment in all_received_payments:
                    invoice_id = payment.reconciled_bill_ids
                    total_received_payment_amount += payment.amount
                    data_line.append((payment.date, payment.name, payment.memo, payment.partner_id.name, sum(invoice_id.mapped('amount_total')), payment.amount))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","","",total_received_payment_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)

        
        if report_type == "total-bill-refund-amount":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Bill Refund Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Bill Date',
                'Bill Number',
                'Customer',
                'Salesman',
                'Bill Amount'
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency'
            ]
            data_line = list()
            total_bill_refund_amount = 0
            for company in company_list:
                all_invoices = request.env['account.move'].sudo().with_company(company).search([('company_id','=',company),('invoice_date','<=',end_date),('invoice_date','>=',start_date),('state','in',['posted']),('move_type','=','in_refund')])
                for invoice in all_invoices:
                    total_bill_refund_amount += invoice.amount_total
                    data_line.append((invoice.invoice_date, invoice.name, invoice.partner_id.name, invoice.invoice_user_id.name, invoice.amount_total))
            data['data_line'] = data_line
            data['footer'] = ["Total","","","",total_bill_refund_amount]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        ########################## Stock

        if report_type == "current-stock-value":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Current Stock Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Product',
                'Quantity',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'number',
                'currency',
            ]
            data_line = list()
            current_stock_value = 0
            for company in company_list:
                all_product_ids = request.env['product.product'].sudo().with_company(company).search([('company_id','in',[company,False]),('is_storable','=',True),('qty_available','!=',0)])
                for product_id in all_product_ids:
                    product_move_line_ids = request.env['stock.valuation.layer'].sudo().with_company(company).search([('company_id','=',company),('product_id','=',product_id.id)])
                    
                    value = 0
                    qty = 0
                    for move_line in product_move_line_ids:
                        qty = qty + move_line.quantity
                        value = value + move_line.value
                    current_stock_value += value
                    data_line.append((product_id.name, qty, '%.2f' % value))
            data['data_line'] = data_line
            data['footer'] = ["Total","", '%.2f' % current_stock_value]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "cost-of-good-sold":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Cost Of Good Sold Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Product',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'currency',
            ]
            data_line = list()
            cost_of_good_sold = 0
            for company in company_list:
                account_type = 'expense_direct_cost'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),['account_id','in',account_ids],('parent_state','=','posted'),['date','>=',start_date],['date','<=',end_date]])
                
                for item in all_filtered_journal_items:
                    cost_of_good_sold += (item.debit - item.credit)
                    data_line.append((item.product_id.name, (item.debit - item.credit)))
            
            data['data_line'] = data_line
            data['footer'] = ["Total",cost_of_good_sold]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
            
        ###################### Account Balance
        if report_type == "cash-in-hand":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Cash In Hand"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            for company in company_list:
                all_journals = request.env['account.journal'].sudo().with_company(company).search([('company_id','=',company),('type','=','cash')])
                for journal in all_journals:
                    cash_accounts = list()
                    cash_accounts.append(journal.default_account_id.id)
                    cash_accounts.extend(journal.inbound_payment_method_line_ids.payment_account_id.ids)
                    cash_accounts.extend(journal.outbound_payment_method_line_ids.payment_account_id.ids)
                    cash_in_hand = 0
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','in',cash_accounts),('move_id.state','=','posted'),['date','<',start_date]])
                    for item in all_filtered_journal_items: 
                        cash_in_hand += (item.debit - item.credit)
                    opening_balance = cash_in_hand
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','in',cash_accounts),('move_id.state','=','posted'),['date','>=',start_date],['date','<=',end_date]])
                    if opening_balance != 0 or len(all_filtered_journal_items)>0:
                        data_line.append(("",str("ACCOUNT - "+journal.default_account_id.code + " " + journal.default_account_id.name),"","",""))
                        data_line.append(("Opening Balance","","","",'%.2f' % opening_balance))
                    for item in all_filtered_journal_items:
                        cash_in_hand += (item.debit - item.credit)
                        data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, '%.2f' % (item.debit - item.credit)))
                    if opening_balance != 0 or len(all_filtered_journal_items)>0:
                        data_line.append(["Total","","","",'%.2f' % cash_in_hand])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_in_hand]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "cash-at-bank":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Cash At Bank"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            for company in company_list:
                all_journals = request.env['account.journal'].sudo().with_company(company).search([('company_id','=',company),('type','=','bank')])
                for journal in all_journals:
                    bank_accounts = list()
                    bank_accounts.append(journal.default_account_id.id)
                    bank_accounts.extend(journal.inbound_payment_method_line_ids.payment_account_id.ids)
                    bank_accounts.extend(journal.outbound_payment_method_line_ids.payment_account_id.ids)
                    cash_at_bank = 0
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','in',bank_accounts),('move_id.state','=','posted'),['date','<',start_date]])
                    for item in all_filtered_journal_items: 
                        cash_at_bank += (item.debit - item.credit)
                    opening_balance = cash_at_bank
                    # data_line.append(("",str("ACCOUNT - "+account.code + " " + account.name),"","",""))
                    # data_line.append(("Opening Balance","","","",opening_balance))
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','in',bank_accounts),('move_id.state','=','posted'),['date','>=',start_date],['date','<=',end_date]])
                    if opening_balance > 0 or len(all_filtered_journal_items)>0:
                        data_line.append(("",str("ACCOUNT - "+journal.default_account_id.code + " " + journal.default_account_id.name),"","",""))
                        data_line.append(("Opening Balance","","","",'%.2f' % opening_balance))
                    for item in all_filtered_journal_items:
                        cash_at_bank += (item.debit - item.credit)
                        data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, (item.debit - item.credit)))
                    if opening_balance > 0 or len(all_filtered_journal_items)>0:
                        data_line.append(["Total","","","",'%.2f' % cash_at_bank])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)

        if report_type == "revenue":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Revenue"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'currency',
            ]
            data_line = list()
            total_inc = 0
            total_cor = 0
            total_exp = 0
            gross_profit = 0
            net_profit = 0

            for company in company_list:
                ######## Account Income 
                account_type = 'income'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                ac_ids = account_ids
                account_type = 'income_other'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                ac_ids = ac_ids + account_ids
                all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),['account_id','in',ac_ids],['date','>=',start_date],['date','<=',end_date]])
                
                for item in all_filtered_journal_items:
                    if item.move_id.state == "posted":
                        total_inc += (item.credit - item.debit)
                
            for company in company_list:
                ######## Account Cost of Revenue
                account_type = 'expense_direct_cost'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),['account_id','in',account_ids],('parent_state','=','posted'),['date','>=',start_date],['date','<=',end_date]])
                
                for item in all_filtered_journal_items:
                    if item.move_id.state == "posted":
                        total_cor += (item.debit - item.credit)
                
            #Gross Profit
            gross_profit = (total_inc - total_cor)
            
            
            for company in company_list:
                ######## Account Expense
                account_type = 'expense'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                ac_ids = account_ids
                account_type = 'expense_depreciation'
                account_ids = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),['account_type','=',account_type]]).ids
                ac_ids = ac_ids + account_ids
                all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),['account_id','in',ac_ids],['date','>=',start_date],['date','<=',end_date]])
                
                for item in all_filtered_journal_items:
                    if item.move_id.state == "posted":
                        total_exp += (item.debit - item.credit)

            #Net Profit
            net_profit = (gross_profit - total_exp)
            
            data_line.append(('Total Income', '%.2f' % total_inc))
            data_line.append(('Total Cost of Good Sold', '%.2f' % total_cor))
            data_line.append(('Total Gross Profit', '%.2f' % gross_profit))
            data_line.append(('Total Expense', '%.2f' % total_exp))
            data_line.append(('Total Revenue', '%.2f' % net_profit))
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
            

        if report_type == "income":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Income Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            income = 0
            for company in company_list:
                all_bc_account = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),('account_type','in',["income", "income_other"])])
                for account in all_bc_account:
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','=',account.id),['date','>=',start_date],['date','<=',end_date]])
                    for item in all_filtered_journal_items:
                        if item.move_id.state == "posted":
                            income += (item.credit - item.debit)
                            data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, (item.credit - item.debit)))
            
            data_line.append(["Total","","","",'%.2f' % income])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
        
        if report_type == "expense":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Expense Report"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            income = 0
            for company in company_list:
                all_bc_account = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),('account_type','in',["expense", "expense_depreciation"])])
                for account in all_bc_account:
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','=',account.id),['date','>=',start_date],['date','<=',end_date]])
                    for item in all_filtered_journal_items:
                        if item.move_id.state == "posted":
                            income += (item.debit - item.credit)
                            data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, (item.debit - item.credit)))
            
            data_line.append(["Total","","","",'%.2f' % income])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)
    

        if report_type == "payable":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Outstanding Payable"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            payable = 0
            for company in company_list:
                all_payable_account = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),('account_type','in',["liability_payable"])])
                for account in all_payable_account:
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','=',account.id)])
                    for item in all_filtered_journal_items:
                        if item.move_id.state == "posted":
                            payable += (item.credit - item.debit)
                            data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, (item.credit - item.debit)))
            
            data_line.append(["Total","","","",'%.2f' % payable])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)

        if report_type == "receivable":
            data = {'footer': [], 'company': request.env['res.company'].browse(company_id)}
            data['user'] = request.env.user
            data['context_timestamp'] = lambda t: fields.Datetime.context_timestamp(request.env.user, t)
            data['report_header'] = "Outstanding Receivable"
            data['start_date'] = start_date
            data['end_date'] = end_date
            data['table_header'] = [
                'Date',
                'Number',
                'Customer',
                'Reference',
                'Value',
            ]
            data['col_type'] = [
                'text',
                'text',
                'text',
                'text',
                'currency',
            ]
            data_line = list()
            receivable = 0
            for company in company_list:
                all_receivable_account = request.env['account.account'].sudo().with_company(company).search([('company_ids','in',[company]),('account_type','in',["asset_receivable"])])
                for account in all_receivable_account:
                    all_filtered_journal_items = request.env['account.move.line'].sudo().with_company(company).search([('company_id','=',company),('account_id','=',account.id)])
                    for item in all_filtered_journal_items:
                        if item.move_id.state == "posted":
                            receivable += (item.debit - item.credit)
                            data_line.append((item.date, item.move_id.name, item.partner_id.name, item.ref, (item.debit - item.credit)))
            
            data_line.append(["Total","","","",'%.2f' % receivable])
            data['data_line'] = data_line
            # data['footer'] = ["Total","","","",cash_at_bank]
            return request.render('dsl_ssp_review_hms.ssp_review_report_document', data)

        raise NotFound()
