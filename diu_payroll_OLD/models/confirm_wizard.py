# -*- coding: utf-8 -*-

from odoo import models, fields, api


class ConfirmWizard(models.TransientModel):
    _name = 'diu_payroll.confirm_wizard'
    _description = 'Confirm Wizard'

    yes_no = fields.Char(default='Do you want to proceed?')

    def yes(self):
        active_id = self.env.context.get('active_id')
        if active_id:
            self.env['hr.payslip.run'].browse(active_id).salary_process()
        return {'type': 'ir.actions.act_window_close'}

    def no(self):
        return {'type': 'ir.actions.act_window_close'}
