# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from odoo.tools.sql import column_exists
from datetime import date, timedelta
import calendar

class DslSlAllocationRenew(models.Model):
    _name = 'dsl.sl.allocation.renew'
    _description = 'Hall Allocation Renew'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'dsl.hall.officer.write.guard']

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    student_id = fields.Many2one('dsl.student', string='Student', tracking=True)
    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Original Allocation', required=True, domain="[('state', '=', 'provost_approved')]", tracking=True)
    
    # Pulled from allocation, readonly
    student_picture = fields.Binary(related='student_id.picture', string="Student Picture")
    student_registration_no = fields.Char(related='student_id.student_registration_no', string='Registration No')
    student_id_string = fields.Char(related='student_id.student_id_string', string='Student ID')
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

    sl_id = fields.Many2one(related='allocation_id.sl_id', store=True)
    level_id = fields.Many2one(related='allocation_id.level_id', store=True)
    room_id = fields.Many2one(related='allocation_id.room_id', store=True)
    active = fields.Boolean(default=True, tracking=True)
    is_active_record = fields.Boolean(related='active', string='Active Record')
    is_pending = fields.Boolean(string='Pending', default=False, tracking=True, copy=False)
    ledger_html = fields.Html(string='Ledger', compute='_compute_ledger_html', sanitize=False)

    def toggle_active(self):
        """Archive / Unarchive the renewal record."""
        for rec in self:
            rec.active = not rec.active

    @api.depends('student_id')
    def _compute_ledger_html(self):
        for rec in self:
            rec.ledger_html = rec.student_id._get_hall_ledger_html() if rec.student_id else False

    def action_print_ledger(self):
        self.ensure_one()
        if not self.student_id:
            raise UserError("No student associated with this renew request.")
        return self.env.ref('dsl_hall_core.action_report_dsl_student_ledger_renew').report_action(self)
    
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
    renew_date = fields.Date(string='Renewal Date', default=fields.Date.context_today, tracking=True)
    start_date = fields.Date(string='Start Date', tracking=True)
    end_date = fields.Date(string='End Date', tracking=True)

    state = fields.Selection([
        ('requested', 'Requested'),
        ('submitted', 'Submitted'),
        ('sl_recommended', 'Hall Recommended'),
        ('accounts_recommended', 'Accounts Recommended'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='requested', tracking=True)

    # Recommendation
    sl_recommend_status = fields.Selection([('pending', 'Pending'), ('recommended', 'Recommended'), ('rejected', 'Rejected')], string='Hall Status', default='pending', tracking=True)
    sl_recommend_date = fields.Date(string='Hall Recommend Date', tracking=True)
    sl_recommend_note = fields.Text(string='Hall Recommend Note', tracking=True)
    
    accounts_recommend_status = fields.Selection([('pending', 'Pending'), ('recommended', 'Recommended'), ('rejected', 'Rejected')], string='Accounts Status', default='pending', tracking=True)
    accounts_recommend_date = fields.Date(string='Accounts Recommend Date', tracking=True)
    accounts_recommend_note = fields.Text(string='Accounts Recommend Note', tracking=True)

    note = fields.Text(string='Note')

    # Costing & Payment
    rent_cost = fields.Float(string='Rent Cost', compute='_compute_costing', store=True, readonly=False)
    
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
    
    move_ids = fields.One2many('account.move', 'sl_allocation_renew_id', string='Invoices')
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    def _register_hook(self):
        super()._register_hook()
        if column_exists(self.env.cr, 'dsl_sl_allocation_renew', 'renew_date'):
            renew_date_param = 'dsl_hall_core.renew_date_from_create_date_migrated'
            if not self.env['ir.config_parameter'].sudo().get_param(renew_date_param):
                self.env.cr.execute("""
                    UPDATE dsl_sl_allocation_renew
                       SET renew_date = COALESCE(create_date::date, start_date, CURRENT_DATE)
                     WHERE renew_date IS NULL
                        OR (create_date IS NOT NULL AND renew_date != create_date::date)
                """)
                self.env['ir.config_parameter'].sudo().set_param(renew_date_param, '1')
            else:
                self.env.cr.execute("""
                    UPDATE dsl_sl_allocation_renew
                       SET renew_date = COALESCE(create_date::date, start_date, CURRENT_DATE)
                     WHERE renew_date IS NULL
                """)
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.sl.allocation.renew') or 'New'

            alloc = (
                self.env['dsl.sl.allocation.request'].sudo().browse(vals['allocation_id']).exists()
                if vals.get('allocation_id')
                else self.env['dsl.sl.allocation.request']
            )
            if not alloc and vals.get('student_id'):
                alloc = self.env['dsl.sl.allocation.request'].sudo().search([
                    ('student_id', '=', vals['student_id']),
                    ('state', '=', 'provost_approved'),
                ], limit=1)
                if alloc:
                    vals['allocation_id'] = alloc.id

            if alloc:
                if not vals.get('student_id') and alloc.student_id:
                    vals['student_id'] = alloc.student_id.id
                if not vals.get('booking_type_id') and alloc.booking_type_id:
                    vals['booking_type_id'] = alloc.booking_type_id.id
                if not vals.get('semester_type_id'):
                    sem_type = alloc.semester_type_id or (alloc.student_id and alloc.student_id.semester_type_id)
                    if sem_type:
                        vals['semester_type_id'] = sem_type.id

            if not vals.get('semester_id') or not vals.get('semester_year'):
                sem_type_rec = (
                    self.env['dsl.semester.type'].sudo().browse(vals['semester_type_id']).exists()
                    if vals.get('semester_type_id')
                    else self.env['dsl.semester.type']
                )
                cfg_sem, cfg_year = self._get_configured_renew_semester_info(sem_type_rec)
                if not vals.get('semester_id') and cfg_sem:
                    vals['semester_id'] = cfg_sem.id
                    if not vals.get('semester_type_id') and cfg_sem.semester_type_id:
                        vals['semester_type_id'] = cfg_sem.semester_type_id.id
                if not vals.get('semester_year') and cfg_year:
                    vals['semester_year'] = cfg_year

            if vals.get('semester_id') and vals.get('semester_year') and (not vals.get('start_date') or not vals.get('end_date')):
                sem_rec = self.env['dsl.semester'].sudo().browse(vals['semester_id']).exists()
                start_d, end_d = self._compute_semester_date_range(sem_rec, vals['semester_year'])
                if start_d and not vals.get('start_date'):
                    vals['start_date'] = start_d
                if end_d and not vals.get('end_date'):
                    vals['end_date'] = end_d

        records = super().create(vals_list)
        
        # Trigger email templates
        for rec in records:
            student_template = self.env.ref('dsl_hall_core.email_template_renew_request_student', raise_if_not_found=False)
            if student_template:
                body = student_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                student_template.send_mail(rec.id, force_send=True)
                
            officer_template = self.env.ref('dsl_hall_core.email_template_renew_request_officer', raise_if_not_found=False)
            if officer_template:
                body = officer_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                officer_template.send_mail(rec.id, force_send=True)
                
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals and vals['state'] == 'provost_approved':
            for rec in self:
                template = self.env.ref('dsl_hall_core.email_template_renew_approve_student', raise_if_not_found=False)
                if template:
                    body = template._render_field('body_html', [rec.id])[rec.id]
                    rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                    template.send_mail(rec.id, force_send=True)
        return res

    @api.constrains('student_id', 'allocation_id', 'semester_id', 'semester_year', 'state', 'active')
    def _check_duplicate_same_semester_renew(self):
        """Prevent duplicate active renewals for the same student/allocation in the same
        semester and year, and prevent renewing the exact same semester as the original
        allocation (applies to both Direct and Online requests)."""
        for rec in self:
            if rec.state == 'cancelled' or not rec.active:
                continue
            if not rec.semester_id or not rec.semester_year:
                continue

            student = rec.student_id or (rec.allocation_id and rec.allocation_id.student_id)
            if not student:
                continue

            sem_year = str(rec.semester_year).strip()
            sem_label = f"{rec.semester_id.name} {sem_year}"

            # 1. Block duplicate active renewal for the same student / allocation in the same semester
            domain = [
                ('id', '!=', rec.id),
                ('state', '!=', 'cancelled'),
                ('semester_id', '=', rec.semester_id.id),
                ('semester_year', '=', sem_year),
            ]
            if rec.allocation_id:
                domain += ['|', ('student_id', '=', student.id), ('allocation_id', '=', rec.allocation_id.id)]
            else:
                domain.append(('student_id', '=', student.id))

            existing = self.sudo().search(domain, limit=1)
            if existing:
                raise UserError(
                    f"A renewal request ({existing.name}) already exists for student "
                    f"{student.display_name} in {sem_label}."
                )

            # 2. Block renewal for the exact same semester as the original allocation
            alloc = rec.allocation_id
            if (
                alloc
                and alloc.semester_id
                and alloc.semester_year
                and alloc.semester_id.id == rec.semester_id.id
                and str(alloc.semester_year).strip() == sem_year
            ):
                raise UserError(
                    f"Student {student.display_name} is already allocated for {sem_label} "
                    f"({alloc.name}). A renewal cannot be created for the same semester as the original allocation."
                )

    @api.constrains('start_date', 'allocation_id')
    def _check_date_gap(self):
        """Enforce continuous semester renewals (<= 31 days gap) between consecutive
        renewals. Skip the gap check on the allocation's first renewal so existing/
        imported students without historical renewal records can renew seamlessly."""
        for rec in self:
            if rec.start_date and rec.allocation_id:
                alloc = rec.allocation_id
                prior_renews = alloc.renew_ids.filtered(
                    lambda r: r.id != rec.id and r.state != 'cancelled' and r.end_date and (not r.start_date or r.start_date < rec.start_date)
                )
                if not prior_renews:
                    continue
                prev_end_date = max(prior_renews.mapped('end_date'))
                gap_days = (rec.start_date - prev_end_date).days
                if gap_days > 31:
                    raise UserError(
                        f"The gap between the previous semester's end date ({prev_end_date}) "
                        f"and the renewal's start date ({rec.start_date}) cannot exceed 1 month (31 days)."
                    )

    def _get_configured_renew_semester_info(self, semester_type=None):
        """Return (semester_record, semester_year_str) configured in Settings for renewal."""
        ICP = self.env['ir.config_parameter'].sudo()
        sem_type_name = (semester_type.name if semester_type else '').lower()

        if 'bi' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_year') or '').strip()
        elif 'tri' in sem_type_name:
            cfg_sem_id = int(ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_id') or 0)
            cfg_year = (ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_year') or '').strip()
        else:
            cfg_sem_id = int(
                ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_id')
                or ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_id')
                or 0
            )
            cfg_year = (
                ICP.get_param('dsl_sl_portal.portal_renew_bi_semester_year')
                or ICP.get_param('dsl_sl_portal.portal_renew_tri_semester_year')
                or ''
            ).strip()

        cfg_sem = (
            self.env['dsl.semester'].sudo().browse(cfg_sem_id).exists()
            if cfg_sem_id
            else self.env['dsl.semester']
        )
        if cfg_sem and semester_type and cfg_sem.semester_type_id and cfg_sem.semester_type_id != semester_type:
            cfg_sem = self.env['dsl.semester']

        return cfg_sem, (cfg_year or False)

    def _compute_semester_date_range(self, semester, semester_year):
        """Return (start_date, end_date) for a given dsl.semester record and year string."""
        if not semester or not semester_year:
            return False, False
        month_map = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12
        }
        try:
            year = int(str(semester_year).strip())
        except (ValueError, TypeError):
            return False, False

        start_d = False
        end_d = False
        s_m = month_map.get(semester.start_month, 1) if semester.start_month else None
        e_m = month_map.get(semester.end_month, 12) if semester.end_month else None

        if s_m:
            start_d = date(year, s_m, 1)
        if e_m:
            end_year = year + 1 if (s_m and e_m < s_m) else year
            last_day = calendar.monthrange(end_year, e_m)[1]
            end_d = date(end_year, e_m, last_day)
        return start_d, end_d

    @api.onchange('student_id')
    def _onchange_student_id(self):
        if self.student_id:
            if not self.allocation_id or self.allocation_id.student_id != self.student_id:
                allocation = self.env['dsl.sl.allocation.request'].search([
                    ('student_id', '=', self.student_id.id),
                    ('state', '=', 'provost_approved')
                ], limit=1)
                if allocation:
                    self.allocation_id = allocation.id
                else:
                    self.allocation_id = False
            if self.allocation_id:
                self._onchange_allocation_id()

    @api.onchange('allocation_id')
    def _onchange_allocation_id(self):
        if self.allocation_id:
            alloc = self.allocation_id
            if self.student_id != alloc.student_id:
                self.student_id = alloc.student_id.id
            if alloc.booking_type_id:
                self.booking_type_id = alloc.booking_type_id.id
            sem_type = alloc.semester_type_id or (alloc.student_id and alloc.student_id.semester_type_id)
            if sem_type:
                self.semester_type_id = sem_type.id
            cfg_sem, cfg_year = self._get_configured_renew_semester_info(self.semester_type_id)
            if cfg_sem:
                self.semester_id = cfg_sem.id
                if not self.semester_type_id and cfg_sem.semester_type_id:
                    self.semester_type_id = cfg_sem.semester_type_id.id
            elif self.semester_id and self.semester_type_id and self.semester_id.semester_type_id != self.semester_type_id:
                self.semester_id = False
            if cfg_year:
                self.semester_year = cfg_year
            self._onchange_semester_dates()
            self._onchange_costing()

    @api.onchange('semester_type_id')
    def _onchange_semester_type_id(self):
        if self.semester_type_id:
            cfg_sem, cfg_year = self._get_configured_renew_semester_info(self.semester_type_id)
            if cfg_sem:
                self.semester_id = cfg_sem.id
            elif self.semester_id and self.semester_id.semester_type_id != self.semester_type_id:
                self.semester_id = False
            if cfg_year:
                self.semester_year = cfg_year
            self._onchange_semester_dates()
        self._onchange_costing()

    @api.onchange('semester_id', 'semester_year')
    def _onchange_semester_dates(self):
        if self.semester_id and self.semester_year:
            start_d, end_d = self._compute_semester_date_range(self.semester_id, self.semester_year)
            if start_d:
                self.start_date = start_d
            if end_d:
                self.end_date = end_d

    @api.onchange('room_id', 'booking_type_id', 'semester_type_id')
    def _onchange_costing(self):
        self._compute_costing()

    @api.depends('room_id', 'room_id.room_type_id.rent_ids', 'booking_type_id', 'semester_type_id')
    def _compute_costing(self):
        for rec in self:
            rent_amount = 0.0
            room_type = rec.room_id.room_type_id if rec.room_id else False
            if room_type:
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

            rec.rent_cost = rent_amount

    @api.depends('move_ids', 'move_ids.payment_state', 'move_ids.amount_total', 'move_ids.amount_residual', 'move_ids.state')
    def _compute_totals(self):
        for rec in self:
            invoices = rec.move_ids.filtered(lambda m: m.state == 'posted')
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
            for move in rec.move_ids.filtered(lambda m: m.payment_state in ('paid', 'partial', 'in_payment')):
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

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('sl_allocation_renew_id', '=', self.id)],
            'context': {'default_sl_allocation_renew_id': self.id, 'default_move_type': 'out_invoice'},
        }

    def action_create_invoice(self):
        self.ensure_one()
        if self.state not in ['submitted', 'sl_recommended', 'accounts_recommended']:
            raise UserError("Invoice can only be created after Submission.")
        if self.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
            raise UserError("An invoice already exists for this renewal.")

        partner_id = self.student_id.partner_id.id
        if not partner_id:
            raise UserError("The selected student does not have a linked partner/contact.")

        rent_product_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_rent_product_id', 0))

        if not rent_product_id:
            raise UserError("Please configure Hall Rent product in Hall Settings.")

        invoice_lines = []
        if self.rent_cost > 0:
            invoice_lines.append((0, 0, {
                'product_id': rent_product_id,
                'name': f"Smart Living Rent Renew",
                'quantity': 1,
                'tax_ids': [(5, 0, 0)],
                'price_unit': self.rent_cost,
            }))

        if not invoice_lines:
            raise UserError("No billable amounts found for this renewal.")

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
            'sl_allocation_renew_id': self.id,
            'semester_type_id': self.semester_type_id.id if self.semester_type_id else False,
            'semester_id': self.semester_id.id if self.semester_id else False,
            'semester_year': self.semester_year or False,
            'start_date': self.start_date or False,
            'end_date': self.end_date or False,
            'invoice_line_ids': invoice_lines,
        })
        if invoice:
            invoice.action_post()

            self.student_id.sudo().move_ids = [(4, invoice.id)]
            try:
                invoice.with_env(self.env).check_access('read')
                return self.action_view_invoices()
            except Exception:
                return True
        else:
            raise UserError("Failed to create invoice.")


    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def action_sl_recommend(self):
        self.ensure_one()
        if not self.sudo().move_ids.filtered(lambda m: m.state != 'cancel'):
            raise UserError("You must create an invoice before Hall Recommendation.")
        return {
            'name': 'Smart Living Recommend',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_renew_id': self.id,
                'default_action_type': 'sl_recommend'
            }
        }

    def action_accounts_recommend(self):
        # Payment confirmation is handled in dsl.allocation.wizard; handle side effects here
        for rec in self:
            if rec.end_date and rec.allocation_id and (not rec.allocation_id.end_date or rec.end_date > rec.allocation_id.end_date):
                rec.allocation_id.end_date = rec.end_date
                
    def open_accounts_recommend_wizard(self):
        self.ensure_one()
        return {
            'name': 'Accounts Recommend',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_renew_id': self.id,
                'default_action_type': 'accounts_recommend'
            }
        }

    def action_set_pending(self):
        for rec in self:
            if rec.state == 'cancelled':
                raise UserError("Pending cannot be set for a cancelled renewal.")
            rec.is_pending = True

    def action_remove_pending(self):
        self.write({'is_pending': False})

    def action_cancel(self):
        for rec in self:
            if rec.state not in ('requested', 'submitted', 'sl_recommended'):
                raise UserError("Renewal can only be cancelled up to the Hall Recommended stage.")
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec.state = 'requested'
                rec.sl_recommend_status = 'pending'
                rec.accounts_recommend_status = 'pending'

    def action_allow_amount(self):
        self.ensure_one()
        return {
            'name': 'Allow Amount',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allow.amount.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_allocation_renew_id': self.id,
                'default_allowed_amount': self.total_payable,
            }
        }
