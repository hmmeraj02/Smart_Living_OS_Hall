# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

NATURES = [
    ('asset', 'Asset'),
    ('liability', 'Liability'),
    ('equity', 'Equity'),
    ('income', 'Income'),
    ('expense', 'Expense'),
]

CF_ACTIVITIES = [
    ('operating', 'Operating'),
    ('investing', 'Investing'),
    ('financing', 'Financing'),
    ('cash', 'Cash & Cash Equivalents'),
]


class DslCoaLayer(models.Model):
    """One node of the reporting hierarchy.

    L1 (root, carries the nature) -> L2 (statement section) -> L3 (account group) -> ... -> account.
    Accounts are attached to the deepest layer whose ``code_prefix`` matches the account code,
    unless the account carries a manual override (see ``account.account.dsl_layer_id``).
    """
    _name = 'dsl.coa.layer'
    _description = 'Chart of Account Reporting Layer'
    _parent_name = 'parent_id'
    _parent_store = True
    _order = 'sequence, code'

    name = fields.Char(required=True, translate=False)
    code = fields.Char(required=True, index=True)
    code_prefix = fields.Char(
        string='Account Code Prefix',
        help="Accounts whose code starts with this prefix are mapped to this layer. "
             "When several layers match, the longest prefix wins.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    parent_id = fields.Many2one('dsl.coa.layer', string='Parent Layer', ondelete='restrict', index=True)
    parent_path = fields.Char(index=True, unaccent=False)
    child_ids = fields.One2many('dsl.coa.layer', 'parent_id', string='Sub Layers')
    level = fields.Integer(compute='_compute_level', store=True, recursive=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    nature_own = fields.Selection(NATURES, string='Nature', help="Only set on root (L1) layers.")
    nature = fields.Selection(NATURES, compute='_compute_nature', store=True, recursive=True)
    cf_activity = fields.Selection(
        CF_ACTIVITIES, string='Cash Flow Activity',
        help="Used by the indirect Cash Flow statement. Children inherit it from the closest ancestor.")
    cf_activity_eff = fields.Selection(CF_ACTIVITIES, compute='_compute_cf_activity', store=True, recursive=True)
    pl_sequence = fields.Integer(
        string='P&L Order', help="Order of this section (L2 income/expense layers) on the P&L.")
    pl_subtotal_label = fields.Char(
        string='P&L Subtotal After', help="When set, the P&L prints a running surplus line with this label after this section.")
    account_count = fields.Integer(compute='_compute_account_count')

    remarks = fields.Text()
    linked_account_ids = fields.One2many('account.account', 'dsl_layer_id', string='Linked GL Accounts')
    gl_codes = fields.Char(string='GL Codes', compute='_compute_gl_codes')
    layer_1_id = fields.Many2one('dsl.coa.layer', string='Top Layer (L1)', compute='_compute_ancestors')
    layer_2_id = fields.Many2one('dsl.coa.layer', string='2nd Layer', compute='_compute_ancestors')
    layer_3_id = fields.Many2one('dsl.coa.layer', string='3rd Layer (Audit)', compute='_compute_ancestors')
    layer_4_id = fields.Many2one('dsl.coa.layer', string='4th Layer (Audit)', compute='_compute_ancestors')
    layer_5_id = fields.Many2one('dsl.coa.layer', string='5th Layer (GL Linked)', compute='_compute_ancestors')
    layer_6_id = fields.Many2one('dsl.coa.layer', string='6th Layer (Final GL)', compute='_compute_ancestors')

    _sql_constraints = [
        ('code_company_uniq', 'unique(code, company_id)', 'Layer code must be unique per company.'),
    ]

    @api.depends('parent_id.level')
    def _compute_level(self):
        for rec in self:
            rec.level = (rec.parent_id.level + 1) if rec.parent_id else 1

    @api.depends('nature_own', 'parent_id.nature')
    def _compute_nature(self):
        for rec in self:
            rec.nature = rec.nature_own or rec.parent_id.nature or False

    @api.depends('cf_activity', 'parent_id.cf_activity_eff')
    def _compute_cf_activity(self):
        for rec in self:
            rec.cf_activity_eff = rec.cf_activity or rec.parent_id.cf_activity_eff or False

    def _compute_account_count(self):
        data = self.env['account.account']._read_group(
            [('dsl_layer_id', 'in', self.ids)], ['dsl_layer_id'], ['__count'])
        counts = {layer.id: cnt for layer, cnt in data}
        for rec in self:
            rec.account_count = counts.get(rec.id, 0)

    @api.constrains('parent_id')
    def _check_parent_recursion(self):
        if self._has_cycle():
            raise ValidationError(_('A layer cannot be its own ancestor.'))

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}] {rec.name}" if rec.code else rec.name

    def action_remap_accounts(self):
        self.env['account.account'].action_dsl_remap_layers()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': _('Accounts re-mapped to layers.'), 'type': 'success', 'sticky': False}}

    def action_view_accounts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.display_name,
            'res_model': 'account.account',
            'view_mode': 'list,form',
            'domain': [('dsl_layer_id', 'child_of', self.id)],
        }

    @api.depends('parent_path', 'parent_id', 'level')
    def _compute_ancestors(self):
        for rec in self:
            chain = {}
            node = rec
            seen = set()
            while node and node.id not in seen:
                seen.add(node.id)
                chain[node.level] = node
                node = node.parent_id
            for level in range(1, 7):
                rec['layer_%d_id' % level] = chain.get(level, False)

    @api.depends('linked_account_ids.code')
    def _compute_gl_codes(self):
        for rec in self:
            rec.gl_codes = ', '.join(rec.linked_account_ids.mapped('code'))

    @api.constrains('parent_id', 'company_id', 'nature_own')
    def _check_hierarchy(self):
        descendants = self.with_context(active_test=False).search([('id', 'child_of', self.ids)])
        for rec in descendants:
            if rec.level > 6:
                raise ValidationError(_('The chart supports a maximum of six reporting layers.'))
            if rec.parent_id.company_id and rec.company_id != rec.parent_id.company_id:
                raise ValidationError(_('Parent and child layers must belong to the same company.'))
            if rec.parent_id and rec.nature_own and rec.nature_own != rec.parent_id.nature:
                raise ValidationError(_('A child layer must inherit its parent accounting nature.'))

    def action_link_accounts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Link GL Accounts'),
            'res_model': 'dsl.coa.link.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'default_layer_id': self.id},
        }

    def action_add_child(self):
        self.ensure_one()
        if self.level >= 6:
            raise ValidationError(_('Layer 6 is the final reporting layer.'))
        return {
            'type': 'ir.actions.act_window', 'name': _('New Sub Layer'),
            'res_model': self._name, 'view_mode': 'form', 'target': 'current',
            'context': {'default_parent_id': self.id, 'default_company_id': self.company_id.id},
        }
