from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        result = super().session_info()
        settings = self.env['res.config.settings'].sudo()
        if self.env.user._is_internal() and settings.is_route_encription_enabled():
            result['dsl_backend_url_prefix'] = settings.get_backend_url_prefix()
        return result
