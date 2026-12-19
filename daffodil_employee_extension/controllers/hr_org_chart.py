# -*- coding: utf-8 -*-
from odoo.http import request
from odoo.addons.hr_org_chart.controllers.hr_org_chart import HrOrgChartController


class DaffodilHrOrgChartController(HrOrgChartController):

    def _check_employee(self, employee_id, **kw):
        employee = super()._check_employee(employee_id, **kw)
        if employee and not employee.exists():
            return request.env['hr.employee.public'].browse()
        return employee

