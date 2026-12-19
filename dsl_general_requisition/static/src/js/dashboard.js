/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class RequisitionDashboard extends Component {
    static template = "dsl_general_requisition.Dashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            loading: true,
            activeTab: "req", // 'req' | 'srf' | 'po' | 'disp'
            selectedTeamId: false,
            pendingPage: 1,
            pendingPageSize: 5,
            alertFilter: "all", // 'all' | 'demand'
            alertPage: 1,
            alertPageSize: 5,
            currencySymbol: "৳",
            monthLabel: "",
            teams: [],
            user: {
                id: null,
                name: "",
                role_title: "",
                is_manager: false,
                is_dept_manager: false,
                has_all_access: false,
                scope_label: "",
                scope_key: "admin",
                selected_team_id: false,
            },
            kpis: {
                req_active: 0,
                req_hall: 0,
                req_waiting: 0,
                req_ready_srf: 0,
                req_closed: 0,
                prod_count: 0,
                stock_units: 0,
                stock_value: "0",
                low_stock: 0,
                po_active: 0,
                po_pending_appr: 0,
                po_to_receive: 0,
                po_amount: "0",
                srf_month: 0,
                issued_units: 0,
                disp_pending: 0,
                disp_done: 0,
            },
            pendingActions: [],
            stockAlerts: [],
            recent: {
                req: [],
                srf: [],
                po: [],
                disp: [],
            },
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData(teamId = this.state.selectedTeamId) {
        this.state.loading = true;
        try {
            const data = await this.orm.call(
                "dsl.general.requisition",
                "get_requisition_dashboard_data",
                [teamId || false]
            );
            this.state.user = data.user || this.state.user;
            this.state.teams = data.teams || [];
            this.state.currencySymbol = data.currency_symbol || "৳";
            this.state.monthLabel = data.month_label || "";
            this.state.kpis = data.kpis || this.state.kpis;
            this.state.pendingActions = data.pending_actions || [];
            this.state.stockAlerts = data.stock_alerts || [];
            this.state.recent = data.recent || this.state.recent;
            this.state.selectedTeamId = (data.user && data.user.selected_team_id) || false;
            this.state.pendingPage = 1;
            this.state.alertPage = 1;
        } finally {
            this.state.loading = false;
        }
    }

    async onSelectTeam(teamId) {
        this.state.selectedTeamId = teamId || false;
        await this.loadData(this.state.selectedTeamId);
    }

    async onRefresh() {
        await this.loadData(this.state.selectedTeamId);
    }

    setTab(tabKey) {
        this.state.activeTab = tabKey;
    }

    // ── Pagination & Smart Filter for Pending Actions & Stock Alerts ──
    get pendingTotalPages() {
        return Math.max(1, Math.ceil(this.state.pendingActions.length / this.state.pendingPageSize));
    }

    get pagedPendingActions() {
        const start = (this.state.pendingPage - 1) * this.state.pendingPageSize;
        return this.state.pendingActions.slice(start, start + this.state.pendingPageSize);
    }

    get pendingRangeLabel() {
        const total = this.state.pendingActions.length;
        if (!total) return "0";
        const start = (this.state.pendingPage - 1) * this.state.pendingPageSize + 1;
        const end = Math.min(total, start + this.state.pendingPageSize - 1);
        return `${start}–${end} of ${total}`;
    }

    prevPendingPage() {
        if (this.state.pendingPage > 1) this.state.pendingPage -= 1;
    }

    nextPendingPage() {
        if (this.state.pendingPage < this.pendingTotalPages) this.state.pendingPage += 1;
    }

    get urgentAlertCount() {
        return this.state.stockAlerts.filter((a) => a.has_demand).length;
    }

    get filteredStockAlerts() {
        if (this.state.alertFilter === "demand") {
            return this.state.stockAlerts.filter((a) => a.has_demand);
        }
        return this.state.stockAlerts;
    }

    get alertTotalPages() {
        return Math.max(1, Math.ceil(this.filteredStockAlerts.length / this.state.alertPageSize));
    }

    get pagedStockAlerts() {
        const start = (this.state.alertPage - 1) * this.state.alertPageSize;
        return this.filteredStockAlerts.slice(start, start + this.state.alertPageSize);
    }

    get alertRangeLabel() {
        const total = this.filteredStockAlerts.length;
        if (!total) return "0";
        const start = (this.state.alertPage - 1) * this.state.alertPageSize + 1;
        const end = Math.min(total, start + this.state.alertPageSize - 1);
        return `${start}–${end} of ${total}`;
    }

    setAlertFilter(mode) {
        this.state.alertFilter = mode;
        this.state.alertPage = 1;
    }

    prevAlertPage() {
        if (this.state.alertPage > 1) this.state.alertPage -= 1;
    }

    nextAlertPage() {
        if (this.state.alertPage < this.alertTotalPages) this.state.alertPage += 1;
    }

    openAllLowStock() {
        const ids = this.filteredStockAlerts.map((a) => a.id);
        this.openList(
            "product.template",
            this.state.alertFilter === "demand" ? "Urgent Low Stock (Has Demand)" : "Low / Out-of-Stock Products",
            [["id", "in", ids]],
            "list,kanban,form"
        );
    }

    get scopeBadgeClass() {
        const key = this.state.user.scope_key;
        if (key === "it") return "dsl-scope-badge dsl-scope-it";
        if (key === "civil") return "dsl-scope-badge dsl-scope-civil";
        return "dsl-scope-badge dsl-scope-admin";
    }

    openRecord(model, resId) {
        if (!model || !resId) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openList(model, name, domain = [], viewMode = "list,form") {
        const views = viewMode.split(",").map((m) => [false, m.trim()]);
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            domain,
            views,
            target: "current",
        });
    }

    onNewRequisition() {
        const ctx = {};
        if (this.state.selectedTeamId) {
            ctx.default_requisition_team_id = this.state.selectedTeamId;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Main Requisition",
            res_model: "dsl.general.requisition",
            views: [[false, "form"]],
            context: ctx,
            target: "current",
        });
    }

    onNewSrf() {
        const ctx = {};
        if (this.state.selectedTeamId) {
            ctx.default_requisition_team_id = this.state.selectedTeamId;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Store Requisition Form (SRF)",
            res_model: "dsl.product.issue",
            views: [[false, "form"]],
            context: ctx,
            target: "current",
        });
    }

    onNewPo() {
        const ctx = {};
        if (this.state.selectedTeamId) {
            ctx.default_requisition_team_id = this.state.selectedTeamId;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Purchase Order",
            res_model: "purchase.order",
            views: [[false, "form"]],
            context: ctx,
            target: "current",
        });
    }
}

registry.category("actions").add("dsl_general_requisition.dashboard", RequisitionDashboard);
