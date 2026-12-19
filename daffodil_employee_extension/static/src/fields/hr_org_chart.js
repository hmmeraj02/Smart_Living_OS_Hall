/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { HrOrgChart } from "@hr_org_chart/fields/hr_org_chart";

patch(HrOrgChart.prototype, {
    async fetchEmployeeData(employeeId, force = false) {
        if (this.props?.record?.resModel !== "res.users") {
            employeeId = this.props?.record?.resId || false;
        }
        return super.fetchEmployeeData(employeeId, force);
    },
});

