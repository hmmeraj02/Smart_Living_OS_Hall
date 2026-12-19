# -*- coding: utf-8 -*-
from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    supervisor_id = fields.Many2one(
        'hr.employee', string='Approver',
        help='Second-level approver for leave requests '
             '(used when Leave Type validation is "Supervisor + Approver")')

    leave_validation_level = fields.Selection([
        ('1_layer', '1 Layer (Supervisor Only)'),
        ('2_layer', '2 Layer (Supervisor + Approver)'),
        ('no_validation', 'No Validation (Auto-Approve)'),
    ], string='Leave Validation', default='1_layer', required=True,
       help='Validation levels required for this employee\'s leave requests.')
