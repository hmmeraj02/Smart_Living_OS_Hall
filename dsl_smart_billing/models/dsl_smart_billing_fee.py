# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class DslSmartBillingFee(models.Model):
    _name = "dsl.smart.billing.fee"
    _description = "Smart Billing Fee Record"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = "display_name"
    _order = "id desc"

    name = fields.Char(string="Reference", copy=False)
    sl_id = fields.Many2one('dsl.sl', string="Hall", required=True, tracking=True)
    level_id = fields.Many2one('dsl.level', string="Level", tracking=True)
    semester_type_id = fields.Many2one('dsl.semester.type', string="Semester Type", tracking=True)
    semester_id = fields.Many2one('dsl.semester', string="Semester", required=True, tracking=True)
    semester_year = fields.Char(string="Semester Year", required=True, tracking=True)
    fee_structure_id = fields.Many2one('dsl.hall.fee.structure', string="Fee Structure", tracking=True)
    invoice_date = fields.Date(string="Invoice Date", tracking=True)
    due_date = fields.Date(string="Payment Deadline", tracking=True)
    remarks = fields.Text(string="Generation Remarks", tracking=True)

    invoice_ids = fields.Many2many(
        'account.move',
        'dsl_fee_account_move_rel',
        'fee_id',
        'move_id',
        string="Rent Invoices",
        readonly=True,
        copy=False,
    )
    renew_ids = fields.Many2many(
        'dsl.sl.allocation.renew',
        'dsl_fee_allocation_renew_rel',
        'fee_id',
        'renew_id',
        string="Allocation Renewals",
        readonly=True,
        copy=False,
    )
    late_fee_invoice_ids = fields.Many2many(
        'account.move',
        'dsl_fee_late_invoice_rel',
        'fee_id',
        'move_id',
        string="Late Fee Invoices",
        readonly=True,
        copy=False,
    )
    line_ids = fields.One2many(
        'dsl.smart.billing.fee.line',
        'fee_id',
        string="Student Fee Lines",
        copy=False,
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )
    total_amount = fields.Float(string="Total Amount", compute="_compute_payment_amounts", store=True)
    amount_paid = fields.Float(string="Amount Paid", compute="_compute_payment_amounts", store=True)
    amount_due = fields.Float(string="Amount Due", compute="_compute_payment_amounts", store=True)
    student_count = fields.Integer(string="Total Students", compute="_compute_counts", store=True)
    pending_count = fields.Integer(string="Pending Generation", compute="_compute_counts", store=True)
    batch_size = fields.Integer(string="Batch Size", default=50, tracking=True)
    cron_interval_hours = fields.Integer(string="Cron Interval (Hours)", default=1, tracking=True)
    cron_late_fee_status = fields.Char(string="Late Fee Cron", compute="_compute_cron_statuses")
    cron_process_status = fields.Char(string="Batch Cron", compute="_compute_cron_statuses")

    state = fields.Selection([
        ('draft', 'Draft'),
        ('unpaid', 'Unpaid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
        ('cancel', 'Cancelled')
    ], string="Status", compute="_compute_state", store=True, tracking=True)

    display_name = fields.Char(compute="_compute_display_name", store=True)

    @api.onchange('fee_structure_id')
    def _onchange_fee_structure_id(self):
        if self.fee_structure_id:
            if self.fee_structure_id.batch_size:
                self.batch_size = self.fee_structure_id.batch_size
            if self.fee_structure_id.cron_interval_hours:
                self.cron_interval_hours = self.fee_structure_id.cron_interval_hours

    @api.constrains('batch_size')
    def _check_batch_size(self):
        for rec in self:
            if rec.batch_size <= 0:
                raise ValidationError(_("Batch size must be greater than zero."))

    @api.constrains('cron_interval_hours')
    def _check_cron_interval_hours(self):
        for rec in self:
            if rec.cron_interval_hours <= 0:
                raise ValidationError(_("Cron interval must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('fee_structure_id'):
                structure = self.env['dsl.hall.fee.structure'].browse(vals['fee_structure_id'])
                if not vals.get('batch_size') and structure.batch_size:
                    vals['batch_size'] = structure.batch_size
                if not vals.get('cron_interval_hours') and structure.cron_interval_hours:
                    vals['cron_interval_hours'] = structure.cron_interval_hours
                if not vals.get('invoice_date') and structure.invoice_date:
                    vals['invoice_date'] = structure.invoice_date
        records = super().create(vals_list)
        for rec in records:
            if rec.cron_interval_hours and rec.cron_interval_hours > 0:
                rec._sync_cron_interval()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "cron_interval_hours" in vals:
            for rec in self:
                if rec.cron_interval_hours > 0:
                    rec._sync_cron_interval()
        return res

    def _sync_cron_interval(self):
        self.ensure_one()
        cron = self.env.ref("dsl_smart_billing.ir_cron_smart_billing_process_pending_fees", raise_if_not_found=False)
        if not cron:
            cron = self.env['ir.cron'].sudo().search([
                ('model_name', '=', 'dsl.smart.billing.fee'),
                ('code', 'ilike', '_cron_process_pending_fee_lines'),
            ], limit=1)
        if cron and self.cron_interval_hours > 0:
            cron.sudo().write({
                "interval_number": self.cron_interval_hours,
                "interval_type": "hours",
            })

    @api.depends('sl_id', 'semester_id', 'semester_year', 'level_id')
    def _compute_display_name(self):
        for rec in self:
            parts = [rec.sl_id.name or "Hall"]
            if rec.semester_id:
                parts.append(rec.semester_id.display_name or rec.semester_id.name)
            if rec.semester_year:
                parts.append(str(rec.semester_year))
            if rec.level_id:
                parts.append(f"Level: {rec.level_id.name}")
            rec.display_name = f"Fee: {' - '.join(parts)}"

    @api.depends('line_ids', 'line_ids.invoice_id')
    def _compute_counts(self):
        for rec in self:
            rec.student_count = len(rec.line_ids)
            rec.pending_count = len(rec.line_ids.filtered(lambda l: not l.invoice_id))

    @api.depends('invoice_ids.amount_total', 'invoice_ids.amount_residual', 'invoice_ids.state',
                 'late_fee_invoice_ids.amount_total', 'late_fee_invoice_ids.amount_residual', 'late_fee_invoice_ids.state')
    def _compute_payment_amounts(self):
        for rec in self:
            all_invoices = (rec.invoice_ids | rec.late_fee_invoice_ids).filtered(lambda inv: inv.state != 'cancel')
            rec.total_amount = sum(all_invoices.mapped('amount_total'))
            rec.amount_due = sum(all_invoices.mapped('amount_residual'))
            rec.amount_paid = rec.total_amount - rec.amount_due

    @api.depends('invoice_ids.state', 'late_fee_invoice_ids.state', 'amount_paid', 'amount_due', 'total_amount')
    def _compute_state(self):
        for rec in self:
            all_invoices = (rec.invoice_ids | rec.late_fee_invoice_ids)
            if not all_invoices:
                rec.state = 'draft'
            elif all(inv.state == 'cancel' for inv in all_invoices):
                rec.state = 'cancel'
            elif all(inv.state == 'draft' for inv in all_invoices):
                rec.state = 'draft'
            else:
                if rec.amount_due <= 0 and rec.total_amount > 0:
                    rec.state = 'paid'
                elif rec.amount_paid > 0:
                    rec.state = 'partial'
                else:
                    rec.state = 'unpaid'

    def action_apply_late_fees(self):
        if not self.env.user.has_group('dsl_smart_billing.group_billing_admin'):
            raise UserError(_("Only a Hall Admin can apply late fees."))
        self.ensure_one()
        today = fields.Date.context_today(self)
        structure = self.fee_structure_id
        has_custom = any(l.late_fee_custom_amount > 0 and not l.late_fee_waive for l in self.line_ids)
        if (not structure or not structure.late_fee_enable or structure.late_fee_amount <= 0) and not has_custom:
            raise UserError(_("Late Fee is not enabled or Late Fee Amount is zero on the Fee Structure."))
        if self.due_date and self.due_date >= today:
            raise UserError(_("Payment Deadline (%s) has not passed yet. Late fees can only be applied after the deadline.") % self.due_date)
        product = self._resolve_late_fee_product()
        if not product:
            raise UserError(_("Hall Late Fee Product is not configured. Please configure it in Hall Settings."))
        created_count, updated_count = self._apply_late_fees_on_fees(self, product=product)
        if created_count or updated_count:
            msg = _('Late fee processed: %(created)s created, %(updated)s updated.') % {
                'created': created_count,
                'updated': updated_count,
            }
            notif_type = 'success'
        else:
            msg = _('No eligible unpaid student lines required late fee generation or update.')
            notif_type = 'info'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Late Fee Processing'),
                'message': msg,
                'type': notif_type,
                'sticky': False,
            }
        }

    def _compute_cron_statuses(self):
        late_cron = self.env.ref('dsl_smart_billing.ir_cron_smart_billing_apply_late_fees', raise_if_not_found=False)
        if not late_cron:
            late_cron = self.env['ir.cron'].sudo().search([
                ('model_name', '=', 'dsl.smart.billing.fee'),
                ('code', 'ilike', '_cron_apply_late_fees'),
            ], limit=1)

        batch_cron = self.env.ref('dsl_smart_billing.ir_cron_smart_billing_process_pending_fees', raise_if_not_found=False)
        if not batch_cron:
            batch_cron = self.env['ir.cron'].sudo().search([
                ('model_name', '=', 'dsl.smart.billing.fee'),
                ('code', 'ilike', '_cron_process_pending_fee_lines'),
            ], limit=1)

        for rec in self:
            rec.cron_late_fee_status = _("Active") if (late_cron and late_cron.active) else _("Inactive")
            rec.cron_process_status = _("Active") if (batch_cron and batch_cron.active) else _("Inactive")

    def action_view_cron(self):
        self.ensure_one()
        cron = self.env.ref('dsl_smart_billing.ir_cron_smart_billing_apply_late_fees', raise_if_not_found=False)
        if not cron:
            cron = self.env['ir.cron'].sudo().search([
                ('model_name', '=', 'dsl.smart.billing.fee'),
                ('code', 'ilike', '_cron_apply_late_fees'),
            ], limit=1)
        if not cron:
            raise UserError(_("No scheduled action found for Smart Billing Late Fees."))
        return {
            'name': _('Late Fee Scheduled Action (ir.cron)'),
            'type': 'ir.actions.act_window',
            'res_model': 'ir.cron',
            'view_mode': 'form',
            'res_id': cron.id,
            'target': 'current',
        }

    def action_view_batch_cron(self):
        self.ensure_one()
        cron = self.env.ref('dsl_smart_billing.ir_cron_smart_billing_process_pending_fees', raise_if_not_found=False)
        if not cron:
            cron = self.env['ir.cron'].sudo().search([
                ('model_name', '=', 'dsl.smart.billing.fee'),
                ('code', 'ilike', '_cron_process_pending_fee_lines'),
            ], limit=1)
        if not cron:
            raise UserError(_("No scheduled action found for Smart Billing Batch Generation."))
        return {
            'name': _('Batch Fee Generation Scheduled Action (ir.cron)'),
            'type': 'ir.actions.act_window',
            'res_model': 'ir.cron',
            'view_mode': 'form',
            'res_id': cron.id,
            'target': 'current',
        }

    @api.model
    def _resolve_late_fee_product(self):
        Param = self.env['ir.config_parameter'].sudo()
        Product = self.env['product.product'].sudo()
        late_fee_prod_id = int(Param.get_param('dsl_hall_core.late_fee_product_id', 0) or 0)
        if late_fee_prod_id:
            product = Product.browse(late_fee_prod_id).exists()
            if product:
                return product
        ref_prod = self.env.ref('dsl_smart_billing.product_hall_late_fee', raise_if_not_found=False)
        if ref_prod and ref_prod.sudo().exists():
            return ref_prod.sudo()
        rent_prod_id = int(Param.get_param('dsl_hall_core.sl_rent_product_id', 0) or 0)
        if rent_prod_id:
            product = Product.browse(rent_prod_id).exists()
            if product:
                return product
        return Product

    @api.model
    def _apply_late_fees_on_fees(self, fees, product=None):
        today = fields.Date.context_today(self)
        if not product:
            product = self._resolve_late_fee_product()
        if not product or not product.exists():
            return 0, 0

        created_count = 0
        updated_count = 0
        for fee in fees:
            if fee.due_date and fee.due_date >= today:
                continue
            structure = fee.fee_structure_id
            for line in fee.line_ids:
                if line.late_fee_waive:
                    continue

                unit_rate = line.late_fee_custom_amount if line.late_fee_custom_amount > 0 else (
                    structure.late_fee_amount if (structure and structure.late_fee_enable) else 0.0
                )
                if unit_rate <= 0:
                    continue

                # Check if the student has due on rent invoice
                rent_inv = line.invoice_id
                if not rent_inv or rent_inv.state != 'posted' or rent_inv.amount_residual <= 0:
                    continue

                late_mode = structure.late_fee_mode if structure else 'fixed'
                days_over = max((today - fee.due_date).days, 1) if fee.due_date else 1

                # Student has an outstanding due
                if line.late_fee_invoice_id and line.late_fee_invoice_id.state != 'cancel':
                    # One student multiple late invoice not allowed.
                    # If late_fee_mode is per_day: update the same invoice amount day by day
                    if late_mode == 'per_day':
                        inv = line.late_fee_invoice_id.sudo()
                        if inv.state == 'posted' and inv.payment_state in ('not_paid', 'unpaid'):
                            new_amount = unit_rate * days_over
                            if inv.amount_total != new_amount:
                                inv.button_draft()
                                for l in inv.invoice_line_ids:
                                    l.price_unit = new_amount
                                inv.action_post()
                                updated_count += 1
                else:
                    # Create new late fee invoice
                    partner = line.student_id.partner_id
                    if not partner:
                        continue

                    amount = unit_rate if late_mode == 'fixed' else (unit_rate * days_over)
                    if amount <= 0:
                        continue

                    account = (
                        product.property_account_income_id
                        or product.categ_id.property_account_income_categ_id
                    )
                    if not account and rent_inv.invoice_line_ids:
                        account = rent_inv.sudo().invoice_line_ids.filtered(lambda l: l.account_id)[:1].account_id

                    line_vals = {
                        'product_id': product.id,
                        'name': _("Late Fee: %s - %s") % (structure.name if structure else fee.display_name, line.student_id.name),
                        'quantity': 1,
                        'price_unit': amount,
                        'tax_ids': [(5, 0, 0)],
                    }
                    if account:
                        line_vals['account_id'] = account.id

                    move = self.env['account.move'].sudo().create({
                        'partner_id': partner.id,
                        'move_type': 'out_invoice',
                        'invoice_date': today,
                        'invoice_date_due': today,
                        'invoice_payment_term_id': False,
                        'hall_billing_hall_id': fee.sl_id.id,
                        'sl_allocation_renew_id': line.renew_id.id if line.renew_id else False,
                        'semester_type_id': fee.semester_type_id.id if fee.semester_type_id else False,
                        'semester_id': fee.semester_id.id if fee.semester_id else False,
                        'semester_year': fee.semester_year or False,
                        'invoice_line_ids': [(0, 0, line_vals)],
                    })
                    move.action_post()
                    if 'move_ids' in line.student_id._fields:
                        line.student_id.sudo().write({'move_ids': [(4, move.id)]})
                    line.write({
                        'late_fee_invoice_id': move.id,
                        'late_fee_applied': True,
                    })
                    fee.write({
                        'late_fee_invoice_ids': [(4, move.id)],
                    })
                    created_count += 1
        return created_count, updated_count

    @api.model
    def _apply_late_fees_on_direct_invoices(self, product=None):
        """Apply or update late fees for overdue unpaid manual Allocation & Renewal
        invoices matching the target Bi-Semester / Tri-Semester configured in Hall Settings."""
        ICP = self.env['ir.config_parameter'].sudo()
        enabled_raw = ICP.get_param('dsl_hall_core.direct_late_fee_enable', False)
        if str(enabled_raw).strip().lower() not in ('true', '1', 'yes'):
            return 0, 0

        try:
            unit_rate = float(ICP.get_param('dsl_hall_core.direct_late_fee_amount') or 0.0)
        except (ValueError, TypeError):
            unit_rate = 0.0
        if unit_rate <= 0:
            return 0, 0

        late_mode = (ICP.get_param('dsl_hall_core.direct_late_fee_mode') or 'fixed').strip()
        if late_mode not in ('fixed', 'per_day'):
            late_mode = 'fixed'

        try:
            bi_sem_id = int(ICP.get_param('dsl_hall_core.direct_late_fee_bi_semester_id') or 0)
        except (ValueError, TypeError):
            bi_sem_id = 0
        bi_year = (ICP.get_param('dsl_hall_core.direct_late_fee_bi_semester_year') or '').strip()

        try:
            tri_sem_id = int(ICP.get_param('dsl_hall_core.direct_late_fee_tri_semester_id') or 0)
        except (ValueError, TypeError):
            tri_sem_id = 0
        tri_year = (ICP.get_param('dsl_hall_core.direct_late_fee_tri_semester_year') or '').strip()

        targets = set()
        if bi_sem_id and bi_year:
            targets.add((bi_sem_id, bi_year))
        if tri_sem_id and tri_year:
            targets.add((tri_sem_id, tri_year))
        if not targets:
            return 0, 0

        if not product:
            product = self._resolve_late_fee_product()
        if not product or not product.exists():
            return 0, 0

        today = fields.Date.context_today(self)

        # Exclude invoices already managed inside any Smart Billing Fee Batch
        all_fees = self.sudo().search([])
        all_fee_lines = self.env['dsl.smart.billing.fee.line'].sudo().search([])
        batch_invoice_ids = set(
            (
                all_fees.mapped('invoice_ids')
                | all_fees.mapped('late_fee_invoice_ids')
                | all_fee_lines.mapped('invoice_id')
                | all_fee_lines.mapped('late_fee_invoice_id')
            ).ids
        )

        direct_domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('amount_residual', '>', 0),
            ('invoice_date_due', '<', today),
            ('sl_late_fee_source_move_id', '=', False),
            '|',
            ('sl_allocation_id', '!=', False),
            ('sl_allocation_renew_id', '!=', False),
        ]
        if batch_invoice_ids:
            direct_domain.append(('id', 'not in', list(batch_invoice_ids)))

        direct_invoices = self.env['account.move'].sudo().search(direct_domain)
        created_count = 0
        updated_count = 0

        for inv in direct_invoices:
            inv_sem_id = inv.semester_id.id if inv.semester_id else 0
            inv_year = str(inv.semester_year or '').strip()
            if (inv_sem_id, inv_year) not in targets:
                continue

            days_over = max((today - inv.invoice_date_due).days, 1) if inv.invoice_date_due else 1
            existing_late = inv.sl_direct_late_fee_move_id

            if existing_late and existing_late.state != 'cancel':
                if late_mode == 'per_day':
                    if existing_late.state == 'posted' and existing_late.payment_state in ('not_paid', 'unpaid'):
                        new_amount = unit_rate * days_over
                        if existing_late.amount_total != new_amount:
                            existing_late.button_draft()
                            for l in existing_late.invoice_line_ids:
                                l.price_unit = new_amount
                            existing_late.action_post()
                            updated_count += 1
            else:
                partner = inv.partner_id
                if not partner:
                    continue

                amount = unit_rate if late_mode == 'fixed' else (unit_rate * days_over)
                if amount <= 0:
                    continue

                account = (
                    product.property_account_income_id
                    or product.categ_id.property_account_income_categ_id
                )
                if not account and inv.invoice_line_ids:
                    account = inv.invoice_line_ids.filtered(lambda l: l.account_id)[:1].account_id

                student = inv.sl_allocation_renew_id.student_id or inv.sl_allocation_id.student_id
                hall = inv.hall_billing_hall_id or inv.sl_allocation_renew_id.sl_id or inv.sl_allocation_id.sl_id
                label_name = student.name if student else partner.name

                line_vals = {
                    'product_id': product.id,
                    'name': _("Late Fee: %s - %s") % (inv.name or _("Hall Rent"), label_name),
                    'quantity': 1,
                    'price_unit': amount,
                    'tax_ids': [(5, 0, 0)],
                }
                if account:
                    line_vals['account_id'] = account.id

                move = self.env['account.move'].sudo().create({
                    'partner_id': partner.id,
                    'move_type': 'out_invoice',
                    'invoice_date': today,
                    'invoice_date_due': today,
                    'invoice_payment_term_id': False,
                    'hall_billing_hall_id': hall.id if hall else False,
                    'sl_allocation_id': inv.sl_allocation_id.id if inv.sl_allocation_id else False,
                    'sl_allocation_renew_id': inv.sl_allocation_renew_id.id if inv.sl_allocation_renew_id else False,
                    'sl_late_fee_source_move_id': inv.id,
                    'semester_type_id': inv.semester_type_id.id if inv.semester_type_id else False,
                    'semester_id': inv.semester_id.id if inv.semester_id else False,
                    'semester_year': inv.semester_year or False,
                    'invoice_line_ids': [(0, 0, line_vals)],
                })
                move.action_post()
                inv.write({'sl_direct_late_fee_move_id': move.id})
                if student and 'move_ids' in student._fields:
                    student.sudo().write({'move_ids': [(4, move.id)]})
                created_count += 1

        return created_count, updated_count

    @api.model
    def _cron_apply_late_fees(self):
        """Cron execution: checks fees whose payment deadline has passed, and applies or updates late fees."""
        today = fields.Date.context_today(self)
        product = self._resolve_late_fee_product()
        if not product or not product.exists():
            return

        fees = self.search([
            ('due_date', '<', today),
            ('state', 'not in', ('paid', 'cancel')),
        ])
        self._apply_late_fees_on_fees(fees, product=product)
        self._apply_late_fees_on_direct_invoices(product=product)

    def _process_single_fee_line(self, line, product):
        """Creates allocation renew and invoice for a single fee line if not already created."""
        fee = line.fee_id or self
        alloc = line.allocation_id
        student = line.student_id
        if not student.partner_id or not alloc:
            return

        renew = line.renew_id
        if not renew:
            renew_vals = {
                'student_id': student.id,
                'allocation_id': alloc.id,
                'booking_type_id': alloc.booking_type_id.id,
                'semester_type_id': fee.semester_type_id.id if fee.semester_type_id else (alloc.semester_type_id.id if alloc.semester_type_id else False),
                'semester_id': fee.semester_id.id,
                'semester_year': fee.semester_year,
                'state': 'requested',
            }
            renew = self.env['dsl.sl.allocation.renew'].create(renew_vals)
            renew._onchange_semester_dates()
            if renew.start_date or renew.end_date:
                renew.write({
                    'start_date': renew.start_date,
                    'end_date': renew.end_date,
                })

        move = line.invoice_id
        if not move:
            rent_amount = alloc.rent_cost or 0.0
            invoice_vals = {
                'partner_id': student.partner_id.id,
                'move_type': 'out_invoice',
                'hall_billing_hall_id': fee.sl_id.id,
                'invoice_date': fee.invoice_date or fields.Date.context_today(self),
                'invoice_date_due': fee.due_date,
                'invoice_payment_term_id': False,
                'sl_allocation_renew_id': renew.id,
                'semester_type_id': fee.semester_type_id.id if fee.semester_type_id else (renew.semester_type_id.id if renew.semester_type_id else False),
                'semester_id': fee.semester_id.id,
                'semester_year': fee.semester_year,
                'start_date': renew.start_date,
                'end_date': renew.end_date,
                'invoice_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'name': f"Hall Rent - {fee.semester_id.display_name or fee.semester_id.name} {fee.semester_year}",
                    'quantity': 1,
                    'price_unit': rent_amount,
                    'tax_ids': [(5, 0, 0)],
                })],
            }
            move = self.env['account.move'].sudo().create(invoice_vals)
            move._onchange_sl_allocation_renew_id()
            if move.start_date or move.end_date:
                move.write({
                    'start_date': move.start_date,
                    'end_date': move.end_date,
                })
            move.action_post()
            renew.write({'move_ids': [(4, move.id)]})
            if 'move_ids' in student._fields:
                student.sudo().write({'move_ids': [(4, move.id)]})

        line.write({
            'renew_id': renew.id,
            'invoice_id': move.id,
        })
        fee.write({
            'invoice_ids': [(4, move.id)],
            'renew_ids': [(4, renew.id)],
        })

    def _process_pending_lines(self, limit=None):
        """Processes up to `limit` pending lines on the current fee record."""
        self.ensure_one()
        if limit is None or limit <= 0:
            limit = self.batch_size if self.batch_size > 0 else (self.fee_structure_id.batch_size if self.fee_structure_id and self.fee_structure_id.batch_size > 0 else 50)
        pending_lines = self.line_ids.filtered(lambda l: not l.invoice_id or not l.renew_id)[:limit]
        if not pending_lines:
            return

        rent_prod_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_rent_product_id', 0))
        product = self.env['product.product'].browse(rent_prod_id)
        if not product or not product.exists():
            raise UserError(_("Hall Rent Product is not configured. Please configure it in Hall Settings."))

        for line in pending_lines:
            self._process_single_fee_line(line, product)

    def action_process_pending_fees(self):
        """Manual trigger to process the next batch of pending lines on this fee."""
        self.ensure_one()
        batch_limit = self.batch_size if self.batch_size > 0 else (self.fee_structure_id.batch_size if self.fee_structure_id and self.fee_structure_id.batch_size > 0 else 50)
        self._process_pending_lines(limit=batch_limit)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Batch Processing'),
                'message': _('Processed pending invoices and renewals for up to %s students.') % batch_limit,
                'type': 'success',
                'sticky': False,
            }
        }

    @api.model
    def _cron_process_pending_fee_lines(self, limit=None):
        """Cron execution: Every configured interval (default 1 hour), process up to `limit` pending fee lines across fees."""
        if limit is None or limit <= 0:
            oldest_pending_line = self.env['dsl.smart.billing.fee.line'].search([
                '|',
                ('invoice_id', '=', False),
                ('renew_id', '=', False),
            ], order='id asc', limit=1)
            if oldest_pending_line and oldest_pending_line.fee_id:
                fee = oldest_pending_line.fee_id
                limit = fee.batch_size if fee.batch_size > 0 else (fee.fee_structure_id.batch_size if fee.fee_structure_id and fee.fee_structure_id.batch_size > 0 else 50)
            else:
                recent_structure = self.env['dsl.hall.fee.structure'].search([('active', '=', True)], order='id desc', limit=1)
                limit = recent_structure.batch_size if recent_structure and recent_structure.batch_size > 0 else 50

        pending_lines = self.env['dsl.smart.billing.fee.line'].search([
            '|',
            ('invoice_id', '=', False),
            ('renew_id', '=', False),
        ], order='id asc', limit=limit)

        if not pending_lines:
            return

        rent_prod_id = int(self.env['ir.config_parameter'].sudo().get_param('dsl_hall_core.sl_rent_product_id', 0))
        product = self.env['product.product'].browse(rent_prod_id)
        if not product or not product.exists():
            return

        for line in pending_lines:
            line.fee_id._process_single_fee_line(line, product)

    @api.model
    def get_dashboard_data(self, due_page=1, payment_page=1):
        """Return role-scoped totals and two independently paged work lists across all halls."""
        if not (
            self.env.user.has_group('dsl_smart_billing.group_billing_admin')
            or self.env.user.has_group('dsl_smart_billing.group_billing_officer')
            or self.env.user.has_group('dsl_hall_core.group_accounts_officer')
        ):
            raise UserError(_("You do not have Smart Billing access."))
        is_admin = self.env.user.has_group('dsl_smart_billing.group_billing_admin')
        today = fields.Date.context_today(self)
        fees = self.search([('state', 'not in', ('draft', 'cancel'))])
        all_lines = self.env['dsl.smart.billing.fee.line'].search([('fee_id', 'in', fees.ids)])

        # Both Admin and Accounts Officers (Smart Billing Officer) operate across all halls
        collections = self.env['dsl.smart.billing.collection'].search([('state', '=', 'collected')])
        today_collections = collections.filtered(lambda c: c.collection_date == today)
        my_collections = today_collections.filtered(lambda c: c.collected_by_id == self.env.user)

        # Include direct Hall invoices (Allocation / Renewal / Hall Billing) not already inside a fee batch
        fee_invoice_ids = set(
            (
                fees.mapped('invoice_ids')
                | fees.mapped('late_fee_invoice_ids')
                | all_lines.mapped('invoice_id')
                | all_lines.mapped('late_fee_invoice_id')
            ).ids
        )
        direct_hall_domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            '|', '|',
            ('hall_billing_hall_id', '!=', False),
            ('sl_allocation_id', '!=', False),
            ('sl_allocation_renew_id', '!=', False),
        ]
        if fee_invoice_ids:
            direct_hall_domain.append(('id', 'not in', list(fee_invoice_ids)))
        direct_invoices = self.env['account.move'].search(direct_hall_domain)

        direct_partners = direct_invoices.mapped('partner_id')
        students_for_partners = self.env['dsl.student'].search([
            '|',
            ('partner_id', 'in', direct_partners.ids),
            ('partner_id', 'in', direct_partners.mapped('commercial_partner_id').ids),
        ]) if direct_partners else self.env['dsl.student']
        partner_student_map = {}
        for st in students_for_partners:
            if st.partner_id:
                partner_student_map[st.partner_id.id] = st
                if st.partner_id.commercial_partner_id:
                    partner_student_map[st.partner_id.commercial_partner_id.id] = st

        due_lines = all_lines.filtered(lambda l: l.amount_due > 0)
        due_direct_invoices = direct_invoices.filtered(lambda inv: inv.amount_residual > 0)
        CollectionModel = self.env['dsl.smart.billing.collection']

        due_items = []
        for l in due_lines:
            due_items.append({
                'key': f"fee_line_{l.id}",
                'id': l.fee_id.id,
                'res_model': 'dsl.smart.billing.fee',
                'student': l.student_id.display_name,
                'hall': l.fee_id.sl_id.display_name or '',
                'due': l.amount_due,
                'deadline_sort': l.fee_id.due_date or today,
                'deadline': fields.Date.to_string(l.fee_id.due_date) if l.fee_id.due_date else '',
                'is_overdue': bool(l.fee_id.due_date and l.fee_id.due_date < today),
            })

        for inv in due_direct_invoices:
            st = (
                partner_student_map.get(inv.partner_id.id)
                or partner_student_map.get(inv.partner_id.commercial_partner_id.id)
            )
            hall_rec = CollectionModel._resolve_hall_for_invoice(inv)
            if not hall_rec and st and st.hall_allocation_ids:
                hall_rec = st.hall_allocation_ids[:1].sl_id
            inv_due_date = inv.invoice_date_due or inv.invoice_date
            due_items.append({
                'key': f"inv_{inv.id}",
                'id': inv.id,
                'res_model': 'account.move',
                'student': st.display_name if st else (inv.partner_id.display_name or ''),
                'hall': hall_rec.display_name if hall_rec else (inv.name or ''),
                'due': inv.amount_residual,
                'deadline_sort': inv_due_date or today,
                'deadline': fields.Date.to_string(inv_due_date) if inv_due_date else '',
                'is_overdue': bool(inv_due_date and inv_due_date < today),
            })

        due_items.sort(key=lambda item: (item['deadline_sort'], item['id']))

        page_size = 5
        due_page = max(1, min(int(due_page or 1), 100000))
        payment_page = max(1, min(int(payment_page or 1), 100000))
        due_pages = max(1, (len(due_items) + page_size - 1) // page_size)
        payment_pages = max(1, (len(collections) + page_size - 1) // page_size)
        due_page = min(due_page, due_pages)
        payment_page = min(payment_page, payment_pages)

        recent_collections = collections.sorted(key=lambda c: (c.collection_date, c.id), reverse=True)[(payment_page - 1) * page_size:payment_page * page_size]
        paged_due_items = due_items[(due_page - 1) * page_size:due_page * page_size]

        billed_student_ids = set(all_lines.mapped('student_id').ids) | set(students_for_partners.ids)
        total_billed = sum(fees.mapped('total_amount')) + sum(direct_invoices.mapped('amount_total'))
        total_due = sum(item['due'] for item in due_items)
        overdue_count = sum(1 for item in due_items if item['is_overdue'])

        return {
            'is_admin': is_admin,
            'user_id': self.env.uid,
            'today': fields.Date.to_string(today),
            'due_page': due_page,
            'due_pages': due_pages,
            'payment_page': payment_page,
            'payment_pages': payment_pages,
            'total_students': len(billed_student_ids),
            'total_billed': total_billed,
            'total_collected': sum(collections.mapped('collection_amount')),
            'total_due': total_due,
            'today_amount': sum(today_collections.mapped('collection_amount')),
            'today_count': len(today_collections),
            'my_today_amount': sum(my_collections.mapped('collection_amount')),
            'my_today_count': len(my_collections),
            'overdue_count': overdue_count,
            'due_count': len(due_items),
            'has_due_fees': bool(due_lines),
            'due_invoice_ids': due_direct_invoices.ids,
            'overdue_invoice_ids': [
                inv.id for inv in due_direct_invoices
                if (inv.invoice_date_due or inv.invoice_date) and (inv.invoice_date_due or inv.invoice_date) < today
            ],
            'can_generate': is_admin,
            'recent_collections': [{
                'id': c.id, 'name': c.name, 'student': c.student_id.display_name,
                'date': fields.Date.to_string(c.collection_date),
                'amount': c.collection_amount, 'collector': c.collected_by_id.display_name,
            } for c in recent_collections],
            'due_students': [{
                'key': item['key'],
                'id': item['id'],
                'res_model': item['res_model'],
                'student': item['student'],
                'hall': item['hall'],
                'due': item['due'],
                'deadline': item['deadline'],
            } for item in paged_due_items],
        }


class DslSmartBillingFeeLine(models.Model):
    _name = "dsl.smart.billing.fee.line"
    _description = "Smart Billing Fee Student Line"
    _order = "id asc"

    fee_id = fields.Many2one('dsl.smart.billing.fee', string="Billing Batch", required=True, ondelete="cascade")
    sl_id = fields.Many2one('dsl.sl', string="Hall", related="fee_id.sl_id", store=True)
    student_id = fields.Many2one('dsl.student', string="Student", required=True)
    student_id_string = fields.Char(string="Student ID", related="student_id.student_id_string", store=True)
    student_registration_no = fields.Char(string="Registration No", related="student_id.student_registration_no", store=True)
    allocation_id = fields.Many2one('dsl.sl.allocation.request', string="Allocation")
    renew_id = fields.Many2one('dsl.sl.allocation.renew', string="Allocation Renew")
    invoice_id = fields.Many2one('account.move', string="Rent Invoice", ondelete="set null")
    late_fee_invoice_id = fields.Many2one('account.move', string="Late Fee Invoice", ondelete="set null")

    currency_id = fields.Many2one('res.currency', related="fee_id.currency_id")
    total_amount = fields.Float(string="Total Amount", compute="_compute_amounts", store=True)
    amount_paid = fields.Float(string="Amount Paid", compute="_compute_amounts", store=True)
    amount_due = fields.Float(string="Amount Due", compute="_compute_amounts", store=True)

    late_fee_applied = fields.Boolean(string="Late Fee Applied", default=False)
    late_fee_waive = fields.Boolean(string="Waive Late Fee", default=False, help="If checked, late fees will not be applied to this student.")
    late_fee_custom_amount = fields.Float(string="Custom Late Fee Amount", default=0.0, help="Specify a custom late fee amount for this student.")

    state = fields.Selection([
        ('pending', 'Pending Generation'),
        ('unpaid', 'Unpaid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
    ], string="Payment Status", compute="_compute_state", store=True)

    @api.depends('invoice_id.amount_total', 'invoice_id.amount_residual', 'invoice_id.state',
                 'late_fee_invoice_id.amount_total', 'late_fee_invoice_id.amount_residual', 'late_fee_invoice_id.state')
    def _compute_amounts(self):
        for line in self:
            invoices = (line.invoice_id | line.late_fee_invoice_id).filtered(lambda inv: inv.state != 'cancel')
            line.total_amount = sum(invoices.mapped('amount_total'))
            line.amount_due = sum(invoices.mapped('amount_residual'))
            line.amount_paid = line.total_amount - line.amount_due

    @api.depends('total_amount', 'amount_due', 'amount_paid', 'invoice_id')
    def _compute_state(self):
        for line in self:
            if not line.invoice_id:
                line.state = 'pending'
            elif line.amount_due <= 0 and line.total_amount > 0:
                line.state = 'paid'
            elif line.amount_paid > 0:
                line.state = 'partial'
            else:
                line.state = 'unpaid'

    def action_remove_late_fee(self):
        """Remove/waive the late fee for this student and cancel unpaid late fee invoice."""
        self.ensure_one()
        self.late_fee_waive = True
        if self.late_fee_invoice_id:
            inv = self.late_fee_invoice_id
            if inv.payment_state in ('paid', 'in_payment'):
                raise UserError(_("Cannot remove late fee invoice because it has already been paid."))
            if inv.state == 'posted':
                inv.button_draft()
            inv.button_cancel()
            self.fee_id.write({'late_fee_invoice_ids': [(3, inv.id)]})
            self.late_fee_invoice_id = False
            self.late_fee_applied = False

    def action_update_late_fee(self):
        """Update existing late fee invoice with custom late fee amount."""
        self.ensure_one()
        if not self.late_fee_invoice_id:
            raise UserError(_("No late fee invoice exists for this student."))
        inv = self.late_fee_invoice_id
        if inv.payment_state in ('paid', 'in_payment'):
            raise UserError(_("Cannot update late fee invoice because it has already been paid."))
        if self.late_fee_custom_amount < 0:
            raise UserError(_("Custom late fee amount cannot be negative."))
        inv.button_draft()
        for line in inv.invoice_line_ids:
            line.price_unit = self.late_fee_custom_amount
        inv.action_post()
