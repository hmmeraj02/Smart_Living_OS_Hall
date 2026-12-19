# -*- coding: utf-8 -*-

from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        result = super().session_info()
        user = self.env.user
        preview_print = user.preview_print if (user and user.preview_print is not None) else True
        result.update({
            "preview_print": preview_print,
            "automatic_printing": bool(user and user.automatic_printing),
            "report_layout": bool(user and user.company_id and user.company_id.external_report_layout_id),
        })
        return result
