import logging
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

class DebugLeave(http.Controller):
    @http.route('/debug/leave', type='http', auth='public')
    def test_leave(self, **kw):
        leaves = request.env['hr.leave'].sudo().search([], order='id desc', limit=1)
        if leaves:
            return f"Leave {leaves.id}: state={leaves.state}, val_type={leaves.validation_type}, emp={leaves.employee_id.name}, level={leaves.employee_id.leave_validation_level}"
        return "No leaves"
