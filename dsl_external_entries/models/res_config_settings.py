# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'
    
    
    ee_liquidity_account_id = fields.Many2one('account.account', string="Liquidity Account",)
    ee_payable_account_id = fields.Many2one('account.account', string="Payable Account", domain=[('account_type','in',['liability_payable'])])
    ee_expense_journal_id = fields.Many2one('account.journal', domain=[('type','in',['purchase'])],  string="Expense journal")
    ee_income_journal_id = fields.Many2one('account.journal', domain=[('type','in',['sale'])],  string="Income journal")
    ee_approval_layer = fields.Selection([('single','Single-Approver'),('double','Double-Approver'),('trio','Trio-Approver')], string="Approval Layer", default='single')
    ee_1st_approver = fields.Many2one('res.users', string="1st Approver")
    ee_2nd_approver = fields.Many2one('res.users', string="2nd Approver")
    ee_3rd_approver = fields.Many2one('res.users', string="3rd Approver")



class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'


    liquidity_account_id = fields.Many2one(related='company_id.ee_liquidity_account_id', readonly=False)
    payable_account_id = fields.Many2one(related='company_id.ee_payable_account_id', readonly=False)
    expense_journal_id = fields.Many2one(related='company_id.ee_expense_journal_id', readonly=False)
    income_journal_id = fields.Many2one(related='company_id.ee_income_journal_id', readonly=False)
    approval_layer = fields.Selection(related='company_id.ee_approval_layer', readonly=False)
    ee_1st_approver = fields.Many2one(related='company_id.ee_1st_approver', readonly=False)
    ee_2nd_approver = fields.Many2one(related='company_id.ee_2nd_approver', readonly=False)
    ee_3rd_approver = fields.Many2one(related='company_id.ee_3rd_approver', readonly=False)


