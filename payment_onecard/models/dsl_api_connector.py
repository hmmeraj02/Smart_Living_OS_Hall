from odoo import models
from odoo.exceptions import UserError, ValidationError


class DslApiConnector(models.Model):
    _inherit = 'dsl.api.connector'

    def _run_self_test(self):
        if self.code != 'onecard_payment':
            return super()._run_self_test()
        providers = self.env['payment.provider'].sudo().search([
            ('code', '=', 'onecard'), ('company_id', 'in', self.env.companies.ids)])
        if not providers:
            raise UserError('No 1Card provider is configured for your companies.')
        for provider in providers:
            try:
                provider._onecard_check_configuration()
            except ValidationError:
                raise UserError('1Card configuration is incomplete. Review Payment Providers. No gateway request was sent.')
        raise UserError('Local configuration checks passed. Remote connectivity and payment processing are NOT verified; no safe gateway test endpoint is configured. No request was sent.')
