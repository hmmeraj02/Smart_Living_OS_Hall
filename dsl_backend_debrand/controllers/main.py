from odoo import http
from odoo.addons.web.controllers.home import Home
from odoo.addons.web.controllers.utils import ensure_db
from odoo.http import request


class BackendEncryptedUrlController(Home):

    def _is_valid_backend_url_token(self, token):
        expected = request.env['res.config.settings'].sudo().get_backend_url_token()
        return bool(token and token == expected)

    @http.route([
        '/dsl/<string:token>',
        '/dsl/<string:token>/<path:subpath>',
    ], type='http', auth='none', readonly=False)
    def encrypted_web_client(self, token=None, subpath=None, **kw):
        ensure_db()
        settings = request.env['res.config.settings'].sudo()
        if not settings.is_route_encription_enabled():
            return request.redirect('/odoo')
        if not self._is_valid_backend_url_token(token):
            return request.not_found()
        return super().web_client(**kw)
