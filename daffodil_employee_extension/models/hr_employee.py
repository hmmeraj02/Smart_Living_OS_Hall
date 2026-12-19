# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class HrEmployee(models.Model):
    _inherit = "hr.employee"
    _description = 'Employee'
    _rec_names_search = ['name', 'work_email', 'work_phone', 'employee_id', 'department_id', 'job_id']

    employee_id = fields.Char(string='Employee ID', copy=False, index=True)

    _sql_constraints = [
        ('employee_id_unique', 'unique(employee_id)', 'Employee ID already exists!')
    ]

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None):
        if not self.env.context.get('show_all_employees'):
            domain = list(domain) if domain else []
            domain.extend(['|', ('user_id', '=', False), ('user_id.share', '=', False)])
        return super()._search(domain, offset=offset, limit=limit, order=order)

    @api.depends('name', 'employee_id')
    def _compute_display_name(self):
        super()._compute_display_name()
        for record in self:
            rec_name = "(%s) %s" % (record.employee_id if record.employee_id else "-", record.name or "")
            record.display_name = rec_name

    def write(self, vals):
        res = super().write(vals)
        if 'employee_id' in vals:
            for employee in self:
                if employee.user_id and employee.user_id.partner_id:
                    employee.user_id.partner_id.sudo().write({'ref': vals['employee_id']})
        return res

    def action_assign_employee_id_to_partner(self):
        employees = self.search([('user_id', '!=', False), ('employee_id', '!=', False)])
        for employee in employees:
            if employee.user_id.partner_id:
                employee.user_id.partner_id.sudo().write({'ref': employee.employee_id})

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
