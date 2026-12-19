# -*- coding: utf-8 -*-
import logging
import mimetypes
import traceback
from datetime import date
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, AccessError

_logger = logging.getLogger(__name__)


class DslSlUtilityBill(models.Model):
    _name = 'dsl.sl.utility.bill'
    _description = 'Monthly Utility Bill'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'year desc, month_int desc, id desc'

    name = fields.Char(
        string='Bill Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    # ── Building & Period ──
    sl_id = fields.Many2one(
        'dsl.sl',
        string='Building',
        required=True,
        tracking=True,
        index=True
    )
    month = fields.Selection([
        ('1', 'January'),
        ('2', 'February'),
        ('3', 'March'),
        ('4', 'April'),
        ('5', 'May'),
        ('6', 'June'),
        ('7', 'July'),
        ('8', 'August'),
        ('9', 'September'),
        ('10', 'October'),
        ('11', 'November'),
        ('12', 'December'),
    ], string='Billing Month', required=True, default=lambda self: str(fields.Date.today().month), tracking=True)

    month_name = fields.Char(string='Month Name', compute='_compute_month_name', store=True)
    month_int = fields.Integer(
        string='Month Number',
        compute='_compute_month_name',
        store=True,
        index=True,
        aggregator=False
    )
    year = fields.Integer(
        string='Billing Year',
        required=True,
        default=lambda self: fields.Date.today().year,
        tracking=True,
        aggregator=False
    )
    bill_date = fields.Date(
        string='Bill Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )

    # ── Bill Amounts & Attachment ──
    bill_amount = fields.Float(
        string='Bill This Month (৳)',
        required=True,
        tracking=True,
        digits=(12, 2),
        help='Actual total utility bill amount for this month issued by authority.'
    )
    bill_attachment = fields.Binary(
        string='Bill Copy (Attachment)',
        attachment=True,
        help='Upload scanned copy or photo (JPG, PNG, PDF) of the official utility bill.'
    )
    bill_filename = fields.Char(string='Attachment Name')

    previous_bill_amount = fields.Float(
        string='Previous Bill (৳)',
        compute='_compute_previous_bill_amount',
        store=True,
        readonly=False,
        digits=(12, 2),
        help='Last month bill amount of that building. If no prior bill exists, defaults to the policy Base Amount.'
    )

    # ── Responsible Person ──
    hall_responsible_id = fields.Many2one(
        'res.users',
        string='Hall Responsible',
        tracking=True,
        help='Hall Officer / Supervisor assigned to this building eligible for utility bonus.'
    )

    # ── Vendor & Accounting Integration ──
    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor / Utility Provider',
        tracking=True,
        domain="['|', ('supplier_rank', '>', 0), ('is_company', '=', True)]",
        help='Utility provider / authority issuing the bill (e.g. DESCO, DPDC, WASA, Titas Gas).'
    )
    move_id = fields.Many2one(
        'account.move',
        string='Vendor Bill',
        readonly=True,
        copy=False,
        tracking=True,
        help='Linked Vendor Bill generated in Accounting for this monthly utility bill.'
    )
    vendor_bill_state = fields.Selection(
        related='move_id.state',
        string='Vendor Bill Status',
        readonly=True
    )
    vendor_bill_payment_state = fields.Selection(
        related='move_id.payment_state',
        string='Payment Status',
        readonly=True
    )
    vendor_bill_count = fields.Integer(
        string='Vendor Bill Count',
        compute='_compute_vendor_bill_count'
    )

    def _compute_vendor_bill_count(self):
        for rec in self:
            rec.vendor_bill_count = 1 if rec.move_id else 0

    # ── Applied Policy & Target Parameters ──
    incentive_id = fields.Many2one(
        'dsl.sl.utility.incentive',
        string='Applied Saving Policy',
        compute='_compute_policy_and_baseline',
        store=True,
        readonly=False,
        help='Utility saving incentive policy linked to this building.'
    )
    target_saving_percentage = fields.Float(
        string='Target Saving (%)',
        compute='_compute_policy_and_baseline',
        store=True,
        readonly=False,
        digits=(12, 2)
    )
    bonus_award_percentage = fields.Float(
        string='Award Bonus (%)',
        compute='_compute_policy_and_baseline',
        store=True,
        readonly=False,
        digits=(12, 2)
    )
    base_amount = fields.Float(
        string='Policy Base Amount (৳)',
        compute='_compute_policy_and_baseline',
        store=True,
        readonly=False,
        digits=(12, 2),
        help='Average monthly utility bill baseline for this building. Salary Bonus Benefit (5%) is calculated against this base amount.'
    )

    # ── Savings & Salary Bonus Computation ──
    saving_amount = fields.Float(
        string='Saving Amount (৳)',
        compute='_compute_savings_and_bonus',
        store=True,
        digits=(12, 2)
    )
    saving_percentage = fields.Float(
        string='Saving (%)',
        compute='_compute_savings_and_bonus',
        store=True,
        digits=(12, 2)
    )
    bonus_amount = fields.Float(
        string='Salary Bonus Benefit (৳)',
        compute='_compute_savings_and_bonus',
        store=True,
        digits=(12, 2),
        help='Monthly salary bonus benefit calculated against the Policy Base Amount (e.g. 5% of ৳ 250,000 = ৳ 12,500.00).'
    )
    is_bonus_eligible = fields.Boolean(
        string='Bonus Qualified',
        compute='_compute_savings_and_bonus',
        store=True
    )
    bonus_percentage = fields.Float(
        string='Salary Bonus (%)',
        compute='_compute_savings_and_bonus',
        store=True,
        digits=(12, 2)
    )
    bonus_status = fields.Selection([
        ('eligible', 'Eligible for 5% Salary Bonus'),
        ('standard', 'Standard Usage'),
        ('increased', 'Bill Increased'),
    ], string='Bonus Status', compute='_compute_savings_and_bonus', store=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('feedback', 'Hall Feedback'),
        ('paid', 'Approved / Paid'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    # ── Hall Feedback & Action Plan ──
    feedback_reason = fields.Text(
        string='Reason / Observations',
        tracking=True,
        help='Explanation of consumption changes, equipment issues, or seasonal factors provided by the Hall Responsible.'
    )
    action_plan = fields.Text(
        string='Action Plan',
        tracking=True,
        help='Specific steps and measures to reduce utility consumption for the upcoming month.'
    )
    feedback_user_id = fields.Many2one(
        'res.users',
        string='Feedback Given By',
        readonly=True,
        tracking=True,
        help='User who submitted the feedback and action plan.'
    )
    feedback_date = fields.Datetime(
        string='Feedback Date',
        readonly=True,
        tracking=True
    )
    feedback_status = fields.Selection([
        ('pending', 'Pending Feedback'),
        ('submitted', 'Feedback Submitted'),
    ], string='Feedback Status', default='pending', tracking=True)

    notes = fields.Text(string='Remarks / Notes')

    # ── Level Wise Breakdown ──
    line_ids = fields.One2many(
        'dsl.sl.utility.bill.line',
        'bill_id',
        string='Level Wise Breakdown'
    )
    level_count = fields.Integer(
        string='Total Levels',
        compute='_compute_level_count',
        store=True
    )

    _sql_constraints = [
        ('bill_building_month_year_unique', 'unique(sl_id, year, month)',
         'A utility bill for this building, month, and year already exists!'),
    ]

    # ── Computes & Onchanges ──
    @api.depends('month')
    def _compute_month_name(self):
        month_dict = dict(self._fields['month'].selection)
        for rec in self:
            val = str(rec.month) if rec.month else ''
            rec.month_name = month_dict.get(val, '')
            try:
                rec.month_int = int(val) if val else 0
            except (ValueError, TypeError):
                rec.month_int = 0

    @api.depends('line_ids')
    def _compute_level_count(self):
        for rec in self:
            rec.level_count = len(rec.line_ids)

    @api.depends('sl_id')
    def _compute_policy_and_baseline(self):
        for rec in self:
            if rec.sl_id:
                incentive = self.env['dsl.sl.utility.incentive'].get_incentive_for_building(rec.sl_id.id)
                if incentive:
                    rec.incentive_id = incentive.id
                    rec.target_saving_percentage = incentive.saving_percentage or 20.0
                    rec.bonus_award_percentage = incentive.bonus_percentage or 5.0
                    rec.base_amount = incentive.base_amount or 250000.0
                else:
                    rec.incentive_id = False
                    rec.target_saving_percentage = 20.0
                    rec.bonus_award_percentage = 5.0
                    rec.base_amount = 250000.0
            else:
                rec.incentive_id = False
                rec.target_saving_percentage = 20.0
                rec.bonus_award_percentage = 5.0
                rec.base_amount = 250000.0

    @api.depends('sl_id', 'month', 'year', 'base_amount')
    def _compute_previous_bill_amount(self):
        for rec in self:
            fallback = rec.base_amount or 250000.0
            if rec.sl_id and rec.month and rec.year:
                try:
                    m_int = int(rec.month)
                except (ValueError, TypeError):
                    m_int = 1
                prev_m = 12 if m_int == 1 else m_int - 1
                prev_y = (rec.year - 1) if m_int == 1 else (rec.year or fields.Date.today().year)

                domain = [
                    ('sl_id', '=', rec.sl_id.id),
                    ('month', '=', str(prev_m)),
                    ('year', '=', prev_y),
                    ('state', '!=', 'cancel'),
                ]
                if rec.id:
                    domain.append(('id', '!=', rec.id))
                prev_bill = self.search(domain, limit=1)
                if prev_bill and prev_bill.bill_amount > 0:
                    rec.previous_bill_amount = prev_bill.bill_amount
                else:
                    rec.previous_bill_amount = fallback
            else:
                rec.previous_bill_amount = fallback

    @api.onchange('sl_id', 'month', 'year')
    def _onchange_sl_id_and_period(self):
        if not self.sl_id:
            return

        # 1. Auto-assign Hall Responsible from building officers/provosts
        if self.sl_id.responsible_sl_officer_ids:
            self.hall_responsible_id = self.sl_id.responsible_sl_officer_ids[0].id
        elif self.sl_id.responsible_provost_ids:
            self.hall_responsible_id = self.sl_id.responsible_provost_ids[0].id

        # 2. Refresh policy values and baseline in active form
        incentive = self.env['dsl.sl.utility.incentive'].get_incentive_for_building(self.sl_id.id)
        if incentive:
            self.incentive_id = incentive.id
            self.target_saving_percentage = incentive.saving_percentage or 20.0
            self.bonus_award_percentage = incentive.bonus_percentage or 5.0
            self.base_amount = incentive.base_amount or 250000.0
        else:
            self.incentive_id = False
            self.target_saving_percentage = 20.0
            self.bonus_award_percentage = 5.0
            self.base_amount = 250000.0

        # 3. Look up last month's bill for this building
        if self.month and self.year:
            try:
                m_int = int(self.month)
            except (ValueError, TypeError):
                m_int = 1
            prev_m = 12 if m_int == 1 else m_int - 1
            prev_y = self.year - 1 if m_int == 1 else self.year

            prev_bill = self.search([
                ('id', '!=', self._origin.id if self._origin else 0),
                ('sl_id', '=', self.sl_id.id),
                ('month', '=', str(prev_m)),
                ('year', '=', prev_y),
                ('state', '!=', 'cancel'),
            ], limit=1)

            if prev_bill and prev_bill.bill_amount > 0:
                self.previous_bill_amount = prev_bill.bill_amount
            else:
                self.previous_bill_amount = self.base_amount or 250000.0

        # 4. Auto-generate Level Wise lines for all levels in this building
        self._populate_level_lines()

    @api.onchange('bill_amount')
    def _onchange_bill_amount(self):
        if self.line_ids and self.bill_amount >= 0:
            n_levels = len(self.line_ids)
            if n_levels > 0:
                share_amount = round(self.bill_amount / n_levels, 2)
                prev_baseline = self.previous_bill_amount or self.base_amount or 250000.0
                prev_share = round(prev_baseline / n_levels, 2) if prev_baseline else 0.0
                for line in self.line_ids:
                    line.level_bill_amount = share_amount
                    if not line.previous_level_bill or line.previous_level_bill <= 0:
                        line.previous_level_bill = prev_share

    def _populate_level_lines(self):
        """Generates level lines based on the building's levels."""
        if not self.sl_id or not self.sl_id.level_ids:
            self.line_ids = [(5, 0, 0)]
            return

        levels = self.sl_id.level_ids
        n_levels = len(levels)
        share_amount = round(self.bill_amount / n_levels, 2) if self.bill_amount and n_levels else 0.0
        prev_baseline = self.previous_bill_amount or self.base_amount or 250000.0
        prev_share = round(prev_baseline / n_levels, 2) if prev_baseline and n_levels else 0.0

        lines = []
        for lvl in levels:
            resp_ids = []
            if hasattr(lvl, 'utility_responsible_user_ids') and lvl.utility_responsible_user_ids:
                resp_ids = lvl.utility_responsible_user_ids.ids
            elif hasattr(lvl, 'utility_reponsible_usres') and lvl.utility_reponsible_usres:
                resp_ids = lvl.utility_reponsible_usres.ids
            elif hasattr(lvl, 'complain_responsible_user_ids') and lvl.complain_responsible_user_ids:
                resp_ids = lvl.complain_responsible_user_ids.ids

            lines.append((0, 0, {
                'level_id': lvl.id,
                'responsible_user_ids': [(6, 0, resp_ids)],
                'responsible_user_id': resp_ids[0] if resp_ids else False,
                'level_bill_amount': share_amount,
                'previous_level_bill': prev_share,
            }))

        self.line_ids = [(5, 0, 0)] + lines

    @api.depends('bill_amount', 'previous_bill_amount', 'base_amount', 'target_saving_percentage', 'bonus_award_percentage')
    def _compute_savings_and_bonus(self):
        for rec in self:
            prev = rec.previous_bill_amount or rec.base_amount or 250000.0
            curr = rec.bill_amount or 0.0
            target = rec.target_saving_percentage or 20.0
            bonus_pct = rec.bonus_award_percentage or 5.0
            base_amt = rec.base_amount or 250000.0

            if curr > 0 and prev > 0:
                rec.saving_amount = prev - curr
                rec.saving_percentage = (rec.saving_amount / prev) * 100.0
            else:
                rec.saving_amount = 0.0
                rec.saving_percentage = 0.0

            if curr > 0 and rec.saving_percentage >= target:
                rec.is_bonus_eligible = True
                rec.bonus_percentage = bonus_pct
                rec.bonus_status = 'eligible'
                # Salary Bonus Benefit (5%) is calculated against base_amount
                rec.bonus_amount = round((base_amt * bonus_pct) / 100.0, 2)
            elif curr > 0 and rec.saving_amount < 0:
                rec.is_bonus_eligible = False
                rec.bonus_percentage = 0.0
                rec.bonus_status = 'increased'
                rec.bonus_amount = 0.0
            else:
                rec.is_bonus_eligible = False
                rec.bonus_percentage = 0.0
                rec.bonus_status = 'standard'
                rec.bonus_amount = 0.0

    # ── CRUD & Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dsl.sl.utility.bill') or 'New'
            # Strip falsy/zero values for computed policy/baseline fields so @api.depends computes them accurately
            for comp_field in ('incentive_id', 'target_saving_percentage', 'bonus_award_percentage', 'base_amount', 'previous_bill_amount'):
                if comp_field in vals and not vals.get(comp_field):
                    vals.pop(comp_field, None)
        records = super().create(vals_list)
        # Ensure policy, baseline, and level lines exist if not passed
        for rec in records:
            if not rec.base_amount or rec.base_amount <= 0:
                rec._compute_policy_and_baseline()
            if not rec.previous_bill_amount or rec.previous_bill_amount <= 0:
                rec._compute_previous_bill_amount()
            if not rec.line_ids and rec.sl_id and rec.sl_id.level_ids:
                rec._populate_level_lines()
        return records

    def unlink(self):
        bill_info = ", ".join(f"{r.name} (ID={r.id}, Building={r.sl_id.name}, State={r.state})" for r in self)
        caller_stack = "".join(traceback.format_stack(limit=6))
        _logger.warning(
            "UNLINK attempt on dsl.sl.utility.bill by user '%s' (uid=%s): [%s]\nCaller stack:\n%s",
            self.env.user.name,
            self.env.uid,
            bill_info,
            caller_stack,
        )
        for rec in self:
            if rec.move_id:
                raise ValidationError(
                    _("You cannot delete Utility Bill '%s' because it is linked to Vendor Bill '%s'.")
                    % (rec.name, rec.move_id.name)
                )
            if rec.state != 'cancel':
                raise ValidationError(
                    _("You cannot delete Monthly Utility Bill '%s' while it is in '%s' status.\n"
                      "To protect utility billing history, please cancel the bill first.")
                    % (rec.name, dict(self._fields['state'].selection).get(rec.state, rec.state))
                )
        if not self.env.is_admin():
            raise AccessError(
                _("Only System Administrators are allowed to permanently delete cancelled utility bills.")
            )
        return super().unlink()

    # ── Workflow Actions ──
    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_request_feedback(self):
        self.ensure_one()
        self.write({
            'state': 'feedback',
            'feedback_status': 'pending',
        })
        resp_name = self.hall_responsible_id.name if self.hall_responsible_id else _('Hall Responsible')
        self.message_post(body=_("Audit confirmed. Hall Feedback requested from <b>%s</b>. Please review the bill copy and submit your Reason and Action Plan.") % resp_name)

    def action_submit_feedback(self):
        self.ensure_one()
        if not self.feedback_reason or not self.feedback_reason.strip():
            raise ValidationError(_("Please provide the Reason / Observations before submitting feedback."))
        if not self.action_plan or not self.action_plan.strip():
            raise ValidationError(_("Please provide the Action Plan before submitting feedback."))

        self.write({
            'feedback_user_id': self.env.user.id,
            'feedback_date': fields.Datetime.now(),
            'feedback_status': 'submitted',
        })
        msg = _("<b>Hall Feedback Submitted</b> by %s.<br/><b>Reason / Observations:</b><br/>%s<br/><br/><b>Action Plan:</b><br/>%s") % (
            self.env.user.name,
            self.feedback_reason.replace('\n', '<br/>'),
            self.action_plan.replace('\n', '<br/>')
        )
        self.message_post(body=msg)

    @api.model
    def submit_feedback_modal(self, bill_id, reason, action_plan):
        try:
            bill = self.browse(bill_id)
            if not bill.exists():
                return {'success': False, 'error': _('Bill record not found.')}
            user = self.env.user
            is_accountant = user.has_group('dsl_sl_utility.group_utility_accountant') or user._is_admin()
            if not is_accountant:
                is_assigned = (
                    bill.hall_responsible_id.id == user.id or
                    user.id in bill.sl_id.responsible_sl_officer_ids.ids or
                    user.id in bill.sl_id.responsible_provost_ids.ids or
                    user.id in bill.sl_id.level_ids.utility_responsible_user_ids.ids or
                    user.id in bill.line_ids.responsible_user_ids.ids
                )
                if not is_assigned:
                    return {'success': False, 'error': _('You are not authorized to submit feedback for this hall.')}
        except AccessError:
            return {'success': False, 'error': _('You are not authorized to access or submit feedback for this bill.')}

        if not reason or not reason.strip():
            return {'success': False, 'error': _('Please enter the Reason / Consumption Factors before submitting.')}
        if not action_plan or not action_plan.strip():
            return {'success': False, 'error': _('Please enter the Energy Conservation Action Plan before submitting.')}
        bill.write({
            'feedback_reason': reason.strip(),
            'action_plan': action_plan.strip(),
        })
        bill.action_submit_feedback()
        return {
            'success': True,
            'message': _('Hall feedback submitted successfully!'),
            'feedback_user_name': bill.feedback_user_id.name or '',
            'feedback_date': bill.feedback_date.strftime('%d %b %Y, %I:%M %p') if bill.feedback_date else '',
        }

    @api.model
    def approve_bill_modal(self, bill_id):
        user = self.env.user
        if not (user.has_group('dsl_sl_utility.group_utility_accountant') or user._is_admin()):
            return {'success': False, 'error': _('Only utility accountants can approve bills.')}
        try:
            bill = self.browse(bill_id)
            if not bill.exists():
                return {'success': False, 'error': _('Bill record not found.')}
            bill.action_paid()
            return {'success': True, 'message': _('Bill approved and marked as Paid successfully!')}
        except AccessError:
            return {'success': False, 'error': _('You are not authorized to approve this bill.')}

    def action_paid(self):
        self.write({'state': 'paid'})

    def action_cancel(self):
        for rec in self:
            if rec.move_id and rec.move_id.state != 'cancel':
                raise ValidationError(
                    _("Cannot cancel Utility Bill '%s' while linked Vendor Bill '%s' is active. Please cancel the Vendor Bill first.")
                    % (rec.name, rec.move_id.name)
                )
        self.write({'state': 'cancel'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_create_vendor_bill(self):
        self.ensure_one()
        if self.move_id:
            raise ValidationError(_("A Vendor Bill (%s) has already been created for this utility bill.") % self.move_id.name)

        if not self.partner_id:
            raise ValidationError(_("Please select a Vendor / Utility Provider before generating the vendor bill."))

        if self.bill_amount <= 0:
            raise ValidationError(_("Bill amount must be greater than zero to generate a vendor bill."))

        # Building-wise single invoice line
        line_name = f"Utility Bill: {self.sl_id.name} ({self.month_name} {self.year})"
        invoice_lines = [(0, 0, {
            'name': line_name,
            'quantity': 1.0,
            'price_unit': self.bill_amount,
        })]

        move_vals = {
            'move_type': 'in_invoice',
            'partner_id': self.partner_id.id,
            'invoice_date': self.bill_date or fields.Date.context_today(self),
            'date': self.bill_date or fields.Date.context_today(self),
            'ref': f"{self.sl_id.name} - {self.month_name} {self.year}",
            'utility_bill_id': self.id,
            'invoice_line_ids': invoice_lines,
        }

        move = self.env['account.move'].create(move_vals)
        self.move_id = move.id

        # Attach official bill copy if available
        if self.bill_attachment:
            filename = self.bill_filename or f"Bill_{self.sl_id.name}_{self.month_name}_{self.year}.jpg"
            guessed_mime, _ = mimetypes.guess_type(filename)
            self.env['ir.attachment'].create({
                'name': filename,
                'type': 'binary',
                'datas': self.bill_attachment,
                'res_model': 'account.move',
                'res_id': move.id,
                'mimetype': guessed_mime or 'application/octet-stream',
            })

        return {
            'name': _('Vendor Bill'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': move.id,
            'target': 'current',
        }

    def action_view_vendor_bill(self):
        self.ensure_one()
        if not self.move_id:
            return
        return {
            'name': _('Vendor Bill'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.move_id.id,
            'target': 'current',
        }


class DslSlUtilityBillLine(models.Model):
    _name = 'dsl.sl.utility.bill.line'
    _description = 'Level Wise Utility Bill Breakdown'
    _order = 'bill_id, level_id'

    bill_id = fields.Many2one(
        'dsl.sl.utility.bill',
        string='Bill',
        required=True,
        ondelete='cascade'
    )
    level_id = fields.Many2one(
        'dsl.level',
        string='Level / Floor',
        required=True
    )
    responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_utility_bill_line_user_rel',
        'line_id',
        'user_id',
        string='Level Responsible',
        help='Staff / Officers assigned to this level eligible for utility bonus.'
    )
    responsible_user_id = fields.Many2one(
        'res.users',
        string='Level Responsible (Primary)',
        compute='_compute_responsible_user_id',
        store=True,
        readonly=False,
        help='Primary staff / officer assigned to this level eligible for utility bonus.'
    )

    @api.depends('responsible_user_ids')
    def _compute_responsible_user_id(self):
        for rec in self:
            if rec.responsible_user_ids:
                rec.responsible_user_id = rec.responsible_user_ids[0].id
            elif not rec.responsible_user_id:
                rec.responsible_user_id = False
    level_bill_amount = fields.Float(
        string='Level Bill (৳)',
        required=True,
        digits=(12, 2),
        help='Calculated share of the monthly bill for this level (e.g. ৳ 50,000).'
    )
    previous_level_bill = fields.Float(
        string='Previous Level Bill (৳)',
        digits=(12, 2),
        help='Previous month share or baseline share for this level.'
    )
    saving_amount = fields.Float(
        string='Saving (৳)',
        compute='_compute_level_saving',
        store=True,
        digits=(12, 2)
    )
    saving_percentage = fields.Float(
        string='Saving (%)',
        compute='_compute_level_saving',
        store=True,
        digits=(12, 2)
    )
    is_bonus_eligible = fields.Boolean(
        string='Bonus Qualified',
        compute='_compute_level_saving',
        store=True
    )
    bonus_percentage = fields.Float(
        string='Bonus (%)',
        compute='_compute_level_saving',
        store=True,
        digits=(12, 2)
    )
    bonus_amount = fields.Float(
        string='Bonus Benefit (৳)',
        compute='_compute_level_saving',
        store=True,
        digits=(12, 2),
        help='Calculated salary bonus benefit amount for this level.'
    )
    bonus_status = fields.Selection([
        ('eligible', 'Eligible (+5% Bonus)'),
        ('standard', 'Normal Usage'),
        ('increased', 'Bill Increased'),
    ], string='Status', compute='_compute_level_saving', store=True)

    note = fields.Char(string='Remarks')

    @api.depends('level_bill_amount', 'previous_level_bill', 'bill_id.target_saving_percentage', 'bill_id.bonus_award_percentage', 'bill_id.base_amount')
    def _compute_level_saving(self):
        for rec in self:
            prev = rec.previous_level_bill or 0.0
            curr = rec.level_bill_amount or 0.0

            if prev > 0 and curr > 0:
                rec.saving_amount = prev - curr
                rec.saving_percentage = (rec.saving_amount / prev) * 100.0
            else:
                rec.saving_amount = 0.0
                rec.saving_percentage = 0.0

            target = rec.bill_id.target_saving_percentage if rec.bill_id else 20.0
            bonus_pct = rec.bill_id.bonus_award_percentage if rec.bill_id else 5.0
            base_amt = rec.bill_id.base_amount if rec.bill_id else 250000.0
            n_levels = len(rec.bill_id.line_ids) if (rec.bill_id and rec.bill_id.line_ids) else 1
            level_base = (base_amt / n_levels) if n_levels > 0 else base_amt

            if curr > 0 and rec.saving_percentage >= target:
                rec.is_bonus_eligible = True
                rec.bonus_percentage = bonus_pct
                rec.bonus_status = 'eligible'
                rec.bonus_amount = round((level_base * bonus_pct) / 100.0, 2)
            elif curr > 0 and rec.saving_amount < 0:
                rec.is_bonus_eligible = False
                rec.bonus_percentage = 0.0
                rec.bonus_status = 'increased'
                rec.bonus_amount = 0.0
            else:
                rec.is_bonus_eligible = False
                rec.bonus_percentage = 0.0
                rec.bonus_status = 'standard'
                rec.bonus_amount = 0.0

