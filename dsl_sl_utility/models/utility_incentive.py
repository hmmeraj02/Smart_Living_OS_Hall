# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, AccessError

_logger = logging.getLogger(__name__)


class DslSlUtilityIncentive(models.Model):
    _name = 'dsl.sl.utility.incentive'
    _description = 'Utility Saving Incentive Rule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'saving_percentage desc, id desc'

    name = fields.Char(
        string='Policy Name',
        required=True,
        tracking=True,
        default='Standard 20% Saving - 5% Bonus'
    )
    saving_percentage = fields.Float(
        string='Bill Saving Target (%)',
        required=True,
        default=20.0,
        digits=(12, 2),
        tracking=True,
        help='Percentage of bill reduction required to qualify for bonus (e.g., 20.0%).'
    )
    bonus_percentage = fields.Float(
        string='Salary Bonus (%)',
        required=True,
        default=5.0,
        digits=(12, 2),
        tracking=True,
        help='Monthly salary bonus percentage awarded to responsible staff upon meeting savings target.'
    )
    base_amount = fields.Float(
        string='Base Monthly Amount (৳)',
        required=True,
        default=250000.0,
        digits=(12, 2),
        tracking=True,
        help='Average monthly utility bill baseline for assigned buildings. Used for baseline comparison if no previous month bill exists.'
    )
    sl_ids = fields.Many2many(
        'dsl.sl',
        'dsl_sl_utility_incentive_sl_rel',
        'incentive_id',
        'sl_id',
        string='Assigned Buildings',
        tracking=True,
        help='Select which building(s) follow this saving incentive policy.'
    )
    building_count = fields.Integer(
        string='Building Count',
        compute='_compute_building_count',
        store=True
    )
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text(string='Policy Terms / Notes')

    @api.depends('sl_ids')
    def _compute_building_count(self):
        for rec in self:
            rec.building_count = len(rec.sl_ids)

    @api.model
    def get_incentive_for_building(self, sl_id):
        """Finds the applicable incentive rule for a given building, or returns system default."""
        rule = self.search([('active', '=', True), ('sl_ids', 'in', sl_id)], limit=1)
        if not rule:
            # Fallback to any active rule, or restore/create default if none exists
            rule = self.search([('active', '=', True)], limit=1)
        if not rule:
            rule = self.sudo().create({
                'name': 'Standard 20% Saving - 5% Bonus',
                'saving_percentage': 20.0,
                'bonus_percentage': 5.0,
                'base_amount': 250000.0,
                'active': True,
            })
        return rule

    def unlink(self):
        _logger.warning(
            "UNLINK attempt on dsl.sl.utility.incentive by user '%s' (uid=%s): %s",
            self.env.user.name,
            self.env.uid,
            self.mapped('name'),
        )
        linked_bills = self.env['dsl.sl.utility.bill'].sudo().search([('incentive_id', 'in', self.ids)], limit=1)
        if linked_bills:
            raise ValidationError(
                _("Cannot delete Saving Incentive Policy because it is referenced by Monthly Utility Bills (e.g. %s). "
                  "Please Archive the policy instead if it is no longer active.")
                % linked_bills.name
            )
        if not self.env.is_admin():
            raise AccessError(_("Only System Administrators can delete Utility Saving Incentive policies."))
        return super().unlink()

