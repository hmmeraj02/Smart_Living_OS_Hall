# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date
from dateutil.relativedelta import relativedelta

class DslSlAllocationCancel(models.Model):
    _name = 'dsl.sl.allocation.cancel'
    _description = 'Hall Allocation Cancel'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'dsl.hall.officer.write.guard']

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    active = fields.Boolean('Active', default=True)
    is_active_record = fields.Boolean(related='active', string='Active Record')
    is_pending = fields.Boolean(string='Pending', default=False, tracking=True, copy=False)
    ledger_html = fields.Html(string='Ledger', compute='_compute_ledger_html', sanitize=False)

    def toggle_active(self):
        """Archive / Unarchive the cancellation record."""
        for rec in self:
            rec.active = not rec.active

    @api.depends('student_id')
    def _compute_ledger_html(self):
        for rec in self:
            rec.ledger_html = rec.student_id._get_hall_ledger_html() if rec.student_id else False

    def action_print_ledger(self):
        self.ensure_one()
        if not self.student_id:
            raise UserError("No student associated with this cancel request.")
        return self.env.ref('dsl_hall_core.action_report_dsl_student_ledger_cancel').report_action(self)
    
    student_id = fields.Many2one('dsl.student', string='Student', tracking=True)
    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Original Allocation', domain="[('state', '=', 'provost_approved')]", tracking=True)

    def _get_year_selection(self):
            current_year = date.today().year
            return [(str(y), str(y)) for y in range(2000, current_year + 20)]
    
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
    student_semester_year = fields.Selection(_get_year_selection, related='student_id.semester_year', string='Student Semester Year')
    student_department_id = fields.Many2one(related='student_id.department_id', string='Faculty')
    student_subject_ids = fields.Many2many(related='student_id.subject_ids', string='Programs')
    student_subject_id = fields.Many2one(related='student_id.subject_id', string='Program Name')
    student_subject_code = fields.Char(related='student_id.subject_code', string='Program Code')
    disciplinary_note_ids = fields.One2many(
        related='student_id.disciplinary_note_ids',
        string='Disciplinary Notes',
    )

    sl_id = fields.Many2one('dsl.sl', string='Hall', tracking=True)
    level_id = fields.Many2one('dsl.level', string='Level', domain="[('sl_id', '=', sl_id)]", tracking=True)
    room_id = fields.Many2one('dsl.room', string='Room', domain="[('level_id', '=', level_id)]", tracking=True)
    
    booking_type_id = fields.Many2one(related='allocation_id.booking_type_id', store=True)
    request_type = fields.Selection([
        ('direct', 'Direct'),
        ('online', 'Online'),
    ], string='Request Type', default='direct', tracking=True)
    semester_type_id = fields.Many2one(related='allocation_id.semester_type_id', store=True)
    semester_id = fields.Many2one(related='allocation_id.semester_id', store=True)
    semester_year = fields.Selection(_get_year_selection, related='allocation_id.semester_year', store=True)
    start_date = fields.Date(related='allocation_id.start_date', store=True, string="Original Start Date")
    end_date = fields.Date(related='allocation_id.end_date', store=True, string="Original End Date")

    cancel_date = fields.Datetime(string='Cancellation Date', default=fields.Datetime.now, tracking=True)
    expected_vacating_date = fields.Date(string='Expected Vacating Date', tracking=True)
    cancel_reason_id = fields.Many2one('dsl.cancel.reason', string='Cancel Reason', tracking=True)

    # Greeting Card Fields (Degree Completion & Job/Internee)
    is_greeting_card_applicable = fields.Boolean(
        string='Greeting Card Applicable',
        compute='_compute_greeting_card_info',
        store=True,
    )
    greeting_card_type = fields.Selection([
        ('degree', 'Degree Completion'),
        ('job', 'Internee / Job Issue')
    ], string='Greeting Card Type', compute='_compute_greeting_card_info', store=True)

    stay_duration_bn = fields.Char(string='Stay Duration (Bangla)', compute='_compute_stay_duration_info')
    stay_duration_en = fields.Char(string='Stay Duration (English)', compute='_compute_stay_duration_info')
    check_in_date_formatted = fields.Char(string='Formatted Check-in Date', compute='_compute_stay_duration_info')
    check_out_date_formatted = fields.Char(string='Formatted Check-out Date', compute='_compute_stay_duration_info')

    @api.depends('cancel_reason_id', 'cancel_reason_id.name', 'cancel_reason_id.code', 'cancel_reason_id.greeting_type')
    def _compute_greeting_card_info(self):
        for rec in self:
            card_type = False
            if rec.cancel_reason_id:
                if rec.cancel_reason_id.greeting_type:
                    card_type = rec.cancel_reason_id.greeting_type
                else:
                    name = (rec.cancel_reason_id.name or '').strip().lower()
                    code = (rec.cancel_reason_id.code or '').strip()
                    if 'semester end' in name or 'degree' in name or code == 'CR/2026/0001':
                        card_type = 'degree'
                    elif 'internee' in name or 'job' in name or code == 'CR/2026/0012':
                        card_type = 'job'
            rec.greeting_card_type = card_type
            rec.is_greeting_card_applicable = bool(card_type)

    @api.depends('allocation_id.start_date', 'start_date', 'expected_vacating_date', 'cancel_date')
    def _compute_stay_duration_info(self):
        bn_digits = {'0': '০', '1': '১', '2': '২', '3': '৩', '4': '৪', '5': '৫', '6': '৬', '7': '৭', '8': '৮', '9': '৯'}
        def to_bn(num):
            return ''.join(bn_digits.get(ch, ch) for ch in str(num))

        for rec in self:
            start_d = rec.start_date or (rec.allocation_id and rec.allocation_id.start_date)
            end_d = rec.expected_vacating_date or (rec.cancel_date and fields.Date.to_date(rec.cancel_date))
            
            check_in_str = start_d.strftime('%d %b %Y') if start_d else ''
            check_out_str = end_d.strftime('%d %b %Y') if end_d else ''
            
            rec.check_in_date_formatted = check_in_str
            rec.check_out_date_formatted = check_out_str

            if not start_d or not end_d or start_d > end_d:
                rec.stay_duration_bn = ''
                rec.stay_duration_en = ''
                continue

            delta = relativedelta(end_d, start_d)
            years = delta.years
            months = delta.months
            days = delta.days

            # If 15 days or more, count as extra month
            if days >= 15:
                months += 1
                if months >= 12:
                    years += 1
                    months -= 12

            if years == 0 and months == 0:
                months = 1

            parts_bn = []
            parts_en = []

            if years > 0:
                parts_bn.append(f"{to_bn(years)} বছর")
                parts_en.append(f"{years} {'Year' if years == 1 else 'Years'}")
            if months > 0:
                parts_bn.append(f"{to_bn(months)} মাস")
                parts_en.append(f"{months} {'Month' if months == 1 else 'Months'}")

            rec.stay_duration_bn = " ".join(parts_bn) if parts_bn else f"{to_bn(1)} মাস"
            rec.stay_duration_en = " ".join(parts_en) if parts_en else "1 Month"

    cancel_semester_type_id = fields.Many2one(
        'dsl.semester.type',
        string='Cancellation Semester Type',
        compute='_compute_cancel_semester',
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    cancel_semester_id = fields.Many2one(
        'dsl.semester',
        string='Cancellation Semester',
        domain="[('semester_type_id', '=?', cancel_semester_type_id)]",
        compute='_compute_cancel_semester',
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    cancel_semester_year = fields.Selection(
        _get_year_selection,
        string='Cancellation Year',
        compute='_compute_cancel_semester',
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )

    @api.depends('allocation_id', 'cancel_date', 'expected_vacating_date')
    def _compute_cancel_semester(self):
        MONTH_KEYS = [
            'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december'
        ]
        for rec in self:
            raw_target = rec.expected_vacating_date or rec.cancel_date
            target_date = fields.Date.to_date(raw_target) or fields.Date.context_today(rec)
            target_year = str(target_date.year) if target_date else False

            sem_type = (rec.allocation_id.semester_type_id or
                        rec.student_id.semester_type_id or
                        rec.cancel_semester_type_id)

            matched_sem = False
            matched_year = target_year
            matched_type = sem_type

            # Check if allocation has renewals covering target_date, or latest active renewal
            if rec.allocation_id and rec.allocation_id.renew_ids:
                valid_renews = rec.allocation_id.renew_ids.filtered(
                    lambda r: r.state not in ('cancelled',) and r.semester_id
                )
                if valid_renews:
                    covering = valid_renews.filtered(
                        lambda r: r.start_date and r.end_date and r.start_date <= target_date <= r.end_date
                    )
                    if covering:
                        chosen = covering[0]
                    else:
                        chosen = valid_renews.sorted(lambda r: (r.start_date or date.min, r.id), reverse=True)[0]

                    matched_sem = chosen.semester_id
                    if chosen.semester_year:
                        matched_year = str(chosen.semester_year)
                    if chosen.semester_type_id:
                        matched_type = chosen.semester_type_id

            # If no renewal match, match target_date month with semester calendar
            if not matched_sem and target_date:
                m_idx = target_date.month
                domain = []
                if matched_type:
                    domain.append(('semester_type_id', '=', matched_type.id))
                semesters = self.env['dsl.semester'].search(domain)
                for s in semesters:
                    if s.start_month and s.end_month and s.start_month in MONTH_KEYS and s.end_month in MONTH_KEYS:
                        s_idx = MONTH_KEYS.index(s.start_month) + 1
                        e_idx = MONTH_KEYS.index(s.end_month) + 1
                        if s_idx <= e_idx:
                            if s_idx <= m_idx <= e_idx:
                                matched_sem = s
                                break
                        else:
                            if m_idx >= s_idx or m_idx <= e_idx:
                                matched_sem = s
                                break

            # Fallback to original allocation semester
            if not matched_sem and rec.allocation_id:
                matched_sem = rec.allocation_id.semester_id

            rec.cancel_semester_type_id = matched_type
            rec.cancel_semester_id = matched_sem
            rec.cancel_semester_year = matched_year

    @api.onchange('cancel_semester_type_id')
    def _onchange_cancel_semester_type_id(self):
        if self.cancel_semester_type_id and self.cancel_semester_id:
            if self.cancel_semester_id.semester_type_id != self.cancel_semester_type_id:
                self.cancel_semester_id = False

    state = fields.Selection([
        ('requested', 'Requested'),
        ('submitted', 'Submitted'),
        ('sl_recommended', 'Hall Recommended'),
        ('accounts_recommended', 'Accounts Recommended'),
        ('provost_approved', 'Provost Approved'),
        ('cancelled', 'Cancelled')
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

    note = fields.Text(string='Note', tracking=True)

    # Costing & Payment Due
    total_due = fields.Float(string='Total Due', compute='_compute_total_due', store=True)
    invoice_ids = fields.Many2many('account.move', compute='_compute_invoice_ids')
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    def _check_no_duplicate_active_cancel(self, student_id=False, allocation_id=False, exclude_id=False):
        """Ensure no duplicate active cancellation request is created for the same allocation or student."""
        if self.env.context.get('skip_cancel_notification'):
            return
        if allocation_id:
            domain = [
                ('allocation_id', '=', allocation_id),
                ('state', '!=', 'cancelled'),
            ]
            if exclude_id:
                domain.append(('id', '!=', exclude_id))
            existing = self.sudo().search(domain, limit=1)
            if existing:
                alloc_name = existing.allocation_id.name or str(allocation_id)
                raise UserError(
                    f"A cancellation request ({existing.name}) already exists for allocation {alloc_name}."
                )
        if student_id:
            domain = [
                ('student_id', '=', student_id),
                ('state', 'in', ['requested', 'submitted', 'sl_recommended', 'accounts_recommended']),
            ]
            if exclude_id:
                domain.append(('id', '!=', exclude_id))
            existing = self.sudo().search(domain, limit=1)
            if existing:
                stu_name = existing.student_id.name or str(student_id)
                raise UserError(
                    f"Student {stu_name} already has an active cancellation request ({existing.name})."
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state', 'requested') != 'cancelled':
                self._check_no_duplicate_active_cancel(
                    student_id=vals.get('student_id'),
                    allocation_id=vals.get('allocation_id'),
                )
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.sl.allocation.cancel') or 'New'
            if vals.get('allocation_id'):
                allocation = self.env['dsl.sl.allocation.request'].browse(vals['allocation_id'])
                if allocation:
                    vals.setdefault('sl_id', allocation.sl_id.id)
                    vals.setdefault('level_id', allocation.level_id.id)
                    vals.setdefault('room_id', allocation.room_id.id)
        records = super().create(vals_list)

        # Student is deallocated as soon as a cancellation is created
        for rec in records:
            if rec.allocation_id and rec.allocation_id.state == 'provost_approved':
                rec.allocation_id.state = 'deallocated'
        
        # Trigger email templates
        for rec in records:
            student_template = self.env.ref('dsl_hall_core.email_template_cancel_request_student', raise_if_not_found=False)
            if student_template:
                body = student_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                student_template.send_mail(rec.id, force_send=True)
                
            officer_template = self.env.ref('dsl_hall_core.email_template_cancel_request_officer', raise_if_not_found=False)
            if officer_template:
                body = officer_template._render_field('body_html', [rec.id])[rec.id]
                rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                officer_template.send_mail(rec.id, force_send=True)
                
        return records

    def write(self, vals):
        if 'allocation_id' in vals:
            if vals['allocation_id']:
                allocation = self.env['dsl.sl.allocation.request'].browse(vals['allocation_id'])
                if allocation:
                    vals.setdefault('sl_id', allocation.sl_id.id)
                    vals.setdefault('level_id', allocation.level_id.id)
                    vals.setdefault('room_id', allocation.room_id.id)
            else:
                vals.setdefault('sl_id', False)
                vals.setdefault('level_id', False)
                vals.setdefault('room_id', False)
        res = super().write(vals)
        if 'state' in vals and vals['state'] == 'provost_approved':
            for rec in self:
                user = rec.student_id.user_id if rec.student_id else False
                room = rec.room_id
                if user and room:
                    room.sudo().write({'allocated_user_ids': [(3, user.id)]})
                
                template = False
                if rec.greeting_card_type == 'degree':
                    template = self.env.ref('dsl_hall_core.email_template_cancel_greeting_degree', raise_if_not_found=False)
                elif rec.greeting_card_type == 'job':
                    template = self.env.ref('dsl_hall_core.email_template_cancel_greeting_job', raise_if_not_found=False)
                if not template:
                    template = self.env.ref('dsl_hall_core.email_template_cancel_approve_student', raise_if_not_found=False)
                if template:
                    body = template._render_field('body_html', [rec.id])[rec.id]
                    rec.message_post(body=body, subtype_xmlid='mail.mt_note')
                    template.send_mail(rec.id, force_send=True)
        return res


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
                self._onchange_allocation_id()
        else:
            self.allocation_id = False
            self._onchange_allocation_id()
                    
    @api.onchange('allocation_id')
    def _onchange_allocation_id(self):
        if self.allocation_id:
            if self.student_id != self.allocation_id.student_id:
                self.student_id = self.allocation_id.student_id.id
            self.sl_id = self.allocation_id.sl_id
            self.level_id = self.allocation_id.level_id
            self.room_id = self.allocation_id.room_id
        else:
            self.sl_id = False
            self.level_id = False
            self.room_id = False

    @api.depends('allocation_id', 'allocation_id.total_due', 'allocation_id.renew_ids', 'allocation_id.renew_ids.total_due')
    def _compute_total_due(self):
        for rec in self:
            due = 0.0
            if rec.allocation_id:
                due += rec.allocation_id.total_due
                for renew in rec.allocation_id.renew_ids:
                    due += renew.total_due
            rec.total_due = due

    @api.depends('allocation_id', 'allocation_id.move_ids', 'allocation_id.renew_ids', 'allocation_id.renew_ids.move_ids')
    def _compute_invoice_ids(self):
        for rec in self:
            moves = self.env['account.move']
            if rec.allocation_id:
                moves |= rec.allocation_id.move_ids
                for renew in rec.allocation_id.renew_ids:
                    moves |= renew.move_ids
            rec.invoice_ids = moves

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids)

    def action_view_invoices(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_out_invoice_type")
        action['domain'] = [('id', 'in', self.invoice_ids.ids)]
        action['context'] = {'default_move_type': 'out_invoice'}
        return action

    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def open_sl_recommend_wizard(self):
        self.ensure_one()
        return {
            'name': 'Hall Recommend',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_cancel_id': self.id,
                'default_action_type': 'sl_recommend'
            }
        }

    def open_accounts_recommend_wizard(self):
        self.ensure_one()
        return {
            'name': 'Accounts Recommend',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_cancel_id': self.id,
                'default_action_type': 'accounts_recommend'
            }
        }

    def open_provost_approve_wizard(self):
        self.ensure_one()
        return {
            'name': 'Provost Approve',
            'type': 'ir.actions.act_window',
            'res_model': 'dsl.allocation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_cancel_id': self.id,
                'default_action_type': 'provost_approve'
            }
        }

    def action_sl_recommend(self):
        # Called by wizard
        pass

    def action_accounts_recommend(self):
        # Due confirmation is handled in dsl.allocation.wizard
        pass

    def init(self):
        super().init()
        self.env.cr.execute("""
            UPDATE dsl_sl_allocation_cancel
               SET expected_vacating_date = cancel_date::date,
                   cancel_date = create_date
             WHERE expected_vacating_date IS NULL
               AND cancel_date IS NOT NULL
               AND create_date IS NOT NULL
               AND (request_type = 'online'
                    OR cancel_date::date > (create_date AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Dhaka')::date)
        """)
        self.env.cr.execute("""
            UPDATE dsl_sl_allocation_cancel
               SET cancel_date = create_date
             WHERE create_date IS NOT NULL
               AND cancel_date IS NOT NULL
               AND cancel_date::time = '00:00:00'
               AND (request_type = 'online'
                    OR cancel_date::date = (create_date AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Dhaka')::date)
        """)

    def action_provost_approve(self):
        for rec in self:
            # Update original allocation
            if rec.allocation_id:
                rec.allocation_id.end_date = rec.expected_vacating_date or fields.Date.to_date(rec.cancel_date)

    def action_set_pending(self):
        for rec in self:
            if rec.state in ('provost_approved', 'cancelled'):
                raise UserError("Pending cannot be set after Provost approval or cancellation.")
            rec.is_pending = True

    def action_remove_pending(self):
        self.write({'is_pending': False})

    def action_cancel(self):
        for rec in self:
            if rec.state not in ('requested', 'submitted', 'sl_recommended'):
                raise UserError("Cancellation request can only be cancelled up to the Hall Recommended stage.")
            rec.state = 'cancelled'
            # Cancellation request withdrawn: restore the allocation
            if rec.allocation_id and rec.allocation_id.state == 'deallocated':
                rec.allocation_id.with_context(skip_approval_mail=True).state = 'provost_approved'

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec._check_no_duplicate_active_cancel(
                    student_id=rec.student_id.id,
                    allocation_id=rec.allocation_id.id,
                    exclude_id=rec.id,
                )
                rec.state = 'requested'
                rec.sl_recommend_status = 'pending'
                rec.accounts_recommend_status = 'pending'
                rec.provost_approve_status = 'pending'
