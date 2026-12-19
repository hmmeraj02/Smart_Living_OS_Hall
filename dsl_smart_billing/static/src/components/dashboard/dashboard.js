/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SmartBillingDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, duePage: 1, paymentPage: 1 });
        onWillStart(async () => {
            await this.loadDashboard();
        });
    }

    async loadDashboard() {
        const data = await this.orm.call("dsl.smart.billing.fee", "get_dashboard_data", [this.state.duePage, this.state.paymentPage]);
        this.state.data = data;
        this.state.duePage = data.due_page;
        this.state.paymentPage = data.payment_page;
    }

    async changePage(kind, direction) {
        if (kind === "due") {
            this.state.duePage += direction;
        } else {
            this.state.paymentPage += direction;
        }
        await this.loadDashboard();
    }

    openWindow(model, name, domain = [], target = "current") {
        return this.action.doAction({
            type: "ir.actions.act_window", name, res_model: model, domain,
            view_mode: "list,form", views: [[false, "list"], [false, "form"]], target,
        });
    }

    openFees(kind) {
        const today = this.state.data.today;
        if (!this.state.data.has_due_fees && this.state.data.due_invoice_ids && this.state.data.due_invoice_ids.length) {
            const invIds = kind === "overdue" ? (this.state.data.overdue_invoice_ids || []) : this.state.data.due_invoice_ids;
            return this.openWindow("account.move", "Due Hall Invoices", [["id", "in", invIds]]);
        }
        const domains = {
            all: [],
            due: [["state", "in", ["unpaid", "partial"]]],
            overdue: [["state", "in", ["unpaid", "partial"]], ["due_date", "<", today]],
        };
        return this.openWindow("dsl.smart.billing.fee", "Student Fees", domains[kind] || []);
    }

    openCollections(kind) {
        const today = this.state.data.today;
        const domain = [["state", "=", "collected"]];
        if (kind === "today" || kind === "mine_today") {
            domain.push(["collection_date", "=", today]);
        }
        if (kind === "mine_today") {
            domain.push(["collected_by_id", "=", this.state.data.user_id]);
        }
        return this.openWindow("dsl.smart.billing.collection", "Payment Collections", domain);
    }

    openCreateCollection() {
        return this.action.doAction("dsl_smart_billing.action_dsl_smart_billing_collection_new");
    }

    openCreateRefund() {
        return this.action.doAction("dsl_smart_billing.action_dsl_smart_billing_refund_new");
    }

    openGenerateFees() {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Generate Fees",
            res_model: "dsl.smart.billing.fee.generate.wizard",
            view_mode: "form", views: [[false, "form"]], target: "new",
        });
    }

    openRecord(model, id) {
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Details", res_model: model,
            res_id: id, view_mode: "form", views: [[false, "form"]], target: "current",
        });
    }

    formatAmount(value) {
        return Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
}

SmartBillingDashboard.template = "dsl_smart_billing.Dashboard";
registry.category("actions").add("dsl_smart_billing.dashboard", SmartBillingDashboard);
