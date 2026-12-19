# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslSmartBillingFeeGenerateWizard(models.TransientModel):
    _name = "dsl.smart.billing.fee.generate.wizard"
    _description = "Generate Smart Billing Fees"

    fee_structure_id = fields.Many2one('dsl.hall.fee.structure', string="Fee Structure", required=True)
    sl_id = fields.Many2one('dsl.sl', string="Hall", related="fee_structure_id.sl_id")
    semester_type_id = fields.Many2one('dsl.semester.type', string="Semester Type", related="fee_structure_id.semester_type_id")
    semester_id = fields.Many2one('dsl.semester', string="Semester", related="fee_structure_id.semester_id")
    semester_year = fields.Char(string="Semester Year", related="fee_structure_id.semester_year")
    invoice_date = fields.Date(string="Invoice Date", related="fee_structure_id.invoice_date")
    due_date = fields.Date(string="Payment Deadline", related="fee_structure_id.due_date")
    batch_size = fields.Integer(string="Batch Size", default=50, required=True)
    cron_interval_hours = fields.Integer(string="Cron Interval (Hours)", default=1, required=True)
    level_id = fields.Many2one('dsl.level', string="Level", domain="[('sl_id', '=', sl_id)]")
    remarks = fields.Text(string="Remarks", help="Reason or note for this fee generation batch.")

    @api.onchange('fee_structure_id')
    def _onchange_fee_structure_id(self):
        if self.fee_structure_id:
            if self.fee_structure_id.batch_size:
                self.batch_size = self.fee_structure_id.batch_size
            if self.fee_structure_id.cron_interval_hours:
                self.cron_interval_hours = self.fee_structure_id.cron_interval_hours

    def action_generate_fees(self):
        self.ensure_one()
        structure = self.fee_structure_id
        if not structure:
            raise UserError(_("Please select a Fee Structure."))
        if not self.sl_id:
            raise UserError(_("The selected Fee Structure does not have a Hall assigned."))
        if not self.semester_id or not self.semester_year:
            raise UserError(_("The selected Fee Structure must have Semester and Semester Year defined."))

        # 1. First search in dsl.smart.billing.fee by semester year, semester, hall and level (optional)
        fee_search_domain = [
            ('sl_id', '=', self.sl_id.id),
            ('semester_id', '=', self.semester_id.id),
            ('semester_year', '=', self.semester_year),
        ]
        if self.level_id:
            fee_search_domain.append(('level_id', '=', self.level_id.id))
        else:
            fee_search_domain.append(('level_id', '=', False))

        existing_fee = self.env['dsl.smart.billing.fee'].search(fee_search_domain, limit=1)
        if existing_fee:
            level_str = f", Level: {self.level_id.name}" if self.level_id else ""
            raise UserError(_("Fees have already been generated for Hall: %(hall)s, Semester: %(sem)s %(year)s%(level)s.") % {
                'hall': self.sl_id.name,
                'sem': self.semester_id.name,
                'year': self.semester_year,
                'level': level_str,
            })

        # 2. Search in dsl.sl.allocation.request model by hall and level (optional)
        alloc_domain = [
            ('sl_id', '=', self.sl_id.id),
            ('state', '=', 'provost_approved'),
            ('is_hold', '=', False),  # held students are skipped (renew + invoice)
        ]
        if self.level_id:
            alloc_domain.append(('level_id', '=', self.level_id.id))

        allocations = self.env['dsl.sl.allocation.request'].search(alloc_domain)
        if not allocations:
            level_msg = f" and Level: {self.level_id.name}" if self.level_id else ""
            raise UserError(_("No approved allocations found for Hall: %(hall)s%(level)s.") % {
                'hall': self.sl_id.name,
                'level': level_msg,
            })

        # 3. Filter allocations:
        # If allocation's semester year, semester and semester type matches wizard, do not create invoice and renew.
        seen_students = set()
        eligible_allocations = []

        for alloc in allocations:
            student = alloc.student_id
            if student.id in seen_students:
                continue

            # Requirement 1 check:
            is_same_sem = (
                alloc.semester_id == self.semester_id
                and str(alloc.semester_year or '') == str(self.semester_year or '')
                and (
                    alloc.semester_type_id == self.semester_type_id
                    if self.semester_type_id else not alloc.semester_type_id
                )
            )
            if is_same_sem:
                continue

            if not student.partner_id:
                raise UserError(_("Student '%s' does not have a linked contact/partner.") % student.display_name)

            seen_students.add(student.id)
            eligible_allocations.append(alloc)

        if not eligible_allocations:
            raise UserError(_("No eligible allocations found to generate fees for the selected semester."))

        # 4. Requirement 2: Store dsl.smart.billing.fee first
        fee_lines_vals = []
        for alloc in eligible_allocations:
            student = alloc.student_id
            fee_lines_vals.append((0, 0, {
                'student_id': student.id,
                'student_id_string': student.student_id_string,
                'student_registration_no': student.student_registration_no,
                'allocation_id': alloc.id,
                'renew_id': False,
                'invoice_id': False,
            }))

        level_str = f" - Level: {self.level_id.name}" if self.level_id else ""
        sem_name = self.semester_id.display_name or self.semester_id.name
        batch_name = f"Fee: {self.sl_id.name} - {sem_name} {self.semester_year}{level_str}"
        fee_vals = {
            'name': batch_name,
            'sl_id': self.sl_id.id,
            'level_id': self.level_id.id if self.level_id else False,
            'semester_type_id': self.semester_type_id.id if self.semester_type_id else False,
            'semester_id': self.semester_id.id,
            'semester_year': self.semester_year,
            'fee_structure_id': structure.id,
            'invoice_date': self.invoice_date,
            'due_date': self.due_date,
            'batch_size': self.batch_size if self.batch_size > 0 else (structure.batch_size or 50),
            'cron_interval_hours': self.cron_interval_hours if self.cron_interval_hours > 0 else (structure.cron_interval_hours or 1),
            'remarks': self.remarks,
            'line_ids': fee_lines_vals,
        }
        fee_record = self.env['dsl.smart.billing.fee'].create(fee_vals)

        for line in fee_record.line_ids:
            line.student_id.write({'billing_fee_ids': [(4, fee_record.id)]})

        # Process first batch of lines (create renew and invoice)
        batch_limit = fee_record.batch_size or 50
        fee_record._process_pending_lines(limit=batch_limit)

        return {
            'name': _('Fee Record'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.smart.billing.fee',
            'view_mode': 'form',
            'res_id': fee_record.id,
            'target': 'current',
        }
