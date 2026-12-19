# -*- coding: utf-8 -*-
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def _get_year_selection(self):
        from datetime import date
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(2000, current_year + 20)]

    sl_rent_product_id = fields.Many2one(
        'product.product',
        string='Hall Rent Product',
        config_parameter='dsl_hall_core.sl_rent_product_id',
        help='Default product used for Smart Living rent invoicing.'
    )
    
    sl_registration_product_id = fields.Many2one(
        'product.product',
        string='Smart Living Registration Product',
        config_parameter='dsl_hall_core.sl_registration_product_id',
        help='Default product used for Smart Living registration invoicing.'
    )

    sl_transfer_fee_product_id = fields.Many2one(
        'product.product',
        string='Room Transfer Fee Product',
        config_parameter='dsl_hall_core.sl_transfer_fee_product_id',
        help='Default product used for room transfer fee invoicing.'
    )

    sl_refund_product_id = fields.Many2one(
        'product.product',
        string='Hall Refund Product',
        config_parameter='dsl_hall_core.sl_refund_product_id',
        help='Default product used for Hall fee refund credit notes.'
    )

    late_fee_product_id = fields.Many2one(
        'product.product',
        string='Hall Late Fee Product',
        config_parameter='dsl_hall_core.late_fee_product_id',
        help='Default product used for Hall late fee invoicing.'
    )

    sl_invoice_due_days = fields.Integer(
        string='Invoice Due Days',
        config_parameter='dsl_hall_core.sl_invoice_due_days',
        default=10,
        help='Number of days after the Semester Start Date (Invoice Date) to set as Due Date for manual Allocation and Renewal invoices.'
    )

    direct_late_fee_enable = fields.Boolean(
        string='Enable Late Fee (Allocation & Renewal)',
        config_parameter='dsl_hall_core.direct_late_fee_enable',
        help='Automatically apply late fees to overdue unpaid invoices created manually from Allocation & Renewal for the configured target semester.'
    )

    direct_late_fee_mode = fields.Selection(
        [('fixed', 'Fixed'), ('per_day', 'Per Day')],
        string='Late Fee Mode',
        config_parameter='dsl_hall_core.direct_late_fee_mode',
        default='fixed',
        help='Fixed applies a one-time late fee; Per Day multiplies the amount by overdue days.'
    )

    direct_late_fee_amount = fields.Float(
        string='Late Fee Amount',
        config_parameter='dsl_hall_core.direct_late_fee_amount',
        default=0.0,
        help='Late fee amount applied to overdue manual Allocation & Renewal invoices.'
    )

    direct_late_fee_bi_semester_id = fields.Many2one(
        'dsl.semester',
        string='Bi-Semester',
        domain="[('semester_type_id.name', 'ilike', 'bi')]",
        config_parameter='dsl_hall_core.direct_late_fee_bi_semester_id',
        help='Target Bi-Semester for applying late fees to manual Allocation & Renewal invoices.'
    )

    direct_late_fee_bi_semester_year = fields.Selection(
        _get_year_selection,
        string='Bi-Semester Year',
        config_parameter='dsl_hall_core.direct_late_fee_bi_semester_year',
        help='Target Bi-Semester year for applying late fees to manual Allocation & Renewal invoices.'
    )

    direct_late_fee_tri_semester_id = fields.Many2one(
        'dsl.semester',
        string='Tri-Semester',
        domain="[('semester_type_id.name', 'ilike', 'tri')]",
        config_parameter='dsl_hall_core.direct_late_fee_tri_semester_id',
        help='Target Tri-Semester for applying late fees to manual Allocation & Renewal invoices.'
    )

    direct_late_fee_tri_semester_year = fields.Selection(
        _get_year_selection,
        string='Tri-Semester Year',
        config_parameter='dsl_hall_core.direct_late_fee_tri_semester_year',
        help='Target Tri-Semester year for applying late fees to manual Allocation & Renewal invoices.'
    )

    enable_renewal_reminder = fields.Boolean(
        string='Enable Renewal Reminder',
        config_parameter='dsl_hall_core.enable_renewal_reminder',
        help='If checked, the system will automatically create an activity to remind you to renew allocations.'
    )

    renewal_reminder_days = fields.Integer(
        string='Reminder Days Before End Date',
        config_parameter='dsl_hall_core.renewal_reminder_days',
        default=2,
        help='Number of days before the allocation end date to trigger the reminder.'
    )

    HALL_CONFIG_PARAM_PREFIXES = (
        'dsl_hall_core.',
        'dsl_sl_portal.',
    )

    def _save_hall_config_parameters(self):
        """Persist only Hall and Hall Portal config_parameter fields via sudo so
        Hall Admins without Administration/Settings (base.group_system) can save
        Smart Hall settings without triggering core module access errors such as
        mail.message.subtype modification."""
        self.ensure_one()
        IrConfigParameter = self.env['ir.config_parameter'].sudo()
        for name, field in self._fields.items():
            icp = getattr(field, 'config_parameter', False)
            if not icp or not icp.startswith(self.HALL_CONFIG_PARAM_PREFIXES):
                continue
            value = self[name]
            current_value = IrConfigParameter.get_param(icp)

            if field.type == 'char':
                value = (value or "").strip() or False
            elif field.type in ('integer', 'float'):
                value = repr(value) if value else False
            elif field.type == 'many2one':
                value = value.id

            if current_value == str(value) or current_value == value:
                continue
            IrConfigParameter.set_param(icp, value)

    def _compute_display_name(self):
        if not self.env.is_system() and self.env.user.has_group('dsl_hall_core.group_hall_admin'):
            action = self.env['ir.actions.act_window'].sudo().search([('res_model', '=', self._name)], limit=1)
            label = action.name or self._name
            for rec in self:
                rec.display_name = label
            return
        return super()._compute_display_name()

    def cancel(self):
        if not self.env.is_system() and self.env.user.has_group('dsl_hall_core.group_hall_admin'):
            actions = self.env['ir.actions.act_window'].sudo().search([('res_model', '=', self._name)], limit=1)
            if actions:
                return actions.read()[0]
            return {}
        return super().cancel()

    def execute(self):
        self.ensure_one()
        if (
            not self.env.is_system()
            and self.env.user.has_group('dsl_hall_core.group_hall_admin')
            and self.env.context.get('module') in (False, None, 'dsl_hall_core', 'general_settings')
        ):
            self._save_hall_config_parameters()
            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }
        return super().execute()

