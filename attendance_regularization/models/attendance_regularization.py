# -*- coding: utf-8 -*-
#############################################################################
#    A part of Open HRMS Project <https://www.openhrms.com>
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AttendanceRegular(models.Model):
    """Model to record regularization attendance"""
    _name = 'attendance.regular'
    _rec_name = 'employee_id'
    _description = 'Attendance Regular'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    def _get_employee_id(self):
        """Get the ID of the currently logged-in employee"""
        employee_rec = self.env['hr.employee'].search([
            ('user_id', '=', self.env.uid)], limit=1)
        return employee_rec.id

    reg_category = fields.Many2one('reg.categories',
                                   string='Type',
                                   required=True,
                                   help='Choose the type of attendance '
                                        'regularization')
    location_id = fields.Many2one('reg.location',
                                  string='Location',
                                  required=True,
                                  help='Choose the location of attendance '
                                       'regularization')
    from_date = fields.Datetime(string='Check In', required=True,
                                help='Check In Date')
    to_date = fields.Datetime(string='Check Out', required=True,
                              help='Check Out Date')
    reg_reason = fields.Text(string='Reason', required=True,
                             help='Reason for the attendance regularization')
    employee_id = fields.Many2one('hr.employee', string="Employee",
                                  default=_get_employee_id, readonly=True,
                                  required=True, help='Employee')
    state_select = fields.Selection([('draft', 'Draft'),
                                     ('requested', 'Requested'),
                                     ('reject', 'Rejected'),
                                     ('approved', 'Approved')
                                     ], default='draft',
                                    copy=False,
                                    track_visibility='onchange',
                                    string='State', help='Status of record')
    is_supervisor = fields.Boolean(
        string='Is Supervisor',
        compute='_compute_is_supervisor',
    )

    @api.depends('employee_id', 'employee_id.parent_id', 'employee_id.parent_id.user_id')
    def _compute_is_supervisor(self):
        current_uid = self.env.uid
        for rec in self:
            supervisor_user = rec.employee_id.sudo().parent_id.user_id
            rec.is_supervisor = bool(supervisor_user and supervisor_user.id == current_uid)

    def action_submit_reg(self):
        """Change state to 'requested' upon submission"""
        self.ensure_one()
        self.sudo().write({
            'state_select': 'requested'
        })
        return

    def action_regular_approval(self):
        """Approve the attendance regularization (only by employee's Supervisor)"""
        for rec in self:
            supervisor_user = rec.employee_id.sudo().parent_id.user_id
            if not supervisor_user or supervisor_user.id != self.env.uid:
                raise UserError(_("Only the employee's Supervisor can approve this attendance request."))
            rec.write({
                'state_select': 'approved'
            })
            vals = {
                'check_in': rec.from_date,
                'check_out': rec.to_date,
                'employee_id': rec.employee_id.id,
                'regularization': True
            }
            self.env['hr.attendance'].sudo().create(vals)
        return

    def action_regular_rejection(self):
        """Reject the attendance regularization (only by employee's Supervisor)"""
        for rec in self:
            supervisor_user = rec.employee_id.sudo().parent_id.user_id
            if not supervisor_user or supervisor_user.id != self.env.uid:
                raise UserError(_("Only the employee's Supervisor can reject this attendance request."))
            rec.write({
                'state_select': 'reject'
            })
        return

    def action_reset_to_draft(self):
        """Reset the attendance regularization to draft if not approved"""
        for rec in self:
            if rec.state_select == 'approved':
                raise UserError(_("Approved attendance records cannot be reset to draft."))
            rec.write({
                'state_select': 'draft'
            })
        return

    def action_delete_reg(self):
        """Delete the attendance regularization record when in draft state"""
        for rec in self:
            if rec.state_select == 'approved':
                raise UserError(_("You cannot delete an approved attendance record."))
            if rec.state_select != 'draft':
                raise UserError(_("You can only delete records in Draft state. Please reset to Draft first."))
        self.unlink()
        if self.env.context.get('from_ess_dashboard'):
            return {'type': 'ir.actions.act_window_close'}
        return self.env['ir.actions.act_window']._for_xml_id(
            'attendance_regularization.attendance_regular_approve_action'
        )

    def unlink(self):
        """Allow deleting only when in draft state (and never when approved)"""
        for rec in self:
            if rec.state_select == 'approved':
                raise UserError(_("You cannot delete an approved attendance record."))
            if rec.state_select != 'draft':
                raise UserError(_("You can only delete records in Draft state. Please reset to Draft first."))
        return super().unlink()
