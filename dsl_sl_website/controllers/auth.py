# -*- coding: utf-8 -*-
from odoo.addons.web.controllers.home import Home


class SmartLivingAuth(Home):
    """
    After a successful login redirect users based on their type:
      - Internal users  → /web
      - Portal users    → /my
    """

    def _login_redirect(self, uid, redirect=None):
        from odoo.http import request
        user = request.env['res.users'].sudo().browse(uid)

        if user._is_internal():
            return '/web'

        if user.has_group('base.group_portal'):
            return '/my'

        # Fallback to default Odoo behaviour for any other user type
        return super()._login_redirect(uid, redirect=redirect)
