# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from datetime import datetime
from odoo.exceptions import UserError
from markupsafe import Markup


def convert_amount_to_text(num, currency):
    units = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine']
    teens = ['', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen',
             'Seventeen', 'Eighteen', 'Nineteen']
    tens = ['', 'Ten', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy',
            'Eighty', 'Ninety']
    thousands = ['', 'Thousand', 'Million', 'Billion', 'Trillion', 'Quadrillion',
                 'Quintillion', 'Sextillion', 'Septillion', 'Octillion',
                 'Nonillion', 'Decillion', 'Undecillion', 'Duodecillion',
                 'Tredecillion', 'Quattuordecillion', 'Sexdecillion',
                 'Septendecillion', 'Octodecillion', 'Novemdecillion',
                 'Vigintillion']
    words = []
    num = int(num)
    if num == 0:
        words.append('Zero')
    else:
        numStr = '%d' % num
        numStrLen = len(numStr)
        groups = int((numStrLen + 2) / 3)
        numStr = numStr.zfill(groups * 3)
        for i in range(0, groups * 3, 3):
            i = int(i)
            h, t, u = int(numStr[i]), int(numStr[i + 1]), int(numStr[i + 2])
            g = int(groups - (i / 3 + 1))
            if h >= 1:
                words.append(units[h])
                words.append('Hundred')
            if t > 1:
                words.append(tens[t])
                if u >= 1:
                    words.append(units[u])
            elif t == 1:
                if u >= 1:
                    words.append(teens[u])
                else:
                    words.append(tens[t])
            else:
                if u >= 1:
                    words.append(units[u])
            if (g >= 1) and ((h + t + u) > 0):
                words.append(thousands[g])
    text = ' '.join(words)
    return f"{text} {currency} Only."


class Expense_EntriesLine(models.Model):
    _name = 'expense.entries.line'
    _description = 'Expense Entries Line'

    employee_id = fields.Many2one('hr.employee', 'Employee Name')
    cost = fields.Float('Cost')
    expense_id = fields.Many2one('expense.entries', 'Expense Entry')


class MultiEntriesLine(models.Model):
    _name = 'multi.expense.entries.line'
    _description = 'Multi Expense Entries Line'

    account_id = fields.Many2one(
        'account.account',
        'Accounts',
        domain="[('account_type', 'in', ('expense', 'expense_depreciation', 'expense_direct_cost'))]"
    )
    cost = fields.Float('Cost')
    expense_id = fields.Many2one('expense.entries', 'Expense Entry')


