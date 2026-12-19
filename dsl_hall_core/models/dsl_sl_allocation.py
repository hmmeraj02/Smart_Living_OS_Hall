# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, AccessError
from odoo.tools.sql import column_exists
from markupsafe import Markup
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
import calendar


class DslSlAllocationRequest(models.Model):
    _name = 'dsl.sl.allocation.request'
    _description = 'Hall Allocation Request'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'dsl.hall.officer.write.guard']

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    code = fields.Char(string='Code', copy=False, readonly=True)
    active = fields.Boolean(default=True, tracking=True)
    # Read-only mirror of `active`: lets views react to archive state without
    # putting `active` in the view (which would enable the gear-menu Archive).
    is_active_record = fields.Boolean(related='active', string='Active Record')
    note = fields.Text(string='Note')
    is_pending = fields.Boolean(string='Pending', default=False, tracking=True, copy=False)
    is_hold = fields.Boolean(string='On Hold', default=False, tracking=True, copy=False)
    can_reset_deallocated = fields.Boolean(
        string='Can Reset Deallocated',
        compute='_compute_can_reset_deallocated',
    )
    is_hall_officer_post_recommend_locked = fields.Boolean(
        string='Hall Officer Post-Recommend Restricted',
        compute='_compute_hall_officer_post_recommend_locked',
    )

    def _is_pure_hall_officer(self):
        user = self.env.user
        if self.env.su:
            return False
        return (
            user.has_group('dsl_hall_core.group_hall_officer')
            and not user.has_group('dsl_hall_core.group_hall_admin')
            and not user.has_group('dsl_hall_core.group_accounts_officer')
            and not user.has_group('dsl_hall_core.group_hall_provost')
        )

    @api.depends('state')
    def _compute_hall_officer_post_recommend_locked(self):
        is_ho_only = self._is_pure_hall_officer()
        locked_states = ('sl_recommended', 'accounts_recommended', 'provost_approved', 'deallocated')
        for rec in self:
            rec.is_hall_officer_post_recommend_locked = bool(is_ho_only and rec.state in locked_states)

    def _compute_can_reset_deallocated(self):
        user = self.env.user
        allowed = (
            self.env.su
            or user.has_group('dsl_hall_core.group_hall_admin')
            or user.has_group('dsl_hall_core.group_accounts_officer')
        )
        for rec in self:
            rec.can_reset_deallocated = allowed
    ledger_html = fields.Html(string='Ledger', compute='_compute_ledger_html', sanitize=False)

    # Student / Personal
    student_id = fields.Many2one('dsl.student', string='Student', required=True, tracking=True)
    student_picture = fields.Binary(related='student_id.picture', string="Student Picture")
    # Automatically get related fields from student for display
    student_registration_no = fields.Char(related='student_id.student_registration_no', string='Registration No')
    student_id_string = fields.Char(related='student_id.student_id_string')
    student_gender = fields.Selection(related='student_id.gender', string='Gender', readonly=True)
    student_date_of_birth = fields.Date(related='student_id.date_of_birth', string='Date of Birth', readonly=True)
    student_age = fields.Integer(related='student_id.age', string='Age', readonly=True)
    student_blood_group = fields.Selection(related='student_id.blood_group', string='Blood Group', readonly=True)
    student_nationality = fields.Char(related='student_id.nationality', string='Nationality', readonly=True)
    student_mobile = fields.Char(related='student_id.mobile', string='Mobile', readonly=True)
    student_phone = fields.Char(related='student_id.phone', string='Phone')
    student_email = fields.Char(related='student_id.email', string='Email')
    student_street = fields.Char(related='student_id.street', string='Street', readonly=True)
    student_street2 = fields.Char(related='student_id.street2', string='Street 2', readonly=True)
    student_city = fields.Char(related='student_id.city', string='City', readonly=True)
    student_state_id = fields.Many2one(related='student_id.state_id', string='State', readonly=True)
    student_zip = fields.Char(related='student_id.zip', string='ZIP / Postal Code', readonly=True)
    student_country_id = fields.Many2one(related='student_id.country_id', string='Country', readonly=True)
    student_guardian_ids = fields.Many2many(related='student_id.guardian_ids', string='Guardians', readonly=True)
    # Student academic information (from the student record)
    student_semester_type_id = fields.Many2one(related='student_id.semester_type_id', string='Student Semester Type')
    student_semester_id = fields.Many2one(related='student_id.semester_id', string='Student Semester')
    student_semester_year = fields.Selection(related='student_id.semester_year', string='Student Semester Year')
    student_department_id = fields.Many2one(related='student_id.department_id', string='Faculty')
    student_subject_ids = fields.Many2many(related='student_id.subject_ids', string='Programs')
    student_subject_id = fields.Many2one(related='student_id.subject_id', string='Program Name')
    student_subject_code = fields.Char(related='student_id.subject_code', string='Program Code')
    disciplinary_note_ids = fields.One2many(
        related='student_id.disciplinary_note_ids',
        string='Disciplinary Notes',
    )

    # Booking
    booking_type_id = fields.Many2one(
        'dsl.hall.booking.type',
        string='Booking Type',
        required=True,
        tracking=True,
    )

    request_type = fields.Selection([
        ('direct', 'Direct'),
        ('online', 'Online'),
    ], string='Request Type', default='direct', tracking=True)
    
    def _get_year_selection(self):
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(2000, current_year + 20)]

    semester_type_id = fields.Many2one('dsl.semester.type', string='Semester Type', tracking=True)
    semester_id = fields.Many2one('dsl.semester', string='Semester', tracking=True, domain="[('semester_type_id', '=', semester_type_id)]")
    semester_year = fields.Selection(_get_year_selection, string='Semester Year', tracking=True)
    allocation_date = fields.Date(string='Allocation Date', default=fields.Date.context_today, tracking=True)
    start_date = fields.Date(string='Start Date', tracking=True)
    end_date = fields.Date(string='End Date', tracking=True)

    # Facility
    sl_id = fields.Many2one('dsl.sl', string='Hall', tracking=True, domain="[('sl_type_id.search_code', '=', 'SH')]")
    level_id = fields.Many2one('dsl.level', string='Level', domain="[('sl_id', '=', sl_id)]", tracking=True)
    room_id = fields.Many2one('dsl.room', string='Room', domain="[('level_id', '=', level_id)]", tracking=True)
    available_count = fields.Integer(related="room_id.available_count")

    # State
    state = fields.Selection([
        ('requested', 'Requested'),
        ('submitted', 'Submitted'),
        ('sl_recommended', 'Hall Recommended'),
        ('accounts_recommended', 'Accounts Recommended'),
        ('provost_approved', 'Provost Approved'),
        ('cancelled', 'Cancelled'),
        ('deallocated', 'Deallocated')
    ], string='Status', default='requested', tracking=True)

    # Recommendation
    sl_recommend_status = fields.Selection([('pending', 'Pending'), ('recommended', 'Recommended'), ('rejected', 'Rejected')], string='Hall Status', default='pending', tracking=True)
    sl_recommend_date = fields.Date(string='Hall Recommend Date', tracking=True)
    sl_recommend_note = fields.Text(string='Hall Recommend Note', tracking=True)
    
    accounts_recommend_status = fields.Selection([('pending', 'Pending'), ('recommended', 'Recommended'), ('rejected', 'Rejected')], string='Accounts Status', default='pending', tracking=True)
    accounts_recommend_date = fields.Date(string='Accounts Recommend Date', tracking=True)
    accounts_recommend_note = fields.Text(string='Accounts Recommend Note', tracking=True)
    
    provost_approve_status = fields.Selection([('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected')], string='Provost Status', default='pending', tracking=True)
    provost_approve_date = fields.Date(string='Provost Approve Date', tracking=True)
    provost_approve_note = fields.Text(string='Provost Approve Note', tracking=True)

    # Costing
    registration_cost = fields.Float(string='Registration Cost', compute='_compute_costing', store=True, readonly=False)
    rent_cost = fields.Float(string='Rent Cost', compute='_compute_costing', store=True, readonly=False)

    # Payment / Costing
    total_payable = fields.Float(string='Total Payable', compute='_compute_totals', store=True)
    total_paid = fields.Float(string='Total Paid', compute='_compute_totals', store=True)
    total_due = fields.Float(string='Total Due', compute='_compute_totals', store=True)
    allowed_amount = fields.Float(string='Allowed Amount', tracking=True)
    payment_status = fields.Selection([
        ('unpaid', 'Unpaid'),
        ('partial', 'Partial'),
        ('paid', 'Paid')
    ], string='Payment Status', compute='_compute_totals', store=True)
    payment_medium = fields.Char(string='Payment Medium', compute='_compute_payment_medium', store=True)
    user_id = fields.Many2one(related="student_id.user_id", string="Student User", store=True, readonly=True)
    
    # Invoicing & Renewals
    move_ids = fields.One2many('account.move', 'sl_allocation_id', string='Invoices')
    invoice_count = fields.Integer(compute='_compute_invoice_count')
    renew_ids = fields.One2many('dsl.sl.allocation.renew', 'allocation_id', string='Renewals')
    cancel_request_ids = fields.One2many('dsl.sl.allocation.cancel', 'allocation_id', string='Cancel Requests')
    transfer_ids = fields.One2many('dsl.sl.room.transfer', 'allocation_id', string='Room Transfers')
    transfer_count = fields.Integer(compute='_compute_transfer_count')

    def _register_hook(self):
        super()._register_hook()
        if column_exists(self.env.cr, 'dsl_sl_allocation_request', 'allocation_date'):
            alloc_date_param = 'dsl_hall_core.allocation_date_from_create_date_migrated'
            if not self.env['ir.config_parameter'].sudo().get_param(alloc_date_param):
                self.env.cr.execute("""
                    UPDATE dsl_sl_allocation_request
                       SET allocation_date = COALESCE(create_date::date, start_date, CURRENT_DATE)
                     WHERE allocation_date IS NULL
                        OR (create_date IS NOT NULL AND allocation_date != create_date::date)
                """)
                self.env['ir.config_parameter'].sudo().set_param(alloc_date_param, '1')
            else:
                self.env.cr.execute("""
                    UPDATE dsl_sl_allocation_request
                       SET allocation_date = COALESCE(create_date::date, start_date, CURRENT_DATE)
                     WHERE allocation_date IS NULL
                """)
        param_key = 'dsl_hall_core.four_year_end_date_migrated'
        if not self.env['ir.config_parameter'].sudo().get_param(param_key):
            self.env.cr.execute("""
                UPDATE dsl_sl_allocation_request a
                   SET end_date = (a.start_date + INTERVAL '4 years' - INTERVAL '1 day')::date
                 WHERE a.start_date IS NOT NULL
                   AND (a.state IS NULL OR a.state != 'deallocated')
                   AND (a.end_date IS NULL OR a.end_date < (a.start_date + INTERVAL '4 years' - INTERVAL '1 day')::date)
                   AND NOT EXISTS (
                       SELECT 1
                         FROM dsl_sl_allocation_cancel c
                        WHERE c.allocation_id = a.id
                          AND c.state = 'provost_approved'
                   )
            """)
            self.env['ir.config_parameter'].sudo().set_param(param_key, '1')

    def toggle_active(self):
        """Archive / Unarchive the student record."""
        locked_states = ('sl_recommended', 'accounts_recommended', 'provost_approved', 'deallocated')
        if self._is_pure_hall_officer():
            for rec in self:
                if rec.state in locked_states:
                    raise AccessError(_("Hall Officers cannot Archive or Unarchive an allocation after Hall Recommendation."))
        for rec in self:
            rec.active = not rec.active

    @api.constrains('student_id', 'state')
    def _check_student_active_allocation(self):
        active_states = ['requested', 'submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved']
        for rec in self:
            if rec.state in active_states:
                domain = [
                    ('student_id', '=', rec.student_id.id),
                    ('state', 'in', active_states),
                    ('id', '!=', rec.id)
                ]
                if self.search_count(domain) > 0:
                    raise UserError(f"Student {rec.student_id.name} already has an active allocation request.")


    @api.model_create_multi
    def create(self, vals_list):
        month_map = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12
        }
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.sl.allocation.request') or 'New'
                vals['code'] = vals['name']
            if vals.get('semester_id') and vals.get('semester_year') and not vals.get('start_date'):
                sem = self.env['dsl.semester'].sudo().browse(vals['semester_id'])
                if sem.start_month:
                    year = int(vals['semester_year'])
                    m = month_map.get(sem.start_month, 1)
                    vals['start_date'] = date(year, m, 1)
            if vals.get('start_date') and not vals.get('end_date'):
                s_date = fields.Date.to_date(vals['start_date'])
                vals['end_date'] = s_date + relativedelta(years=4, days=-1)
            # ── Duplicate allocation guard (room-based) ───────────────
            student_id = vals.get('student_id')
            if student_id:
                student = self.env['dsl.student'].sudo().browse(student_id)
                user = student.user_id if student else False
                if user:
                    already_allocated = self.env['dsl.room'].sudo().search_count([
                        ('allocated_user_ids', 'in', [user.id]),
                    ])
                    if already_allocated:
                        raise UserError(
                            f"Student '{student.name}' is already allocated to a hall room. "
                            "Please cancel or deallocate the existing allocation first."
                        )
        records = super().create(vals_list)
        
        # Trigger email templates
        for rec in records:
            rec._compute_costing()
            student_template = self.env.ref('dsl_hall_core.email_template_allocation_request_student', raise_if_not_found=False)
            if student_template:
                body = student_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                student_template.send_mail(rec.id, force_send=True)
                
            officer_template = self.env.ref('dsl_hall_core.email_template_allocation_request_officer', raise_if_not_found=False)
            if officer_template:
                body = officer_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                officer_template.send_mail(rec.id, force_send=True)
                
        return records


    def write(self, vals):
        if 'student_id' in vals:
            for rec in self:
                if rec.student_id.id != vals['student_id'] and rec.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
                    raise UserError("You cannot change the Student when an invoice already exists for this allocation.")
        # Semester type changed while invoices already exist -> rent adjustment afterwards
        to_adjust = self.browse()
        if 'semester_type_id' in vals and not self.env.context.get('skip_rent_adjust'):
            to_adjust = self.filtered(
                lambda r: r.semester_type_id.id != vals['semester_type_id']
                and r.sudo().move_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state != 'cancel')
            )
        res = super().write(vals)
        if to_adjust:
            to_adjust._adjust_rent_on_semester_type_change()
        if 'state' in vals:
            new_state = vals['state']
            for rec in self:
                user = rec.student_id.user_id if rec.student_id else False
                room = rec.room_id

                if new_state == 'provost_approved':
                    # Send approval email
                    template = self.env.ref('dsl_hall_core.email_template_allocation_approve_student', raise_if_not_found=False)
                    if template and not self.env.context.get('skip_approval_mail'):
                        body = template._render_field('body_html', [rec.id])[rec.id]
                        rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                        template.send_mail(rec.id, force_send=True)
                    # Add student user to room allocated_user_ids
                    if user and room:
                        room.sudo().write({'allocated_user_ids': [(4, user.id)]})

                elif new_state in ('cancelled', 'deallocated'):
                    # Remove student user from room allocated_user_ids
                    if user and room:
                        room.sudo().write({'allocated_user_ids': [(3, user.id)]})
        return res

    def _adjust_rent_on_semester_type_change(self):
        """Semester type changed (e.g. Tri-semester -> Bi-semester) on an invoiced allocation.

        - take the room type rent line of the new semester type and update the booking type
        - if already invoiced rent is lower than the new rent, create an adjustment invoice
          for the difference (res.config.settings rent product) and link it in move_ids.
        """
        rent_product_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_rent_product_id', 0))
        for rec in self:
            if not rec.semester_type_id or not rec.room_id:
                continue
            rents = rec.room_id.room_type_id.rent_ids.filtered(
                lambda r: r.semester_type_id == rec.semester_type_id)
            if not rents:
                continue
            rent = rents.filtered(lambda r: r.booking_type_id == rec.booking_type_id)[:1] or rents[:1]
            if rent.booking_type_id != rec.booking_type_id:
                rec.with_context(skip_rent_adjust=True).booking_type_id = rent.booking_type_id
            new_amount = rent.amount

            invoices = rec.sudo().move_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state != 'cancel')
            rent_lines = invoices.mapped('invoice_line_ids').filtered(
                lambda l: l.display_type == 'product' and rent_product_id and l.product_id.id == rent_product_id)
            invoiced = sum(rent_lines.mapped('price_subtotal'))
            if not rent_lines:
                invoiced = sum(invoices.mapped('amount_untaxed')) - (rec.registration_cost or 0.0)
            diff = new_amount - invoiced
            if diff <= 0.005:
                rec.message_post(body="Semester type changed to %s. Invoiced rent (%.2f) already covers the new rent (%.2f); no new invoice created." % (
                    rec.semester_type_id.name, invoiced, new_amount))
                continue
            if not rent_product_id:
                raise UserError("Please configure the Hall Rent product in Hall Settings.")
            partner = rec.student_id.partner_id
            if not partner:
                raise UserError("The selected student does not have a linked partner/contact.")
            invoice = self.env['account.move'].sudo().create({
                'partner_id': partner.id,
                'move_type': 'out_invoice',
                'sl_allocation_id': rec.id,
                'semester_type_id': rec.semester_type_id.id,
                'semester_id': rec.semester_id.id or False,
                'semester_year': rec.semester_year or False,
                'start_date': rec.start_date or False,
                'end_date': rec.end_date or False,
                'invoice_line_ids': [(0, 0, {
                    'product_id': rent_product_id,
                    'name': 'Hall Rent Adjustment - %s' % rent.name,
                    'quantity': 1,
                    'tax_ids': [(5, 0, 0)],
                    'price_unit': diff,
                })],
            })
            invoice.action_post()
            rec.student_id.sudo().move_ids = [(4, invoice.id)]
            rec.message_post(body="Semester type changed to %s. Adjustment invoice %s created for %.2f." % (
                rec.semester_type_id.name, invoice.name, diff))

    @api.depends('student_id')
    def _compute_ledger_html(self):
        for rec in self:
            rec.ledger_html = rec.student_id._get_hall_ledger_html() if rec.student_id else False

    def action_print_ledger(self):
        self.ensure_one()
        if not self.student_id:
            raise UserError("No student associated with this request.")
        return self.env.ref('dsl_hall_core.action_report_dsl_student_ledger_renew').report_action(self)

    def action_set_pending(self):
        for rec in self:
            if rec.state in ('provost_approved', 'deallocated', 'cancelled'):
                raise UserError("Pending cannot be set for an approved, deallocated or cancelled allocation.")
            rec.is_pending = True

    def action_remove_pending(self):
        self.write({'is_pending': False})

    def action_hold(self):
        if self._is_pure_hall_officer():
            raise AccessError(_("Hall Officers are not allowed to put an allocation on Hold."))
        for rec in self:
            if rec.state != 'provost_approved':
                raise UserError("Only Provost Approved allocations can be put on hold.")
            rec.is_hold = True

    def action_unhold(self):
        if self._is_pure_hall_officer():
            raise AccessError(_("Hall Officers are not allowed to Unhold an allocation."))
        self.write({'is_hold': False})

    def unlink(self):
        """Remove allocated user from room when allocation is deleted."""
        for rec in self:
            user = rec.student_id.user_id if rec.student_id else False
            room = rec.room_id
            if user and room and user.id in room.allocated_user_ids.ids:
                room.sudo().write({'allocated_user_ids': [(3, user.id)]})
        return super().unlink()

    @api.onchange('room_id')
    def _onchange_room_id(self):
        if self.room_id:
            self.level_id = self.room_id.level_id
            self.sl_id = self.room_id.sl_id

    @api.onchange('semester_id', 'semester_year')
    def _onchange_semester_dates(self):
        if self.semester_id and self.semester_year:
            month_map = {
                'january': 1, 'february': 2, 'march': 3, 'april': 4,
                'may': 5, 'june': 6, 'july': 7, 'august': 8,
                'september': 9, 'october': 10, 'november': 11, 'december': 12
            }
            year = int(self.semester_year)
            if self.semester_id.start_month:
                m = month_map.get(self.semester_id.start_month, 1)
                self.start_date = date(year, m, 1)
                self.end_date = self.start_date + relativedelta(years=4, days=-1)
            elif self.semester_id.end_month:
                m = month_map.get(self.semester_id.end_month, 12)
                last_day = calendar.monthrange(year, m)[1]
                self.end_date = date(year, m, last_day) + relativedelta(years=4)

    @api.onchange('room_id', 'booking_type_id', 'semester_type_id')
    def _onchange_costing(self):
        self._compute_costing()

    @api.depends('room_id', 'room_id.room_type_id.rent_ids', 'booking_type_id', 'semester_type_id')
    def _compute_costing(self):
        for rec in self:
            reg_cost = 0.0
            rent_amount = 0.0
            room_type = rec.room_id.room_type_id if rec.room_id else False
            if room_type:
                reg_cost = room_type.registration_fee or 0.0
                rent_ids = room_type.rent_ids
                if rent_ids and rec.booking_type_id:
                    lines = False
                    if rec.semester_type_id:
                        lines = rent_ids.filtered(
                            lambda r: r.booking_type_id == rec.booking_type_id and r.semester_type_id == rec.semester_type_id
                        )
                    if not lines:
                        # Fallback only if the rent line applies to all semesters (semester_type_id not set)
                        lines = rent_ids.filtered(
                            lambda r: r.booking_type_id == rec.booking_type_id and not r.semester_type_id
                        )
                    if lines:
                        rent_amount = lines[0].amount

            rec.registration_cost = reg_cost
            rec.rent_cost = rent_amount

    @api.depends('move_ids', 'move_ids.payment_state', 'move_ids.amount_total', 'move_ids.amount_residual', 'move_ids.state')
    def _compute_totals(self):
        for rec in self:
            invoices = rec.sudo().move_ids.filtered(lambda m: m.state == 'posted')
            if invoices:
                rec.total_payable = sum(invoices.mapped('amount_total'))
                rec.total_due = sum(invoices.mapped('amount_residual'))
                rec.total_paid = rec.total_payable - rec.total_due
            else:
                rec.total_payable = 0.0
                rec.total_due = 0.0
                rec.total_paid = 0.0
                
            if rec.total_payable > 0:
                if rec.total_due <= 0:
                    rec.payment_status = 'paid'
                elif rec.total_due < rec.total_payable:
                    rec.payment_status = 'partial'
                else:
                    rec.payment_status = 'unpaid'
            else:
                rec.payment_status = 'unpaid'

    @api.depends('move_ids', 'move_ids.payment_state')
    def _compute_payment_medium(self):
        for rec in self:
            journals = set()
            for move in rec.sudo().move_ids.filtered(lambda m: m.payment_state in ('paid', 'partial', 'in_payment')):
                if hasattr(move, '_get_reconciled_payments'):
                    payments = move._get_reconciled_payments()
                    for p in payments:
                        journals.add(p.journal_id.type)
            types = [j.capitalize() for j in journals if j in ('cash', 'bank')]
            rec.payment_medium = ", ".join(types)

    @api.depends('move_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.sudo().move_ids)

    @api.depends('transfer_ids')
    def _compute_transfer_count(self):
        for rec in self:
            rec.transfer_count = len(rec.transfer_ids)

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('sl_allocation_id', '=', self.id)],
            'context': {'default_sl_allocation_id': self.id, 'default_move_type': 'out_invoice'},
        }

    def action_create_invoice(self):
        self.ensure_one()
        self._check_hall_officer_own_hall()
        if self.state not in ['submitted', 'sl_recommended', 'provost_approved', 'accounts_recommended']:
            raise UserError("Invoice can only be created after the allocation request is Submitted.")
        if self.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
            raise UserError("An invoice has already been created for this allocation.")
            
        partner_id = self.student_id.partner_id.id
        if not partner_id:
            raise UserError("The selected student does not have a linked partner/contact.")

        # Get configured products
        rent_product_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_rent_product_id', 0))
        reg_product_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_registration_product_id', 0))

        if not rent_product_id or not reg_product_id:
            raise UserError("Please configure Hall Rent and Registration products in Hall Settings.")

        invoice_lines = []
        
        # Rent Line
        rent = self.env['dsl.room.rent'].search([
            ('room_type_id', '=', self.room_id.room_type_id.id),
            ('booking_type_id', '=', self.booking_type_id.id),
            ('semester_type_id', '=', self.semester_type_id.id)
        ], limit=1)
        
        if rent and rent.amount > 0:
            invoice_lines.append((0, 0, {
                'product_id': rent_product_id,
                'name': f"Hall Rent - {rent.name}",
                'quantity': 1,
                'tax_ids': [(5, 0, 0)],
                'price_unit': rent.amount,
            }))
            
        # Registration Fee Line
        if self.room_id.room_type_id.registration_fee > 0:
            invoice_lines.append((0, 0, {
                'product_id': reg_product_id,
                'name': f"Registration Fee",
                'quantity': 1,
                'tax_ids': [(5, 0, 0)],
                'price_unit': self.room_id.room_type_id.registration_fee,
            }))

        if not invoice_lines:
            raise UserError("No billable amounts found for this allocation.")

        raw_due_days = self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_invoice_due_days')
        try:
            due_days = int(raw_due_days) if raw_due_days not in (None, False, '') else 10
        except (ValueError, TypeError):
            due_days = 10
        if due_days < 0:
            due_days = 0

        inv_date = self.start_date or fields.Date.context_today(self)
        inv_due_date = inv_date + timedelta(days=due_days)

        invoice = self.env['account.move'].sudo().create({
            'partner_id': partner_id,
            'move_type': 'out_invoice',
            'invoice_date': inv_date,
            'invoice_date_due': inv_due_date,
            'invoice_payment_term_id': False,
            'sl_allocation_id': self.id,
            'semester_type_id': self.semester_type_id.id if self.semester_type_id else False,
            'semester_id': self.semester_id.id if self.semester_id else False,
            'semester_year': self.semester_year or False,
            'start_date': self.start_date or False,
            'end_date': self.end_date or False,
            'invoice_line_ids': invoice_lines,
        })
        if invoice:
            invoice.action_post()
        
            # Link invoice to student
            self.student_id.sudo().move_ids = [(4, invoice.id)]

            try:
                invoice.with_env(self.env).check_access('read')
                return self.action_view_invoices()
            except Exception:
                return True
        else:
            raise UserError("Failed to create invoice.")

    # --- State Actions ---
    def action_transfer_room(self):
        """Open a new (unsaved) room transfer form pre-filled with this allocation.

        Opening via context defaults instead of creating the record immediately
        allows a Hall Officer of another hall (e.g. YKSG-2) to initiate a
        cross-hall transfer from a YKSG-1/YKSG-3 allocation and pick their own
        hall as New Hall before saving, while also avoiding orphan empty drafts.
        """
        self.ensure_one()
        user = self.env.user
        is_admin = self.env.su or user.has_group('dsl_hall_core.group_hall_admin')
        if not (is_admin or user.has_group('dsl_hall_core.group_hall_officer')):
            raise AccessError(_("Only Hall Officers and Hall Admins can create a room transfer request."))
        if self.state != 'provost_approved':
            raise UserError(_("Room transfer is only available for Provost Approved allocations."))
        if not self.room_id:
            raise UserError(_("This allocation has no room assigned. Cannot request a transfer."))

        is_same_hall_officer = bool(
            self.sl_id and user in self.sl_id.sudo().responsible_sl_officer_ids
        )
        default_new_sl_id = self.sl_id.id if (self.sl_id and (is_admin or is_same_hall_officer)) else False

        return {
            'name': _('Room Transfer Request'),
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.room.transfer',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': {
                'default_student_id': self.student_id.id if self.student_id else False,
                'default_allocation_id': self.id,
                'default_old_sl_id': self.sl_id.id if self.sl_id else False,
                'default_old_level_id': self.level_id.id if self.level_id else False,
                'default_old_room_id': self.room_id.id if self.room_id else False,
                'default_new_sl_id': default_new_sl_id,
            },
        }

    def direct_allocation(self):
        for rec in self:
            rec.state = 'provost_approved'


    def action_view_transfers(self):
        self.ensure_one()
        return {
            'name': 'Room Transfers',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.room.transfer',
            'view_mode': 'list,form',
            'domain': [('allocation_id', '=', self.id)],
            'context': {'default_allocation_id': self.id},
        }

    def action_renew(self):
        self.ensure_one()
        renew_vals = {
            'student_id': self.student_id.id,
            'allocation_id': self.id,
            'booking_type_id': self.booking_type_id.id,
            'semester_type_id': self.semester_type_id.id,
        }
        renew_record = self.env['dsl.sl.allocation.renew'].create(renew_vals)
        
        return {
            'name': 'Renew Allocation',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.allocation.renew',
            'view_mode': 'form',
            'res_id': renew_record.id,
            'target': 'current',
        }

    def _get_four_year_end_date(self):
        self.ensure_one()
        if self.start_date:
            four_year_end = self.start_date + relativedelta(years=4, days=-1)
            if not self.end_date or self.end_date < four_year_end:
                return four_year_end
        return self.end_date

    def _get_allocation_terms(self):
        if 'dsl.sl.terms' in self.env:
            term_rec = self.env['dsl.sl.terms'].sudo().search([('code', '=', 'allocation')], limit=1)
            if term_rec and term_rec.terms:
                return Markup(term_rec.terms)
        return False

    def action_change_duration(self):
        self.ensure_one()
        return {
            'name': 'Change Duration',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.change.duration.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_id': self.id,
                'default_semester_type_id': self.semester_type_id.id,
                'default_semester_id': self.semester_id.id,
                'default_semester_year': self.semester_year,
                'default_start_date': self.start_date,
                'default_end_date': self._get_four_year_end_date(),
            }
        }

    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def action_sl_recommend(self):
        self.ensure_one()
        if not self.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
            raise UserError("You must create an invoice before Hall Recommendation.")
        return {
            'name': 'Hall Recommendation',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_id': self.id,
                'default_action_type': 'sl_recommend',
            }
        }

    def action_accounts_recommend(self):
        self.ensure_one()
        return {
            'name': 'Accounts Recommendation',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_id': self.id,
                'default_action_type': 'accounts_recommend',
            }
        }

    def action_allow_amount(self):
        self.ensure_one()
        return {
            'name': 'Allow Amount',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allow.amount.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_id': self.id,
                'default_allowed_amount': self.total_payable,
            }
        }

    def action_provost_approve1(self):
        for rec in self:
            rec.state = 'provost_approved'

    def action_provost_approve(self):
        self.ensure_one()
        return {
            'name': 'Provost Approval',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_id': self.id,
                'default_action_type': 'provost_approve',
            }
        }

    def action_cancel(self):
        for rec in self:
            if rec.state not in ('requested', 'submitted', 'sl_recommended'):
                raise UserError("Allocation can only be cancelled up to the Hall Recommended stage.")
            rec.state = 'cancelled'

    def action_reset_draft(self):
        user = self.env.user
        is_admin_or_accounts = (
            self.env.su
            or user.has_group('dsl_hall_core.group_hall_admin')
            or user.has_group('dsl_hall_core.group_accounts_officer')
        )
        for rec in self:
            if rec.state == 'deallocated':
                if not is_admin_or_accounts:
                    raise AccessError(_("Only Accounts Officers and Hall Admins can reset a Deallocated allocation to Draft."))
                rec.write({
                    'state': 'requested',
                    'sl_recommend_status': 'pending',
                    'accounts_recommend_status': 'pending',
                    'provost_approve_status': 'pending',
                })
            elif rec.state == 'cancelled':
                rec.write({
                    'state': 'requested',
                    'sl_recommend_status': 'pending',
                    'accounts_recommend_status': 'pending',
                    'provost_approve_status': 'pending',
                })

    def action_deallocate(self):
        self.ensure_one()
        if self._is_pure_hall_officer():
            raise AccessError(_("Hall Officers are not allowed to Cancel Allocation after Hall Recommendation."))
        cancel_vals = {
            'student_id': self.student_id.id,
            'allocation_id': self.id,
        }
        cancel_record = self.env['dsl.sl.allocation.cancel'].create(cancel_vals)
        
        return {
            'name': 'Cancel Allocation',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.sl.allocation.cancel',
            'view_mode': 'form',
            'res_id': cancel_record.id,
            'target': 'current',
        }

    @api.model
    def _cron_send_renewal_reminders(self):
        """Cron job to send renewal reminders based on configuration settings."""
        enable_reminder = self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.enable_renewal_reminder')
        if not enable_reminder:
            return

        reminder_days = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.renewal_reminder_days', 2))
        
        import datetime
        today = datetime.date.today()
        target_date = today + datetime.timedelta(days=reminder_days)

        # Find allocations that are approved and ending on the target date
        allocations = self.search([
            ('state', '=', 'provost_approved')
        ])

        for alloc in allocations:
            if alloc.end_date == target_date:
                user_id = alloc.create_uid.id or self.env.uid

                # Create the activity
                alloc.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=f'Reminder: Renew Room {alloc.room_id.name if alloc.room_id else "Allocation"}',
                    note=f'The allocation for {alloc.student_id.name} ({alloc.student_id_string}) is ending in {reminder_days} days ({alloc.end_date}). Please process the renewal.',
                    user_id=user_id,
                    date_deadline=target_date
                )
