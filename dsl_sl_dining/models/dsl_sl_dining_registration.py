# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date, datetime
import calendar


class DslSlDiningRegistration(models.Model):
    _name = 'dsl.sl.dining.registration'
    _description = 'Dining Registration'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ── Basic Fields ──
    name = fields.Char(
        string='Reference',
        compute='_compute_name',
        store=True,
        readonly=True,
    )
    code = fields.Char(string='Code', readonly=True, copy=False, default='New')
    registration_no = fields.Char(
        string='Registration No',
        readonly=True,
        copy=False,
        default='New',
        help='Auto-generated registration number (e.g. DN0001)',
    )
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Note')

    # ── User / Partner ──
    user_id = fields.Many2one(
        'res.users',
        string='User',
        required=True,
        tracking=True,
        ondelete='restrict',
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        compute='_compute_partner_id',
        store=True,
    )
    mobile = fields.Char(string='Mobile', tracking=True)
    email = fields.Char(string='Email', tracking=True)
    nid_no = fields.Char(string='NID No', tracking=True)
    nid_file = fields.Binary(string='NID File')

    # ── Lines ──
    line_ids = fields.One2many(
        'dsl.sl.dining.registration.line',
        'parent_id',
        string='Session Lines',
    )

    # ── State ──
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
        ('recommend', 'Recommended'),
        ('approve', 'Approved'),
        ('register', 'Registered'),
        ('cancel_request', 'Cancellation Requested'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)
    registration_type = fields.Selection([
        ('direct', 'Direct'),
        ('online', 'Online'),
    ], string='Registration Type', default='direct', tracking=True)

    # ── SL Type & Location ──
    sl_type_id = fields.Many2one(
        'dsl.sl.type',
        string='SL Type',
        required=True,
        tracking=True,
        ondelete='restrict',
    )
    sl_search_code = fields.Char(related='sl_type_id.search_code', store=False)
    building_id = fields.Many2one('dsl.sl', string='Building', readonly=True, tracking=True)
    level_id = fields.Many2one('dsl.level', string='Level', readonly=True, tracking=True)
    room_id = fields.Many2one('dsl.room', string='Room', readonly=True, tracking=True)

    # ── Multi-Level Approval ──
    is_allocate_approver = fields.Boolean(
        string='Is Approver',
        compute='_compute_is_allocate_approver',
        tracking=True,
    )
    allocate_approve_id = fields.Many2one(
        'multi.approval',
        string='Approve By',
        tracking=True,
        copy=False,
    )
    allocate_approved_date = fields.Datetime(string='Approve Date', tracking=True)
    allocate_approve_type_id = fields.Many2one(
        'multi.approval.type',
        string='Approve Type',
    )
    allocate_approve_line_ids = fields.One2many(
        related='allocate_approve_id.line_ids',
        string='Approve Lines',
        tracking=True,
    )

    # ── Dining Orders ──
    dining_order_ids = fields.Many2many(
        'dsl.sl.dining.order',
        'dsl_sl_dining_registration_order_rel',
        'registration_id',
        'order_id',
        string='Dining Orders',
        copy=False,
    )

    # ── Invoicing ──
    move_ids = fields.One2many('account.move', 'dining_registration_id', string='Invoices')
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    # ── Monthly Cron ──
    cron_id = fields.Many2one(
        'ir.cron',
        string='Monthly Invoice Cron',
        readonly=True,
        copy=False,
        ondelete='set null',
    )
    cron_count = fields.Integer(
        string='Cron',
        compute='_compute_cron_count',
    )

    # ── Hold ──
    is_hold = fields.Boolean(
        string='On Hold',
        default=False,
        tracking=True,
        help='When on hold, this registration is excluded from the monthly invoice cron.',
    )

    # ── Computed ──
    @api.depends('user_id')
    def _compute_name(self):
        for rec in self:
            rec.name = rec.user_id.name if rec.user_id else 'New'

    @api.depends('user_id')
    def _compute_partner_id(self):
        for rec in self:
            rec.partner_id = rec.user_id.partner_id if rec.user_id else False

    @api.depends('sl_type_id', 'sl_type_id.responsible_user_ids')
    def _compute_is_allocate_approver(self):
        for rec in self:
            rec.is_allocate_approver = (
                self.env.user in rec.sl_type_id.responsible_user_ids
            )

    @api.depends('move_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.move_ids)

    def _compute_cron_count(self):
        for rec in self:
            rec.cron_count = 1 if rec.cron_id else 0

    # ── Onchange ──
    @api.onchange('user_id')
    def _onchange_user_id(self):
        """Auto-fill mobile, email, and room details when user changes."""
        if self.user_id:
            partner = self.user_id.partner_id
            self.mobile = partner.mobile or partner.phone or ''
            self.email = partner.email or ''
            # Search for allocated room
            room = self.env['dsl.room'].search([
                ('allocated_user_ids', 'in', [self.user_id.id])
            ], limit=1)
            if room:
                self.room_id = room
                self.level_id = room.level_id
                self.building_id = room.sl_id
                self.sl_type_id = room.sl_id.sl_type_id
            else:
                self.room_id = False
                self.level_id = False
                self.building_id = False
        else:
            self.mobile = False
            self.email = False
            self.room_id = False
            self.level_id = False
            self.building_id = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.mobile = self.partner_id.mobile or self.partner_id.phone or ''
            self.email = self.partner_id.email or ''

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.registration') or 'New')
            if vals.get('registration_no', 'New') == 'New':
                vals['registration_no'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.dining.registration.no') or 'New')
        return super().create(vals_list)

    # ── Duplicate Guard ──
    def _check_duplicate_registration(self):
        """Ensure user does not have a non-cancelled registration for the same SL type."""
        for rec in self:
            existing = self.search([
                ('user_id', '=', rec.user_id.id),
                ('sl_type_id', '=', rec.sl_type_id.id),
                ('state', '!=', 'cancel'),
                ('id', '!=', rec.id),
            ], limit=1)
            if existing:
                raise UserError(
                    f"User '{rec.user_id.name}' already has an active dining registration "
                    f"({existing.code}). Please cancel it first before creating a new one."
                )

    # ── State Actions ──
    def action_submit(self):
        for rec in self:
            self._check_duplicate_registration()
            rec.state = 'submit'
            rec._create_registration_invoice()

    def action_recommend(self):
        for rec in self:
            if self.env.user not in rec.sl_type_id.responsible_user_ids:
                raise UserError('Only responsible users of the SL Type can recommend.')
            rec.state = 'recommend'

    def action_approve(self):
        for rec in self:
            if self.env.user not in rec.sl_type_id.responsible_user_ids:
                raise UserError('Only responsible users of the SL Type can approve.')
            rec.write({
                'state': 'approve',
                'allocate_approved_date': fields.Datetime.now(),
            })

    def action_register(self):
        """Mark as registered, add user to sessions, create monthly invoice cron, and set total_meal."""
        today = date.today()
        year, month = today.year, today.month
        _, days_in_month = calendar.monthrange(year, month)

        for rec in self:
            rec.state = 'register'
            for line in rec.line_ids:
                if line.session_id:
                    line.session_id.sudo().write({
                        'allow_user_ids': [(4, rec.user_id.id)],
                    })
                    # ── Compute working days for this month ──
                    off_wdays = line.session_id._get_off_weekdays()
                    working_days = sum(
                        1 for d in range(1, days_in_month + 1)
                        if date(year, month, d).weekday() not in off_wdays
                    )
                    line.sudo().write({'total_meal': working_days})
            rec._create_monthly_cron()


    def action_cancel(self):
        """Cancel, remove user from sessions, and deactivate monthly cron."""
        for rec in self:
            for line in rec.line_ids:
                if line.session_id and rec.user_id in line.session_id.allow_user_ids:
                    line.session_id.sudo().write({
                        'allow_user_ids': [(3, rec.user_id.id)],
                    })
            if rec.cron_id:
                rec.cron_id.sudo().write({'active': False})
            rec.state = 'cancel'

    def action_hold(self):
        for rec in self:
            rec.is_hold = True

    def action_unhold(self):
        for rec in self:
            rec.is_hold = False

    def action_cancel_request(self):
        """Portal or admin: request cancellation (requires admin approval)."""
        for rec in self:
            if rec.state != 'register':
                raise UserError('Only registered applications can request cancellation.')
            rec.state = 'cancel_request'

    def action_reject_cancel(self):
        """Admin rejects the portal cancel request — revert to register."""
        for rec in self:
            rec.state = 'register'

    def action_approve_cancel(self):
        """Admin approves the portal cancel request — fully cancel."""
        self.action_cancel()

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_view_cron(self):
        self.ensure_one()
        if not self.cron_id:
            raise UserError('No monthly invoice cron linked to this registration.')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Monthly Invoice Cron',
            'res_model': 'ir.cron',
            'res_id': self.cron_id.id,
            'view_mode': 'form',
        }

    def _create_monthly_cron(self):
        """Create a per-registration ir.cron that runs on the 1st of every month."""
        for rec in self:
            if rec.cron_id:
                rec.cron_id.sudo().write({'active': True})
                continue
            model_id = self.env['ir.model'].sudo().search(
                [('model', '=', 'dsl.sl.dining.registration')], limit=1
            )
            cron = self.env['ir.cron'].sudo().create({
                'name': f'Dining Monthly Invoice — {rec.code} ({rec.user_id.name})',
                'model_id': model_id.id,
                'state': 'code',
                'code': f'model.browse({rec.id})._run_monthly_invoice()',
                'interval_number': 1,
                'interval_type': 'months',
                'active': True,
                'nextcall': fields.Datetime.now().replace(
                    day=1, hour=6, minute=0, second=0
                ),
            })
            rec.cron_id = cron

    def _run_monthly_invoice(self):
        """
        Called by the per-registration monthly cron on the 1st of each month.
        Creates one invoice covering:
          - Base meal rate per active session line
            * Fixed:      menu total_meal_rate (as before)
            * Changeable: sum of (order.total_meal * (meal_cost + menu.total_profit))
                          for all orders in the previous month for that session
          - + Guest meals (approved, in previous month)
          - - Meal offs  (approved, in previous month)
          - - Subsidy deduction (if session.allow_subsidy is True)
        """
        today = date.today()
        # Invoice covers the PREVIOUS month
        if today.month == 1:
            inv_year, inv_month = today.year - 1, 12
        else:
            inv_year, inv_month = today.year, today.month - 1
        days_in_month = calendar.monthrange(inv_year, inv_month)[1]
        month_start = date(inv_year, inv_month, 1)
        month_end   = date(inv_year, inv_month, days_in_month)

        # ── Subsidy product from config ──
        ICP = self.env['ir.config_parameter'].sudo()
        subsidy_product_id = int(ICP.get_param('dsl_sl_dining.subsidy_product_id', 0))
        subsidy_product = (
            self.env['product.product'].browse(subsidy_product_id)
            if subsidy_product_id else None
        )

        for rec in self:
            if rec.state != 'register' or rec.is_hold:
                continue
            if not rec.partner_id:
                continue

            sl_type = rec.sl_type_id
            product = sl_type.dining_meal_product_id
            if not product:
                continue

            invoice_lines = []

            for line in rec.line_ids.filtered(lambda l: not l.is_cancelled):
                session    = line.session_id
                daily_rate = 0.0

                # ── Agreement: Fixed vs Changeable ──
                if session and session.agreement_type == 'changeable':
                    # Calculate from actual orders in the previous month
                    orders_in_month = rec.dining_order_ids.filtered(
                        lambda o: o.date and o.session_id == session and (
                            month_start
                            <= (o.date.date() if hasattr(o.date, 'date') else o.date)
                            <= month_end
                        )
                    )
                    meal_rate = sum(
                        o.total_meal * (
                            o.meal_cost + (o.menu_id.total_profit if o.menu_id else 0.0)
                        )
                        for o in orders_in_month
                    )
                    # daily_rate for guest/meal-off: total / days
                    daily_rate = meal_rate / days_in_month if days_in_month else meal_rate
                    order_count = len(orders_in_month)
                else:
                    # Fixed: use menu meal rate
                    meal_rate  = line.amount  # total_meal_rate
                    daily_rate = meal_rate / days_in_month if days_in_month else meal_rate
                    order_count = days_in_month

                # previous_month_balance =

                # ── Base line ──
                invoice_lines.append((0, 0, {
                    'product_id': product.id,
                    'name': (
                        f'Monthly Meal — {session.name if session else "Session"} '
                        f'({inv_month:02d}/{inv_year}) '
                        f'[{session.agreement_type.title() if session else "Fixed"}]'
                    ),
                    'quantity': 1,
                    'price_unit': meal_rate,
                    'tax_ids': [(5, 0, 0)],
                }))

                # ── Guest meal additions ──
                guest_meals = self.env['dsl.sl.dining.guest.meal'].search([
                    ('application_id', '=', rec.id),
                    ('session_id', '=', session.id if session else False),
                    ('state', '=', 'approve'),
                    ('date', '>=', month_start),
                    ('date', '<=', month_end),
                ])
                for gm in guest_meals:
                    if gm.no_of_guest:
                        invoice_lines.append((0, 0, {
                            'product_id': product.id,
                            'name': (
                                f'Guest Meal — {gm.no_of_guest} guest(s) '
                                f'on {gm.date} ({session.name if session else ""})'
                            ),
                            'quantity': gm.no_of_guest,
                            'price_unit': daily_rate,
                            'tax_ids': [(5, 0, 0)],
                        }))

                # ── Meal off deductions ──
                meal_offs = self.env['dsl.sl.dining.meal.off'].search([
                    ('application_id', '=', rec.id),
                    ('session_id', '=', session.id if session else False),
                    ('state', '=', 'approve'),
                    ('date', '>=', month_start),
                    ('date', '<=', month_end),
                ])
                for mo in meal_offs:
                    invoice_lines.append((0, 0, {
                        'product_id': product.id,
                        'name': (
                            f'Meal Off Deduction — {mo.date} '
                            f'({session.name if session else ""})'
                        ),
                        'quantity': 1,
                        'price_unit': -daily_rate,
                        'tax_ids': [(5, 0, 0)],
                    }))

                # ── Subsidy deduction ──
                if session and session.allow_subsidy and subsidy_product and session.subsidy_amount:
                    if session.subsidy_type == 'monthly':
                        sub_qty   = 1
                        sub_price = -session.subsidy_amount
                        sub_label = f'Monthly Subsidy — {session.name}'
                    else:  # daily
                        sub_qty   = order_count
                        sub_price = -session.subsidy_amount
                        sub_label = f'Daily Subsidy ({order_count} days) — {session.name}'

                    invoice_lines.append((0, 0, {
                        'product_id': subsidy_product.id,
                        'name': sub_label,
                        'quantity': sub_qty,
                        'price_unit': sub_price,
                        'tax_ids': [(5, 0, 0)],
                    }))

            if not invoice_lines:
                continue

            self.env['account.move'].sudo().create({
                'partner_id': rec.partner_id.id,
                'move_type': 'out_invoice',
                'dining_registration_id': rec.id,
                'invoice_date': today,
                'invoice_line_ids': invoice_lines,
            }).action_post()

        # ── Advance nextcall to 1st of next month (supports Run Manually) ──
        for rec in self:
            if rec.cron_id:
                next_month = (today.replace(day=1).replace(
                    month=today.month % 12 + 1,
                    year=today.year + (1 if today.month == 12 else 0)
                ))
                rec.cron_id.sudo().write({
                    'nextcall': datetime(next_month.year, next_month.month, 1, 6, 0, 0)
                })

    # ── Invoice ──
    def _create_registration_invoice(self):
        """Create invoice on submit: 1 line for registration fee + 1 line per session line."""

        # ── Subsidy product from config ──
        ICP = self.env['ir.config_parameter'].sudo()
        subsidy_product_id = int(ICP.get_param('dsl_sl_dining.subsidy_product_id', 0))
        subsidy_product = (
            self.env['product.product'].browse(subsidy_product_id)
            if subsidy_product_id else None
        )
        for rec in self:
            if not rec.partner_id:
                raise UserError("No partner linked to the user. Cannot create invoice.")
            sl_type = rec.sl_type_id
            lines = []

            # Registration fee line
            if sl_type.dining_registration_product_id and sl_type.dining_registration_fee:
                lines.append((0, 0, {
                    'product_id': sl_type.dining_registration_product_id.id,
                    'name': 'Dining Registration Fee',
                    'quantity': 1,
                    'price_unit': sl_type.dining_registration_fee,
                    'tax_ids': [(5, 0, 0)],
                }))

            # Meal amount lines per session
            if sl_type.dining_meal_product_id:
                for line in rec.line_ids:
                    lines.append((0, 0, {
                        'product_id': sl_type.dining_meal_product_id.id,
                        'name': f'Dining Meal — {line.session_id.name if line.session_id else "Session"}',
                        'quantity': 1,
                        'price_unit': line.amount,
                        'tax_ids': [(5, 0, 0)],
                    }))

                    # ── Subsidy deduction ──
                    session = line.session_id
                    if session and session.allow_subsidy and subsidy_product:
                        sub_cat = session.subsidy_category or 'fixed'

                        # Determine the subsidy unit price based on category
                        if sub_cat == 'percentage':
                            # Deduct a percentage of the meal amount
                            sub_unit = -(line.amount * (session.subsidy_percentage or 0.0) / 100.0)
                        else:
                            # Fixed flat deduction
                            sub_unit = -(session.subsidy_amount or 0.0)

                        if sub_unit:  # only add a line if there is an actual deduction
                            if session.subsidy_type == 'monthly':
                                sub_qty = 1
                                sub_price = sub_unit
                                if sub_cat == 'percentage':
                                    sub_label = (
                                        f'Monthly Subsidy ({session.subsidy_percentage:.2f}%) '
                                        f'— {session.name}'
                                    )
                                else:
                                    sub_label = f'Monthly Subsidy — {session.name}'
                            else:  # daily
                                now = datetime.now()
                                year, month = now.year, now.month
                                days_in_month = calendar.monthrange(year, month)[1]
                                sub_qty = days_in_month
                                sub_price = sub_unit
                                if sub_cat == 'percentage':
                                    sub_label = (
                                        f'Daily Subsidy ({days_in_month} days, '
                                        f'{session.subsidy_percentage:.2f}%) — {session.name}'
                                    )
                                else:
                                    sub_label = f'Daily Subsidy ({days_in_month} days) — {session.name}'

                            lines.append((0, 0, {
                                'product_id': subsidy_product.id,
                                'name': sub_label,
                                'quantity': sub_qty,
                                'price_unit': sub_price,
                                'tax_ids': [(5, 0, 0)],
                            }))

            if not lines:
                return  # Nothing to invoice

            self.env['account.move'].create({
                'partner_id': rec.partner_id.id,
                'move_type': 'out_invoice',
                'dining_registration_id': rec.id,
                'invoice_line_ids': lines,
            }).action_post()

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('dining_registration_id', '=', self.id)],
            'context': {
                'default_dining_registration_id': self.id,
                'default_move_type': 'out_invoice',
            },
        }
