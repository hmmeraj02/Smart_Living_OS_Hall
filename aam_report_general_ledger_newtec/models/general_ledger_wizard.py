from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError


class AAMReportGeneralLedgerWizard(models.TransientModel):
    _name = 'aam.report.general.ledger.wizard'

    from_date = fields.Date('Start Date')
    to_date = fields.Date('End Date')
    
    report_type = fields.Selection([('normal','Normal'),('group','Group'),('category','Category')], string="Report Type", default='normal')
    account_ids = fields.Many2many('account.account', string="Accounts")
    categ_ids = fields.Many2many('account.account.type', string="Account Types")
    group_ids = fields.Many2many('account.group', string="Account Groups")
    report_style = fields.Selection([('detail','Details'),('summary','Summary')], string="Reporting Style", default='detail')    
    
    entry_post_status = fields.Selection([('posted','Posted Entries'),('all','All Entries')], string="Entry Type", default='posted')
    partner_id = fields.Many2one('res.partner', string="Partner")

    def data_creation(self, all_account,layer, journal_domain):
        for account_id in all_account:
            domain = journal_domain + [('account_id','=',account_id.id)]
            all_account_move = self.env['account.move.line'].search(domain)
            total_debit = 0
            total_credit = 0
            for line in all_account_move:
                line_values= {
                    'account_name': "["+line.account_id.code+"] "+line.account_id.name,
                    'date': line.date,
                    'journal': line.journal_id.name,
                    'move': line.move_id.name,
                    'partner': line.partner_id.name,
                    'ref': line.move_id.ref or line.name,
                    'layer': layer+1,
                    'balance': line.debit - line.credit,
                    'debit': line.debit,
                    'credit': line.credit,
                    'report_type': self.report_type,
                    'report_style': self.report_style,
                    'from_date': self.from_date,
                    'to_date': self.to_date,
                    'line_type': 'line',
                    'partner_id': self.partner_id.id,
                }
                
                total_debit += line.debit
                total_credit += line.credit

                if self.report_style == 'detail':
                    self.env['aam.report.general.ledger'].create(line_values)
            if all_account_move: 
                self.env['aam.report.general.ledger'].create({
                    'account_name': "["+account_id.code+"] "+account_id.name,
                    'layer': layer,
                    'balance': total_debit - total_credit,
                    'debit': total_debit,
                    'credit': total_credit,
                    'report_type': self.report_type,
                    'report_style': self.report_style,
                    'from_date': self.from_date,
                    'to_date': self.to_date,
                    'line_type': 'account',
                    'partner_id': self.partner_id.id,
                })

            layer += 2            
        return layer


    def print_report(self):
        self.env.cr.execute(""" TRUNCATE TABLE aam_report_general_ledger; """)
        company_id = self.env.company
        journal_domain = [('company_id','=',company_id.id)]
        if self.from_date:
            journal_domain.append(('date','>=',self.from_date))
        if self.to_date:
            journal_domain.append(('date','<=',self.to_date))
        if self.entry_post_status=='posted':
            journal_domain.append(('move_id.state','=','posted'))
        if self.entry_post_status=='all':
            journal_domain.append(('move_id.state','in',['posted','draft']))
        if self.partner_id:
            journal_domain.append(('partner_id','=',self.partner_id.id))
        
        if self.report_type == 'normal':
            all_account = self.account_ids
            if not self.account_ids:
                all_account = self.env['account.move.line'].search([('company_id', '=', company_id.id)]).mapped(
                    'account_id')
            self.data_creation(all_account,1, journal_domain)
        elif self.report_type == 'group':
            group_ids = self.group_ids
            if not self.group_ids:
                group_ids = self.env['account.group'].search([])
            layer = 1
            for group in group_ids:
                all_account = self.env['account.account'].search([('company_id','=',company_id.id),('group_id','=',group.id)])
                layer = self.data_creation(all_account, layer, journal_domain)
                layer += 1 
        elif self.report_type == 'category':
            layer = 1
            categ_ids = self.categ_ids
            if not self.categ_ids:
                categ_ids = self.env['account.account.type'].search([])
            for categ in categ_ids:
                all_account = self.env['account.move.line'].search([
                    ('company_id', '=', company_id.id),
                    ('account_id.user_type_id', '=', categ.id)
                ]).mapped('account_id')

                layer = self.data_creation(all_account, layer, journal_domain)
                layer += 1

        # docids = self.env['aam.report.general.ledger'].search(
        #     [('date', '>=', self.from_date), ('date', '<=', self.to_date)]
        # ) if self.from_date and self.to_date else self.env['aam.report.general.ledger'].search([])
        docids = self.env['aam.report.general.ledger'].search([], order='layer asc,id asc')if self.from_date and self.to_date else self.env['aam.report.general.ledger'].search([])

        if docids:
            return self.env.ref('aam_report_general_ledger_newtec.aam_report_general_ledger_newtec').report_action(
                docids)
        else:
            raise UserError("No Record Found")
