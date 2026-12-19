/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const HEALTH_LABELS = {
    healthy: "Healthy",
    warning: "Warning",
    error: "Error",
    disabled: "Disabled",
    no_data: "No data yet",
};

export class IntegrationHubDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null });
        onWillStart(async () => {
            await this.loadDashboard();
        });
    }

    async loadDashboard() {
        const data = await this.orm.call("dsl.api.connector", "get_dashboard_data", []);
        this.state.data = data;
    }

    async toggleActive(connector, ev) {
        ev.stopPropagation();
        await this.orm.write("dsl.api.connector", [connector.id], { active: !connector.active });
        await this.loadDashboard();
    }

    openConnector(id) {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Integration",
            res_model: "dsl.api.connector", res_id: id,
            view_mode: "form", views: [[false, "form"]], target: "current",
        });
    }

    openConnectors() {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Integrations",
            res_model: "dsl.api.connector",
            view_mode: "list,form", views: [[false, "list"], [false, "form"]], target: "current",
        });
    }

    openLog(id) {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Call Log",
            res_model: "dsl.api.log", res_id: id,
            view_mode: "form", views: [[false, "form"]], target: "current",
        });
    }

    openLogs(domain) {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "API Call Logs",
            res_model: "dsl.api.log", domain: domain || [],
            view_mode: "list,form", views: [[false, "list"], [false, "form"]], target: "current",
        });
    }

    openFailedLogs() {
        return this.openLogs([["success", "=", false]]);
    }

    healthLabel(status) {
        return HEALTH_LABELS[status] || status;
    }

    dotClass(status) {
        return "dih-dot dih-dot-" + status;
    }

    attentionKpiClass() {
        return this.state.data.kpis.attention ? "dih-kpi dih-kpi-danger" : "dih-kpi dih-kpi-success";
    }

    statusBadgeClass(active) {
        return active ? "badge text-bg-success" : "badge text-bg-secondary";
    }

    formatRelative(dateStr) {
        if (!dateStr) {
            return "Never";
        }
        const then = new Date(dateStr.replace(" ", "T") + "Z");
        const diffMs = Date.now() - then.getTime();
        const mins = Math.floor(diffMs / 60000);
        if (mins < 1) {
            return "just now";
        }
        if (mins < 60) {
            return mins + "m ago";
        }
        const hours = Math.floor(mins / 60);
        if (hours < 24) {
            return hours + "h ago";
        }
        const days = Math.floor(hours / 24);
        return days + "d ago";
    }
}

IntegrationHubDashboard.template = "dsl_integration_hub.Dashboard";
registry.category("actions").add("dsl_integration_hub.dashboard", IntegrationHubDashboard);
