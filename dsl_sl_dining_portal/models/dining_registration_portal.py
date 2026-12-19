# -*- coding: utf-8 -*-
from odoo import models


class DiningRegistrationPortal(models.Model):
    """Add portal.mixin to dining registration so portal chatter works."""
    _name = 'dsl.sl.dining.registration'
    _inherit = ['dsl.sl.dining.registration', 'portal.mixin']

    def _compute_access_url(self):
        for rec in self:
            rec.access_url = f'/my/dining'
