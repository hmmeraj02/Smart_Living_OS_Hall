# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

import logging
_logger = logging.getLogger(__name__)


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    validation_type = fields.Selection([
        ('no_validation', 'No Validation'),
        ('hr', 'Time Off Officer'),
        ('manager', 'Supervisor Only'),
        ('both', 'Supervisor + Approver'),
    ], string='Validation Type', compute='_compute_validation_type', store=True, readonly=False, precompute=True, related=False)

    request_date_from_period = fields.Selection([
        ('am', '1st Half'),
        ('pm', '2nd Half'),
    ], string="Date Period", default='am')

    doc_count = fields.Integer(string='Documents Count', compute='_compute_doc_count')
    enable_sick_leave_doc = fields.Boolean(
        related='holiday_status_id.enable_sick_leave_doc',
        string='Enable Sick Leave Document Upload',
        readonly=True
    )
    is_sick_leave_doc_required = fields.Boolean(
        string='Sick Leave Doc Required',
        compute='_compute_is_sick_leave_doc_required'
    )

    @api.depends('holiday_status_id', 'holiday_status_id.enable_sick_leave_doc', 'holiday_status_id.min_sick_leave_days', 'number_of_days')
    def _compute_is_sick_leave_doc_required(self):
        for leave in self:
            if leave.holiday_status_id and leave.holiday_status_id.enable_sick_leave_doc:
                min_days = leave.holiday_status_id.min_sick_leave_days or 0.0
                days = leave.number_of_days or 0.0
                leave.is_sick_leave_doc_required = (days >= min_days)
            else:
                leave.is_sick_leave_doc_required = False

    def _compute_doc_count(self):
        for leave in self:
            attachments = leave.supported_attachment_ids | leave.attachment_ids
            if not attachments and leave.id:
                attachments = self.env['ir.attachment'].sudo().search([
                    ('res_model', '=', 'hr.leave'),
                    ('res_id', '=', leave.id)
                ])
            leave.doc_count = len(attachments)

    def action_view_documents(self):
        self.ensure_one()
        attachments = self.supported_attachment_ids | self.attachment_ids
        if not attachments and self.id:
            attachments = self.env['ir.attachment'].sudo().search([
                ('res_model', '=', 'hr.leave'),
                ('res_id', '=', self.id)
            ])
        return {
            'type': 'ir.actions.client',
            'tag': 'dsl_hr_holidays_document_preview',
            'params': {
                'files': [{
                    'id': att.id,
                    'name': att.name,
                    'mimetype': att.mimetype,
                } for att in attachments],
            },
        }

    @api.constrains('holiday_status_id', 'number_of_days', 'supported_attachment_ids', 'attachment_ids', 'state')
    def _check_sick_leave_attachment(self):
        if self.env.context.get('skip_sick_leave_doc_check'):
            return
        for leave in self:
            if leave.state not in ['draft', 'cancel', 'refuse']:
                leave_type = leave.holiday_status_id
                if leave_type and leave_type.enable_sick_leave_doc:
                    min_days = leave_type.min_sick_leave_days or 0.0
                    days = leave.number_of_days or 0.0
                    if days >= min_days:
                        attachments = leave.supported_attachment_ids | leave.attachment_ids
                        if not attachments and leave.id:
                            attachments = self.env['ir.attachment'].sudo().search([
                                ('res_model', '=', 'hr.leave'),
                                ('res_id', '=', leave.id)
                            ])
                        if not attachments:
                            raise ValidationError(_(
                                "Medical Document / Attachment is required for '%s' when leave duration is %.2f day(s) or more. Please upload required document before submitting."
                            ) % (leave_type.name, min_days))

    @api.depends('employee_id.leave_validation_level')
    def _compute_validation_type(self):
        for holiday in self:
            if holiday.employee_id and holiday.employee_id.leave_validation_level:
                level = holiday.employee_id.leave_validation_level
                if level == '2_layer':
                    holiday.validation_type = 'both'
                elif level == '1_layer':
                    holiday.validation_type = 'manager'
                else:
                    holiday.validation_type = 'no_validation'
            else:
                holiday.validation_type = 'manager'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            emp_id = vals.get('employee_id')
            if not emp_id:
                emp_id = self.env.user.employee_id.id
            if emp_id:
                emp = self.env['hr.employee'].browse(emp_id)
                level = emp.leave_validation_level or '1_layer'
                if level == '2_layer':
                    vals['validation_type'] = 'both'
                elif level == '1_layer':
                    vals['validation_type'] = 'manager'
                else:
                    vals['validation_type'] = 'no_validation'

        # Bypass the sick leave document check during the low-level database insertion
        # so that non-stored inversed fields (like supported_attachment_ids) can be processed first.
        records = super(HrLeave, self.with_context(skip_sick_leave_doc_check=True)).create(vals_list)

        # Ensure any uploaded attachments passed in vals are properly linked to the new records
        for record, vals in zip(records, vals_list):
            att_commands = vals.get('supported_attachment_ids') or vals.get('attachment_ids')
            if att_commands:
                att_ids = []
                for cmd in att_commands:
                    if isinstance(cmd, (list, tuple)):
                        if cmd[0] == 6 and len(cmd) > 2 and cmd[2]:
                            att_ids.extend(cmd[2])
                        elif cmd[0] == 4 and len(cmd) > 1 and cmd[1]:
                            att_ids.append(cmd[1])
                if att_ids:
                    attachments = self.env['ir.attachment'].sudo().browse(att_ids).filtered(
                        lambda a: not a.res_id or a.res_id == record.id
                    )
                    if attachments:
                        attachments.write({'res_model': 'hr.leave', 'res_id': record.id})

        # Validate medical document requirement now that records and attachments are linked
        records._check_sick_leave_attachment()

        for record in records:
            level = record.employee_id.leave_validation_level or '1_layer'
            target_val = 'both' if level == '2_layer' else ('manager' if level == '1_layer' else 'no_validation')

            if record.validation_type != target_val:
                record.sudo().write({'validation_type': target_val})

            if level in ('1_layer', '2_layer'):
                if record.state != 'confirm':
                    # Prevent auto-validation by base Odoo create() if leave type had no_validation
                    record.sudo().write({'state': 'confirm'})
                record.sudo().activity_update()
            elif level == 'no_validation':
                if record.state == 'confirm':
                    record.sudo().action_validate()

        return records

    @api.constrains('employee_id', 'state')
    def _check_approvers_configured(self):
        """Prevent leave application if supervisor/approver profiles or user accounts are missing."""
        for holiday in self:
            if holiday.state == 'confirm' and holiday.employee_id:
                level = holiday.employee_id.leave_validation_level
                employee = holiday.employee_id

                employee_sudo = employee.sudo()
                # Check for 1_layer & 2_layer
                if level in ['1_layer', '2_layer']:
                    if not employee_sudo.parent_id:
                        raise ValidationError(_(
                            "You cannot apply for this leave because your Supervisor is not configured on your employee profile. Please contact HR."
                        ))
                    if not employee_sudo.parent_id.user_id:
                        raise ValidationError(_(
                            "You cannot apply for this leave because your Supervisor (%s) does not have a linked user account. Please contact HR."
                        ) % employee_sudo.parent_id.name)

                # Check for 2_layer
                if level == '2_layer':
                    if not employee_sudo.supervisor_id:
                        raise ValidationError(_(
                            "You cannot apply for this leave because your Approver is not configured on your employee profile. Please contact HR."
                        ))
                    if not employee_sudo.supervisor_id.user_id:
                        raise ValidationError(_(
                            "You cannot apply for this leave because your Approver (%s) does not have a linked user account. Please contact HR."
                        ) % employee_sudo.supervisor_id.name)

    # ------------------------------------------------------------------
    # Wizard openers
    # ------------------------------------------------------------------

    def open_approval_wizard(self):
        """Open wizard for first-level approval (Supervisor approves 'confirm' state)."""
        self.ensure_one()
        target_state = 'validate1' if self.validation_type == 'both' and self.employee_id.sudo().supervisor_id.user_id else 'validate'
        self._check_approval_update(target_state)
        return {
            'name': _('Approve Leave'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.leave.approval.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_leave_id': self.id,
                'default_action_type': 'approve',
            },
        }

    def open_validation_wizard(self):
        """Open wizard for second-level approval (Approver approves 'validate1' state)."""
        self.ensure_one()
        self._check_approval_update('validate')
        return {
            'name': _('Validate Leave'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.leave.approval.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_leave_id': self.id,
                'default_action_type': 'approve',
            },
        }

    def open_refuse_wizard(self):
        """Open wizard for refusing a leave request."""
        self.ensure_one()
        self._check_approval_update('refuse')
        return {
            'name': _('Refuse Leave'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.leave.approval.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_leave_id': self.id,
                'default_action_type': 'refuse',
            },
        }

    # ------------------------------------------------------------------
    # Override: action_approve
    # ------------------------------------------------------------------

    def action_approve(self, check_state=True):
        """Override to handle Supervisor fallback for 'both' validation.

        Base Odoo flow:
          - validation_type == 'both':  confirm -> validate1
          - validation_type != 'both':  confirm -> action_validate()

        Our addition:
          - If validation_type == 'both' AND no supervisor is set,
            skip validate1 and go directly to validate.
        """
        if check_state and any(holiday.state != 'confirm' for holiday in self):
            raise UserError(_(
                'Time off request must be confirmed ("To Approve") '
                'in order to approve it.'))

        current_employee = self.env.user.employee_id

        # Separate 'both' type leaves
        both_leaves = self.filtered(lambda hol: hol.validation_type == 'both')
        other_leaves = self - both_leaves

        # For 'both' type: check if supervisor/approver exists
        both_with_supervisor = both_leaves.filtered(
            lambda hol: hol.employee_id.sudo().supervisor_id and hol.employee_id.sudo().supervisor_id.user_id)
        both_without_supervisor = both_leaves - both_with_supervisor

        # Standard 'both' flow -> validate1 (Approver will validate next)
        if both_with_supervisor:
            both_with_supervisor.write({
                'state': 'validate1',
                'first_approver_id': current_employee.id,
            })

        # No supervisor/approver configured -> skip validate1, go directly to validate
        if both_without_supervisor:
            both_without_supervisor.write({
                'first_approver_id': current_employee.id,
            })
            both_without_supervisor.action_validate(check_state=check_state)

        # Post approval message to employee
        for holiday in (both_with_supervisor | both_without_supervisor):
            if holiday.employee_id.user_id:
                holiday.message_post(
                    body=_('Your %s planned on %s has been accepted') % (
                        holiday.holiday_status_id.display_name,
                        holiday.date_from),
                    partner_ids=holiday.employee_id.user_id.partner_id.ids)

        # Non-'both' type: standard Odoo flow -> action_validate
        for holiday in other_leaves:
            if holiday.employee_id.user_id:
                holiday.message_post(
                    body=_('Your %s planned on %s has been accepted') % (
                        holiday.holiday_status_id.display_name,
                        holiday.date_from),
                    partner_ids=holiday.employee_id.user_id.partner_id.ids)
        if other_leaves:
            other_leaves.action_validate(check_state=check_state)

        if not self.env.context.get('leave_fast_create'):
            self.activity_update()
        return True

    # ------------------------------------------------------------------
    # Override: action_validate
    # ------------------------------------------------------------------

    def action_validate(self, check_state=True):
        """Override to ensure clean integration with base Odoo 18 validation."""
        return super(HrLeave, self).action_validate(check_state=check_state)

    def write(self, values):
        """Override to prevent restrictions when an employee modifies their own leave request in draft or confirm state."""
        if not self.env.is_superuser() and not self.env.user.has_group('hr_holidays.group_hr_holidays_manager'):
            if all(hol.employee_id.user_id == self.env.user for hol in self) and all(hol.state in ('draft', 'confirm') for hol in self):
                return super(HrLeave, self.sudo()).write(values)

        return super(HrLeave, self).write(values)

    # ------------------------------------------------------------------
    # Override: _check_approval_update
    # ------------------------------------------------------------------

    def _check_approval_update(self, state):
        """Extend to allow supervisor / approver to approve leaves and prevent self-approval."""
        if self.env.is_superuser():
            return

        current_employee = self.env.user.employee_id
        is_manager = self.env.user.has_group('hr_holidays.group_hr_holidays_manager')

        for holiday in self:
            val_type = holiday.validation_type
            level = holiday.employee_id.leave_validation_level or '1_layer'
            is_own_leave = (holiday.employee_id == current_employee) or (holiday.employee_id and holiday.employee_id.user_id == self.env.user)

            if state != 'confirm':
                if state == 'draft':
                    if not is_manager:
                        if holiday.state == 'refuse':
                            raise UserError(_('Only a Time Off Manager can reset a refused leave.'))
                        if holiday.date_from and holiday.date_from.date() <= fields.Date.today():
                            raise UserError(_('Only a Time Off Manager can reset a started leave.'))
                        if holiday.employee_id != current_employee:
                            raise UserError(_('Only a Time Off Manager can reset other people leaves.'))
                else:
                    if (val_type == 'no_validation' or level == 'no_validation') and is_own_leave:
                        continue

                    # STRICT: Nobody (including Time Off Managers) can approve or validate their own leave if validation is required!
                    if is_own_leave and level in ('1_layer', '2_layer'):
                        raise UserError(_('You cannot approve or validate your own leave request. It must be approved by your configured Supervisor/Approver.'))

                    # First approval (confirm -> validate1 or validate)
                    if ((state == 'validate1' and val_type == 'both') or (state == 'validate' and val_type == 'manager')) and holiday.employee_id:
                        if (not is_manager
                                and self.env.user != holiday.employee_id.leave_manager_id
                                and self.env.user != holiday.employee_id.sudo().parent_id.user_id):
                            raise UserError(_(
                                'You must be either %s\'s supervisor or Leave manager to approve this leave'
                            ) % holiday.employee_id.name)

                    # Second approval (validate1 -> validate) for 'both' type
                    if (state == 'validate' and val_type == 'both' and holiday.employee_id):
                        if (not is_manager
                                and self.env.user != holiday.employee_id.sudo().supervisor_id.user_id
                                and self.env.user != holiday.employee_id.leave_manager_id):
                            raise UserError(_(
                                'You must be either %s\'s approver or Leave manager to approve this leave'
                            ) % holiday.employee_id.name)

    # ------------------------------------------------------------------
    # Override: _get_responsible_for_approval
    # ------------------------------------------------------------------

    def _get_responsible_for_approval(self):
        """Return the user(s) responsible for the next approval step.

        Used by activity_update() to assign the activity to the correct person.
        """
        self.ensure_one()
        responsible = self.env['res.users']

        if self.validation_type == 'manager' or (self.validation_type == 'both' and self.state == 'confirm'):
            # First approval: Supervisor / Leave Manager
            if self.employee_id.sudo().parent_id.user_id:
                responsible = self.employee_id.sudo().parent_id.user_id
            elif self.employee_id.sudo().leave_manager_id:
                responsible = self.employee_id.sudo().leave_manager_id

        elif self.validation_type == 'both' and self.state == 'validate1':
            # Second approval: Approver
            if self.employee_id.sudo().supervisor_id.user_id:
                responsible = self.employee_id.sudo().supervisor_id.user_id
            elif self.holiday_status_id.responsible_ids:
                responsible = self.holiday_status_id.responsible_ids

        elif self.validation_type == 'hr':
            if self.holiday_status_id.responsible_ids:
                responsible = self.holiday_status_id.responsible_ids

        return responsible
