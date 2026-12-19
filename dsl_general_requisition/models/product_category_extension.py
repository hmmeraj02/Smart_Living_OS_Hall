# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    product_ids = fields.One2many(
        'product.template',
        'categ_id',
        string="Products List",
    )
    total_product_count = fields.Integer(
        string="Total Number of Product",
        compute="_compute_category_kpis",
        store=False,
    )
    total_amount_bdt = fields.Float(
        string="Total Amount (Taka)",
        compute="_compute_category_kpis",
        store=False,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    @api.depends('product_ids', 'product_ids.qty_available', 'product_ids.standard_price')
    def _compute_category_kpis(self):
        ProductTemplate = self.env['product.template']
        for categ in self:
            if not categ.id:
                categ.total_product_count = 0
                categ.total_amount_bdt = 0.0
                continue
            products = ProductTemplate.search([
                ('categ_id', 'child_of', categ.id),
                ('type', '=', 'consu'),
            ])
            categ.total_product_count = len(products)
            categ.total_amount_bdt = sum(
                max(0.0, p.qty_available * p.standard_price) for p in products
            )
