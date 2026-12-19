# -*- coding: utf-8 -*-
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def _get_year_selection(self):
        from datetime import date
        current_year = date.today().year
        return [(str(y), str(y)) for y in range(current_year - 5, current_year + 10)]

    # --- Portal Allocation Settings ---
    enable_portal_allocation = fields.Boolean(
        string='Enable Portal Allocation Requests',
        config_parameter='dsl_sl_portal.enable_portal_allocation',
        help='Allow students to request Smart Living allocations from their portal dashboard. '
             'Leave semester and year blank to allow all students, or select values to restrict to matching students.'
    )

    portal_bi_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Bi-Semester',
        domain="[('semester_type_id.name', 'ilike', 'bi')]",
        config_parameter='dsl_sl_portal.portal_bi_semester_id',
        help='Target semester for Bi-Semester students in portal allocation. Leave blank for all.'
    )

    portal_bi_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Bi-Semester Year',
        config_parameter='dsl_sl_portal.portal_bi_semester_year',
        help='Target year for Bi-Semester students in portal allocation. Leave blank for all.'
    )

    portal_tri_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Tri-Semester',
        domain="[('semester_type_id.name', 'ilike', 'tri')]",
        config_parameter='dsl_sl_portal.portal_tri_semester_id',
        help='Target semester for Tri-Semester students in portal allocation. Leave blank for all.'
    )

    portal_tri_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Tri-Semester Year',
        config_parameter='dsl_sl_portal.portal_tri_semester_year',
        help='Target year for Tri-Semester students in portal allocation. Leave blank for all.'
    )

    # --- Portal Renewal Settings ---
    enable_portal_renewal = fields.Boolean(
        string='Enable Portal Renewal Requests',
        config_parameter='dsl_sl_portal.enable_portal_renewal',
        help='Allow students to request renewal of allocations from their portal dashboard. '
             'Leave semester and year blank to allow all students with approved allocations.'
    )

    portal_renew_bi_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Renew Bi-Semester',
        domain="[('semester_type_id.name', 'ilike', 'bi')]",
        config_parameter='dsl_sl_portal.portal_renew_bi_semester_id',
        help='Target semester for Bi-Semester renewals. Leave blank for all.'
    )

    portal_renew_bi_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Renew Bi-Semester Year',
        config_parameter='dsl_sl_portal.portal_renew_bi_semester_year',
        help='Target year for Bi-Semester renewals. Leave blank for all.'
    )

    portal_renew_tri_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Renew Tri-Semester',
        domain="[('semester_type_id.name', 'ilike', 'tri')]",
        config_parameter='dsl_sl_portal.portal_renew_tri_semester_id',
        help='Target semester for Tri-Semester renewals. Leave blank for all.'
    )

    portal_renew_tri_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Renew Tri-Semester Year',
        config_parameter='dsl_sl_portal.portal_renew_tri_semester_year',
        help='Target year for Tri-Semester renewals. Leave blank for all.'
    )

    # --- Portal Cancellation Settings ---
    enable_portal_cancellation = fields.Boolean(
        string='Enable Portal Cancellation Requests',
        config_parameter='dsl_sl_portal.enable_portal_cancellation',
        help='Allow students to request cancellation/clearance of allocations from their portal dashboard. '
             'Leave semester and year blank to allow all students with approved allocations.'
    )

    portal_cancel_bi_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Cancel Bi-Semester',
        domain="[('semester_type_id.name', 'ilike', 'bi')]",
        config_parameter='dsl_sl_portal.portal_cancel_bi_semester_id',
        help='Target semester for Bi-Semester cancellations. Leave blank for all.'
    )

    portal_cancel_bi_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Cancel Bi-Semester Year',
        config_parameter='dsl_sl_portal.portal_cancel_bi_semester_year',
        help='Target year for Bi-Semester cancellations. Leave blank for all.'
    )

    portal_cancel_tri_semester_id = fields.Many2one(
        'dsl.semester',
        string='Portal Cancel Tri-Semester',
        domain="[('semester_type_id.name', 'ilike', 'tri')]",
        config_parameter='dsl_sl_portal.portal_cancel_tri_semester_id',
        help='Target semester for Tri-Semester cancellations. Leave blank for all.'
    )

    portal_cancel_tri_semester_year = fields.Selection(
        _get_year_selection,
        string='Portal Cancel Tri-Semester Year',
        config_parameter='dsl_sl_portal.portal_cancel_tri_semester_year',
        help='Target year for Tri-Semester cancellations. Leave blank for all.'
    )

    # --- Terms & Conditions Settings ---
    enable_terms_allocation = fields.Boolean(
        string='Enable Terms & Conditions for Allocation',
        config_parameter='dsl_sl_portal.enable_terms_allocation',
        help='Require students to view and agree to terms and conditions before requesting allocation.'
    )

    enable_terms_renewal = fields.Boolean(
        string='Enable Terms & Conditions for Renewal',
        config_parameter='dsl_sl_portal.enable_terms_renewal',
        help='Require students to view and agree to terms and conditions before requesting renewal.'
    )

    enable_terms_cancellation = fields.Boolean(
        string='Enable Terms & Conditions for Cancellation',
        config_parameter='dsl_sl_portal.enable_terms_cancellation',
        help='Require students to view and agree to terms and conditions before requesting cancellation.'
    )
