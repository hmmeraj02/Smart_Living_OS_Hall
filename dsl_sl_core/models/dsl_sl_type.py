# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlType(models.Model):
    _name = 'dsl.sl.type'
    _description = 'Smart Living Type'
    _order = 'name'
    _sql_constraints = [
        ('search_code_unique', 'UNIQUE(search_code)', 'Search Code must be unique.'),
    ]

    # ── Basic Fields ──
    name = fields.Char(string='Type Name', required=True, translate=True)
    code = fields.Char(
        string='Code', readonly=True, copy=False, default='New')
    search_code = fields.Char(
        string='Search Code', required=True, copy=False,
        help='Short unique code used for fast search and filtering (e.g. SH, UR, HO).')
    active = fields.Boolean(default=True)
    note = fields.Text(string='Note')

    # ── Relation ──
    # sl_ids = fields.One2many(
    #     'dsl.sl', 'sl_type_id',
    #     string='Smart Livings')
    # sl_count = fields.Integer(
    #     string='Smart Livings', compute='_compute_sl_count')

    # ── Sequence ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('dsl.sl.type') or 'New')
        records = super().create(vals_list)
        records._check_and_install_all_in_one()
        return records

    def write(self, vals):
        result = super().write(vals)
        # Only run the check when active or search_code is part of the update
        # if 'active' in vals or 'search_code' in vals:
        #     self._check_and_install_all_in_one()
        return result

    # ── Module Auto-Install Trigger ──
    def _check_and_install_all_in_one(self):
        """
        Install dsl_sl_all_in_one automatically when any record in self
        has active == True and search_code == 'SH'.
        """
        trigger = self.filtered(lambda r: r.active and r.search_code == 'SH')
        if not trigger:
            return

        module = self.env['ir.module.module'].sudo().search(
            [('name', '=', 'dsl_sl_all_in_one')], limit=1)

        if not module:
            return  # Module not found in addons path — skip silently

        if module.state not in ('installed', 'to install', 'to upgrade'):
            module.sudo().button_immediate_install()