class Expense_Entries(models.Model):
    _name = 'expense.entries'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
    _description = 'Expense Entries'

    memo = fields.Char('Memo')
    description = fields.Char('Description')
    entry_date = fields.Date('Date', required=True, default=fields.Date.context_today)
    expense_account = fields.Many2one('account.account', string='Expense A/C', required=True)
    payment_journal = fields.Many2one('account.journal', string='Payment Journal', required=True)
    cheque = fields.Char('Cheque No.')
    cheque_date = fields.Date('Cheque Date')
    bank = fields.Char('Bank Name')
    amount = fields.Float(string='Payment Amount', store=True, default=0.0)
    journal_id = fields.Many2one(
        'account.journal',
        string='Expense Journal',
        required=True,
        default=lambda self: self.get_default_journal_value()
    )
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    journal_entry_id = fields.Many2many('account.move', string='Journal Entries')
    employee_id = fields.Many2one('hr.employee', 'Employee')
    name = fields.Char('Number', default="Draft")
    is_payment_bank = fields.Boolean('Is Bank', compute='_compute_is_payment_bank', store=True)
    state = fields.Selection([
        ('new', 'New'),
        ('request', 'Requesting Approval'),
        ('2nd', 'Requesting 2nd Approval'),
        ('3rd', 'Requesting 3rd Approval'),
        ('approved', 'Approved'),
        ('done', 'Confirmed'),
    ], string='State', default='new', tracking=True, required=True, copy=False)

    have_employee_wise_expense = fields.Boolean("Add Employee wise Expense", default=False)
    line_ids = fields.One2many('expense.entries.line', 'expense_id', 'Expense Line')
    expense_line_ids = fields.One2many('multi.expense.entries.line', 'expense_id', 'Expense Line')
    add_multiple = fields.Boolean('Add Multiple')
    approval_layer = fields.Selection(
        [('single', 'Single-Approver'), ('double', 'Double-Approver'), ('trio', 'Trio-Approver')],
        string="Approval Layer",
        default=lambda self: self.company_id.ee_approval_layer
    )

    @api.depends('payment_journal')
    def _compute_is_payment_bank(self):
        for rec in self:
            rec.is_payment_bank = rec.payment_journal.type == 'bank' if rec.payment_journal else False

    @api.onchange('company_id')
    def onchange_company_id(self):
        if self.company_id:
            self.name = "Draft"
            self.approval_layer = self.company_id.ee_approval_layer
            self.journal_id = self.company_id.ee_expense_journal_id.id

    @api.onchange('payment_journal')
    def onchange_payment_journal(self):
        if self.payment_journal:
            self.is_payment_bank = self.payment_journal.type == 'bank'

    @api.onchange('line_ids')
    def onchange_line_ids(self):
        self.amount = sum(self.line_ids.mapped('cost'))

    @api.onchange('add_multiple')
    def onchange_add_multiple(self):
        if self.add_multiple:
            self.expense_line_ids = [(0, 0, {'account_id': self.expense_account.id, 'cost': self.amount})]

    @api.onchange('expense_line_ids')
    def onchange_expense_line_ids(self):
        self.amount = sum(self.expense_line_ids.mapped('cost'))

    def get_default_journal_value(self):
        return self.company_id.ee_expense_journal_id.id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == "Draft":
                vals['name'] = self.env['ir.sequence'].next_by_code('expense.entries') or 'Draft'
        records = super().create(vals_list)
        for res in records:
            if res.have_employee_wise_expense:
                res.amount = sum(res.line_ids.mapped('cost'))
            elif res.add_multiple:
                res.amount = sum(res.expense_line_ids.mapped('cost'))
        return records

    def action_re_draft(self):
        for rec in self:
            rec.state = 'new'

    def request_approval_expense_entries(self):
        self.state = 'request'
        self.send_mail_to_approver(self.company_id.ee_1st_approver)

    def approve_expense_entries(self):
        if self.state == 'request':
            if self.env.user.id != self.company_id.ee_1st_approver.id:
                raise UserError(_(
                    "You are not allowed to approve this expense for company %s. Please contact the Administrator or %s.",
                    self.company_id.name, self.company_id.ee_1st_approver.name
                ))
            if self.approval_layer == 'single':
                self.state = 'approved'
            else:
                self.state = "2nd"
                self.send_mail_to_approver(self.company_id.ee_2nd_approver)
        elif self.state == '2nd':
            if self.env.user.id != self.company_id.ee_2nd_approver.id:
                raise UserError(_(
                    "You are not allowed to approve this expense for company %s. Please contact the Administrator or %s.",
                    self.company_id.name, self.company_id.ee_1st_approver.name
                ))
            if self.approval_layer == 'double':
                self.state = 'approved'
            else:
                self.state = "3rd"
                self.send_mail_to_approver(self.company_id.ee_3rd_approver)
        elif self.state == '3rd':
            if self.env.user.id != self.company_id.ee_3rd_approver.id:
                raise UserError(_(
                    "You are not allowed to approve this expense for company %s. Please contact the Administrator or %s.",
                    self.company_id.name, self.company_id.ee_1st_approver.name
                ))
            self.state = 'approved'

    def validate_expense_entries(self):
        if not self.company_id.ee_payable_account_id:
            raise UserError(_("Please configure the 'Payable Account' for External Entries in the Accounting Settings for this company."))
        if not self.payment_journal.default_account_id:
            raise UserError(_("The selected payment journal '%s' does not have a default account configured.", self.payment_journal.name))
        if not self.add_multiple and not self.expense_account:
            raise UserError(_("Please select an Expense Account."))
        if self.add_multiple:
            for line in self.expense_line_ids:
                if not line.account_id:
                    raise UserError(_("Please select an Expense Account for all lines."))

        self.state = 'done'

        expense_lines = []
        if not (self.add_multiple and self.expense_line_ids):
            expense_lines.append((0, 0, {
                'name': 'Expense Account',
                'account_id': self.expense_account.id,
                'debit': self.amount,
                'credit': 0.0,
                'date_maturity': self.entry_date,
            }))
        else:
            for line in self.expense_line_ids:
                expense_lines.append((0, 0, {
                    'name': 'Expense Account',
                    'account_id': line.account_id.id,
                    'debit': line.cost,
                    'credit': 0.0,
                    'date_maturity': self.entry_date,
                }))

        expense_lines.append((0, 0, {
            'name': 'Payable Account',
            'account_id': self.company_id.ee_payable_account_id.id,
            'debit': 0.0,
            'credit': self.amount,
            'date_maturity': self.entry_date,
        }))

        expense_move_id = self.env['account.move'].create({
            'journal_id': self.journal_id.id,
            'date': self.entry_date,
            'company_id': self.company_id.id,
            'ref': self.name,
            'line_ids': expense_lines,
        })
        expense_move_id.action_post()

        payment_lines = [
            (0, 0, {
                'name': 'Payable Account',
                'account_id': self.company_id.ee_payable_account_id.id,
                'debit': self.amount,
                'credit': 0.0,
                'date_maturity': self.entry_date,
            }),
            (0, 0, {
                'name': 'Payment',
                'account_id': self.payment_journal.default_account_id.id,
                'debit': 0.0,
                'credit': self.amount,
                'date_maturity': self.entry_date,
            }),
        ]

        payment_move_id = self.env['account.move'].create({
            'journal_id': self.payment_journal.id,
            'date': self.entry_date,
            'company_id': self.company_id.id,
            'ref': self.name,
            'line_ids': payment_lines,
        })
        payment_move_id.action_post()

        self.journal_entry_id = [(4, expense_move_id.id), (4, payment_move_id.id)]

    def action_journal_entries(self):
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', self.journal_entry_id.ids)]
        }

    def send_mail_to_approver(self, approver):
        if not approver:
            raise UserError(_("The required approver is not configured for your company. Please check the Expense Configuration."))

        mention_html = Markup('<a href="#" data-oe-model="res.users" data-oe-id="%s">@%s</a>') % (approver.id, approver.name)
        body = Markup("""
            <div class="o_mail_notification">
                <p>Dear %(mention)s,</p>
                <p>A new expense entry <b>%(entry_name)s</b> requires your approval.</p>
            </div>
        """) % {
            'mention': mention_html,
            'entry_name': self.name,
        }

        self.message_post(
            body=body,
            subject='Expense Entry Approval Request',
            partner_ids=[approver.partner_id.id],
            message_type='comment',
            subtype_xmlid='mail.mt_comment'
        )

    def cancel_expense_entries(self):
        self.state = 'new'

    def reset_expense_entries(self):
        self.state = 'new'

    def unlink(self):
        for rec in self:
            if rec.state != 'new':
                raise UserError(_("You cannot delete a posted or approved expense entry."))
        return super(Expense_Entries, self).unlink()

    def amount_to_text(self, num, currency):
        return convert_amount_to_text(num, currency)


