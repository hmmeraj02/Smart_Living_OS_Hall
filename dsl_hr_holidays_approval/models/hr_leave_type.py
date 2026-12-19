# -*- coding: utf-8 -*-
from odoo import fields, models


class HrLeaveType(models.Model):
    _inherit = 'hr.leave.type'

    # Re-define selection with updated labels for 'manager' and 'both'
    # Values remain identical to base Odoo, only human-readable labels change
    leave_validation_type = fields.Selection([
        ('no_validation', 'No Validation'),
        ('hr', 'Time Off Officer'),
        ('manager', 'Recommender Only'),
        ('both', 'Recommender + Supervisor'),
    ], default='no_validation', string='Approval')

    enable_sick_leave_doc = fields.Boolean(
        string='Enable Sick Leave Document Upload',
        default=False,
        help="If enabled, employees must upload medical documents when applying for this leave type."
    )
    min_sick_leave_days = fields.Float(
        string='Minimum Leave Days for Document Upload',
        default=1.0,
        help="Minimum number of leave days required before medical document upload becomes mandatory."
    )
