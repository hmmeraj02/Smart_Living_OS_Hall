# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    dsl_layer_id = fields.Many2one(
        'dsl.coa.layer', string='Reporting Layer', compute='_compute_dsl_layer_id',
        store=True, readonly=False, index=True, ondelete='set null',
        help="Layer used by the DSL financial statements. Filled automatically from the account code "
             "prefix; change it to override.")

    dsl_layer_manual = fields.Boolean(string='Keep manual layer mapping', default=False,
                                      help='Preserve this mapping when automatic prefix mapping runs.')

    @api.depends('code')
    def _compute_dsl_layer_id(self):
        layers = self.env['dsl.coa.layer'].sudo().search([('code_prefix', '!=', False)])
        by_company = {}
        for acc in self:
            if acc.dsl_layer_manual:
                continue
            company = acc.company_ids[:1].id or self.env.company.id
            by_company.setdefault(company, self.env['dsl.coa.layer'])
            if not by_company[company]:
                by_company[company] = layers.filtered(lambda l: not l.company_id or l.company_id.id == company)
            acc.with_context(dsl_auto_layer_mapping=True).dsl_layer_id = acc._dsl_match_layer(by_company[company])

    def _dsl_match_layer(self, layers):
        """Longest matching ``code_prefix`` wins."""
        self.ensure_one()
        code = self.code or ''
        best = self.env['dsl.coa.layer']
        for layer in layers:
            prefix = layer.code_prefix
            if code.startswith(prefix) and (not best or len(prefix) > len(best.code_prefix)):
                best = layer
        return best

    @api.model
    def action_dsl_remap_layers(self):
        accounts = self.search([('dsl_layer_manual', '=', False)])
        accounts._compute_dsl_layer_id()
        return True

    def write(self, vals):
        if 'dsl_layer_id' in vals and 'dsl_layer_manual' not in vals and not self.env.context.get('dsl_auto_layer_mapping'):
            vals = dict(vals, dsl_layer_manual=True)
        return super().write(vals)