class MultiIncomeLine(models.Model):
    _name = 'multi.income.entries.line'
    _description = 'Multi Income Entries Line'

    account_id = fields.Many2one(
        'account.account',
        'Accounts',
        domain="[('account_type', 'in', ('income', 'income_other'))]"
    )
    amount = fields.Float('Amount')
    income_id = fields.Many2one('income.entries', 'Income Entry')


class IncomeEntries(models.Model):
    _name = 'income.entries'
    _description = 'Income Entries'

    memo = fields.Char('Memo')
    entry_date = fields.Date('Date', required=True, default=fields.Date.context_today)
    income_account = fields.Many2one('account.account', string='Income From', required=True)
    payment_journal = fields.Many2one(
        'account.journal',
        string='Payment Journal',
        required=True,
        domain=[('type', 'in', ('bank', 'cash'))]
    )
    amount = fields.Float(string='Income Amount', store=True, required=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    journal_entry_id = fields.Many2many('account.move', string='Journal Entries')
    name = fields.Char('Number')
    cheque = fields.Char('Cheque No.')
    cheque_date = fields.Date('Cheque Date')
    bank = fields.Char('Bank Name')
    is_payment_bank = fields.Boolean('Is Bank', compute='_compute_is_payment_bank', store=True)
    state = fields.Selection([
        ('new', 'New'),
        ('done', 'Confirmed'),
    ], string='State', default='new', required=True, copy=False)

    income_line_ids = fields.One2many('multi.income.entries.line', 'income_id', 'Income Line')
    add_multiple = fields.Boolean('Add Multiple')
    employee_id = fields.Many2one('hr.employee', 'Employee Name')

    @api.depends('payment_journal')
    def _compute_is_payment_bank(self):
        for rec in self:
            rec.is_payment_bank = rec.payment_journal.type == 'bank' if rec.payment_journal else False

    @api.onchange('payment_journal')
    def onchange_payment_journal(self):
        if self.payment_journal:
            self.is_payment_bank = self.payment_journal.type == 'bank'

    @api.onchange('add_multiple')
    def onchange_add_multiple(self):
        if self.add_multiple:
            self.income_line_ids = [(0, 0, {'account_id': self.income_account.id, 'amount': self.amount})]

    @api.onchange('income_line_ids')
    def onchange_income_line_ids(self):
        self.amount = sum(self.income_line_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['state'] = 'new'
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('income.entries')
        records = super().create(vals_list)
        for res in records:
            if res.add_multiple:
                res.amount = sum(res.income_line_ids.mapped('amount'))
        return records

    def get_user(self):
        return self.env.user.name

    def validate_income_entries(self):
        if not self.payment_journal.default_account_id:
            raise UserError(_("The selected payment journal '%s' does not have a default account configured.", self.payment_journal.name))
        if not self.add_multiple and not self.income_account:
            raise UserError(_("Please select an Income Account."))
        if self.add_multiple:
            for line in self.income_line_ids:
                if not line.account_id:
                    raise UserError(_("Please select an Income Account for all lines."))

        self.state = 'done'

        income_lines = [
            (0, 0, {
                'name': 'Income',
                'account_id': self.payment_journal.default_account_id.id,
                'debit': self.amount,
                'credit': 0.0,
                'date_maturity': self.entry_date,
            })
        ]

        if not (self.add_multiple and self.income_line_ids):
            income_lines.append((0, 0, {
                'name': 'Income',
                'account_id': self.income_account.id,
                'debit': 0.0,
                'credit': self.amount,
                'date_maturity': self.entry_date,
            }))
        else:
            for line in self.income_line_ids:
                income_lines.append((0, 0, {
                    'name': 'Income',
                    'account_id': line.account_id.id,
                    'debit': 0.0,
                    'credit': line.amount,
                    'date_maturity': self.entry_date,
                }))

        account_move_id = self.env['account.move'].create({
            'journal_id': self.payment_journal.id,
            'date': self.entry_date,
            'company_id': self.company_id.id,
            'ref': self.name,
            'line_ids': income_lines,
        })
        account_move_id.action_post()

        self.journal_entry_id = [(4, account_move_id.id)]

    def action_journal_entries(self):
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', self.journal_entry_id.ids)]
        }

    def amount_to_text(self, num, currency):
        return convert_amount_to_text(num, currency)


class Internal_Transfer(models.Model):
    _name = 'internal.transfer'
    _description = 'Internal Transfer'

    memo = fields.Char('Memo')
    entry_date = fields.Date('Date', required=True, default=fields.Date.context_today)
    expense_journal = fields.Many2one(
        'account.journal',
        string='Transfer From',
        required=True,
        domain=[('type', 'in', ('bank', 'cash'))]
    )
    payment_journal = fields.Many2one(
        'account.journal',
        string='Transfer To',
        required=True,
        domain=[('type', 'in', ('bank', 'cash'))]
    )
    amount = fields.Float(string='Transfer Amount', store=True, required=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    journal_entry_id = fields.Many2many('account.move', string='Journal Entries')
    name = fields.Char('Number')
    cheque = fields.Char('Cheque No.')
    cheque_date = fields.Date('Cheque Date')
    account_type = fields.Selection([('bank', 'Bank'), ('cash', 'Cash')], string='Type', compute='_compute_account_type', store=True)

    state = fields.Selection([
        ('create', 'Create'),
        ('new', 'New'),
        ('done', 'Confirmed'),
    ], string='State', default='create', required=True, copy=False)

    @api.depends('expense_journal')
    def _compute_account_type(self):
        for rec in self:
            rec.account_type = rec.expense_journal.type if rec.expense_journal else False

    @api.onchange('expense_journal')
    def onchange_expense_journal(self):
        if self.expense_journal:
            self.account_type = self.expense_journal.type

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['state'] = 'new'
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('internal.transfer')
        return super(Internal_Transfer, self).create(vals_list)

    def validate_expense_entries(self):
        if not self.company_id.ee_liquidity_account_id:
            raise UserError(_("Please configure the 'Liquidity Account' for External Entries in the Accounting Settings for this company."))
        if not self.expense_journal.default_account_id:
            raise UserError(_("The selected expense journal '%s' does not have a default account configured.", self.expense_journal.name))
        if not self.payment_journal.default_account_id:
            raise UserError(_("The selected payment journal '%s' does not have a default account configured.", self.payment_journal.name))

        self.state = 'done'
        liquidity_account = self.company_id.ee_liquidity_account_id.id

        from_lines = [
            (0, 0, {
                'name': 'Transfer From',
                'account_id': liquidity_account,
                'debit': self.amount,
                'credit': 0.0,
                'date_maturity': self.entry_date,
            }),
            (0, 0, {
                'name': 'Internal Account',
                'account_id': self.expense_journal.default_account_id.id,
                'debit': 0.0,
                'credit': self.amount,
                'date_maturity': self.entry_date,
            }),
        ]

        from_move_id = self.env['account.move'].create({
            'journal_id': self.expense_journal.id,
            'date': self.entry_date,
            'company_id': self.company_id.id,
            'ref': self.name,
            'line_ids': from_lines,
        })
        from_move_id.action_post()

        to_lines = [
            (0, 0, {
                'name': 'Transfer To',
                'account_id': self.payment_journal.default_account_id.id,
                'debit': self.amount,
                'credit': 0.0,
                'date_maturity': self.entry_date,
            }),
            (0, 0, {
                'name': 'Internal Account',
                'account_id': liquidity_account,
                'debit': 0.0,
                'credit': self.amount,
                'date_maturity': self.entry_date,
            }),
        ]

        to_move_id = self.env['account.move'].create({
            'journal_id': self.payment_journal.id,
            'date': self.entry_date,
            'company_id': self.company_id.id,
            'ref': self.name,
            'line_ids': to_lines,
        })
        to_move_id.action_post()

        self.journal_entry_id = [(4, to_move_id.id), (4, from_move_id.id)]

    def action_journal_entries(self):
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', self.journal_entry_id.ids)]
        }

    def amount_to_text(self, num, currency):
        return convert_amount_to_text(num, currency)