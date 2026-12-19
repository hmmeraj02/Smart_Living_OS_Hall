# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AssetBarcodeConfiguration(models.Model):
    _name = "asset.barcode.configuration"
    _description = "Asset Barcode Configuration"

    name = fields.Char(string='Name', default=lambda self: self.env.company.name)
    barcode_generate_type = fields.Selection(
        string='Generate Type',
        selection=[
            ('dynamic', 'Dynamic'),
            ('manual', 'Manual'),
        ],
        default='dynamic',
    )
    company_id = fields.Many2one(
        "res.company",
        string='Company',
        default=lambda self: self.env.company,
    )

    _sql_constraints = [
        ('company_uniq', 'unique (company_id)', "Configuration already exists for the company."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get('company_id')
            if company_id:
                data = self.search([('company_id', '=', company_id)])
                if data:
                    raise UserError(_("Configuration already exists for the company."))
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals and vals['company_id']:
            for rec in self:
                data = self.search([('company_id', '=', vals['company_id']), ('id', '!=', rec.id)])
                if data:
                    raise UserError(_("Configuration already exists for the company."))
        return super().write(vals)
