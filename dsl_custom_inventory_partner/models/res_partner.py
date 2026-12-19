# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.osv import expression


class ResPartner(models.Model):
    _inherit = 'res.partner'

    company_type = fields.Selection(
        selection_add=[
            ('company', 'Company/Vendor'),
        ],
    )
    vendor_id_string = fields.Char(
        string='Vendor ID',
        readonly=True,
        copy=False,
        index=True,
    )

    @classmethod
    def _build_model(cls, pool, cr):
        """Self-healing: Ensures column exists in postgres before any queries run."""
        try:
            cr.execute("ALTER TABLE res_partner ADD COLUMN IF NOT EXISTS vendor_id_string VARCHAR;")
            cr.commit()
        except Exception:
            cr.rollback()
        return super()._build_model(pool, cr)

    def _register_hook(self):
        super()._register_hook()
        try:
            self.env.cr.execute("ALTER TABLE res_partner ADD COLUMN IF NOT EXISTS vendor_id_string VARCHAR;")
            self.env.cr.commit()
        except Exception:
            self.env.cr.rollback()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            is_company = (
                vals.get('is_company')
                or vals.get('company_type') == 'company'
                or self.env.context.get('default_is_company')
            )
            if is_company and not vals.get('vendor_id_string'):
                vals['vendor_id_string'] = self.env['ir.sequence'].next_by_code('res.partner.vendor.id') or ''
        partners = super().create(vals_list)
        for partner in partners:
            if partner.is_company and not partner.vendor_id_string:
                partner.vendor_id_string = self.env['ir.sequence'].next_by_code('res.partner.vendor.id') or ''
        return partners

    def write(self, vals):
        res = super().write(vals)
        if vals.get('is_company') or vals.get('company_type') == 'company':
            for partner in self:
                if partner.is_company and not partner.vendor_id_string:
                    partner.vendor_id_string = self.env['ir.sequence'].next_by_code('res.partner.vendor.id') or ''
        return res

    def _get_vendor_only_domain(self):
        return [
            '|',
            ('is_company', '=', True),
            '&',
            ('is_company', '=', False),
            ('sl_partner_type', '=', 'user'),
        ]

    def _is_vendor_or_entry_dropdown_context(self):
        return (
            'sl_partner_type' in self._fields
            and (
                self.env.context.get('res_partner_search_mode') == 'supplier'
                or self.env.context.get('journal_entry_partner_search')
            )
        )

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if self._is_vendor_or_entry_dropdown_context():
            args = expression.AND([args or [], self._get_vendor_only_domain()])
        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    @api.model
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        if self._is_vendor_or_entry_dropdown_context():
            domain = expression.AND([domain or [], self._get_vendor_only_domain()])
        return super().web_search_read(
            domain, specification, offset=offset, limit=limit, order=order, count_limit=count_limit
        )
