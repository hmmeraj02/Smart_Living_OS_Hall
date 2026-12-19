# -*- coding: utf-8 -*-

import traceback
from odoo import models, tools
from odoo.exceptions import ValidationError, UserError


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        if tools.config.get('test_enable') or tools.config.get('test_file'):
            return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        message_error = False
        try:
            return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        except (UserError, ValidationError) as e:
            message_error = str(e)
        except Exception as e:
            message_error = traceback.format_exc()

        if message_error:
            report_ref = "pdf_print_preview.report_error_catcher"
            data = {'error': message_error}
            return super()._render_qweb_pdf(report_ref, res_ids=[], data=data)
