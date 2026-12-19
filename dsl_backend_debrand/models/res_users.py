# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    signup_url = fields.Char(
        string='Signup URL',
        compute='_compute_signup_url',
    )

    def _compute_signup_url(self):
        for user in self:
            if user.partner_id:
                try:
                    user.signup_url = user.partner_id._get_signup_url()
                except Exception:
                    user.signup_url = False
            else:
                user.signup_url = False

    def _register_hook(self):
        super()._register_hook()
        try:
            templates = self.env['mail.template'].sudo().search([
                ('body_html', 'like', 'signup_url'),
            ])
            for template in templates:
                body = template.body_html or ''
                updated = False
                if 'object.signup_url' in body:
                    body = body.replace('object.signup_url', 'object.partner_id._get_signup_url()')
                    updated = True
                if 'object.user_id.signup_url' in body:
                    body = body.replace(
                        'object.user_id.signup_url',
                        'object.user_id.partner_id and object.user_id.partner_id._get_signup_url() or object.partner_id and object.partner_id._get_signup_url()'
                    )
                    updated = True
                if updated:
                    template.body_html = body
        except Exception:
            pass
