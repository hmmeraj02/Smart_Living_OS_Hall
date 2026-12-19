from odoo import fields, models, _
from odoo.exceptions import ValidationError, AccessError


class DslCoaLinkWizard(models.TransientModel):
    _name = 'dsl.coa.link.wizard'
    _description = 'Link GL Accounts to Reporting Layer'

    layer_id = fields.Many2one('dsl.coa.layer', required=True, readonly=True)
    account_ids = fields.Many2many('account.account', string='GL Accounts', required=True)

    def action_apply(self):
        self.ensure_one()
        if not self.env.user.has_group('dsl_financial_reports.group_dsl_fin_layer_manager'):
            raise AccessError(_('Only a financial layers manager can change mappings.'))
        layer = self.layer_id
        if not layer.active:
            raise ValidationError(_('Choose an active reporting layer.'))
        if layer.company_id and any(layer.company_id not in account.company_ids for account in self.account_ids):
            raise ValidationError(_('All GL accounts must belong to the layer company.'))
        self.account_ids.write({'dsl_layer_id': layer.id, 'dsl_layer_manual': True})
        return {'type': 'ir.actions.act_window_close'}
