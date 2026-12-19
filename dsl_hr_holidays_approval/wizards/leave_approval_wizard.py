# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class LeaveApprovalWizard(models.TransientModel):
    _name = 'dsl.leave.approval.wizard'
    _description = 'Leave Approval Wizard'

    leave_id = fields.Many2one(
        'hr.leave', string='Leave Request', required=True,
        readonly=True)
    action_type = fields.Selection([
        ('approve', 'Approve'),
        ('refuse', 'Refuse'),
    ], string='Action', required=True, readonly=True)
    note = fields.Text(string='Comment / Reason')

    def action_confirm(self):
        """Execute approve or refuse based on action_type."""
        self.ensure_one()
        leave = self.leave_id

        if self.action_type == 'approve':
            if leave.state == 'confirm':
                target_state = 'validate1' if leave.validation_type == 'both' and leave.employee_id.sudo().supervisor_id.user_id else 'validate'
                leave._check_approval_update(target_state)
                leave.sudo().action_approve()
            elif leave.state == 'validate1':
                leave._check_approval_update('validate')
                leave.sudo().action_validate()
            else:
                raise UserError(_(
                    'This leave request cannot be approved '
                    'in its current state.'))

        elif self.action_type == 'refuse':
            if leave.state not in ('draft', 'confirm',
                                   'validate', 'validate1'):
                raise UserError(_(
                    'This leave request cannot be refused '
                    'in its current state.'))
            leave._check_approval_update('refuse')
            leave.sudo().action_refuse()

        # Post note in chatter if provided
        if self.note:
            action_label = (_('Approved')
                            if self.action_type == 'approve'
                            else _('Refused'))
            body = _('<strong>%s</strong> by %s<br/>Note: %s') % (
                action_label, self.env.user.name, self.note)
            self.leave_id.sudo().message_post(
                body=body, subtype_xmlid='mail.mt_comment')

        return {'type': 'ir.actions.act_window_close'}
