/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillStart, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

const METHOD_ICONS = {
    Bank: "fa-university",
    Cash: "fa-money",
    "Mobile / Card": "fa-mobile",
};
const PALETTE = ["#0b5db5", "#059669", "#d97706", "#7c3aed", "#dc2626", "#0891b2", "#64748b"];
const MIS_REPORTS = [
    { key: "bs", title: "Balance Report C1", eyebrow: "Statement of position", desc: "Assets, liabilities and equity for the selected hall and period.", icon: "fa-balance-scale", tone: "blue" },
    { key: "tb", title: "Trial Balance", eyebrow: "Control report", desc: "Debit and credit balances before closing and audit review.", icon: "fa-table", tone: "cyan" },
    { key: "pl", title: "Profit & Loss", eyebrow: "Performance", desc: "Income, expense and surplus movement for management review.", icon: "fa-line-chart", tone: "green" },
    { key: "cf", title: "Cash Flow", eyebrow: "Liquidity", desc: "Cash generated, used and reconciled with bank and cash balances.", icon: "fa-exchange", tone: "violet" },
    { key: "cash_book", title: "Cash / Day / Bank Book", eyebrow: "Daily book", desc: "Chronological cash and bank movement with running balance.", icon: "fa-university", tone: "indigo" },
    { key: "gl_group", title: "General Ledger Sp1", eyebrow: "Group / Category", desc: "General Ledger grouped by reporting layer, group or category.", icon: "fa-list-alt", tone: "slate" },
    { key: "payment_register", title: "Receipts & Payments Report", eyebrow: "Receipts and payments", desc: "Cash and bank receipts and payments by chart of accounts, with opening and closing balances.", icon: "fa-retweet", tone: "amber" },
    { key: "equity", title: "Changes in Equity", eyebrow: "Capital movement", desc: "Opening equity, surplus transfer and closing equity reconciliation.", icon: "fa-pie-chart", tone: "orange" },
];

export class AccountsMis extends Component {
    static template = "dsl_sl_accountant_dashboard.AccountsMis";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.trendRef = useRef("trendCanvas");
        this.expenseRef = useRef("expenseCanvas");
        this.dailyRef = useRef("dailyCanvas");
        this.charts = [];
        this.hallBox = useRef("hallBox");

        this.state = useState({
            loading: true,
            failed: false,
            data: null,
            hallIds: [],
            hallDraft: [],
            hallMenuOpen: false,
            hallSearch: "",
            period: "this_month",
            method: "all",
            showEmpty: false,
        });

        onWillStart(async () => {
            await Promise.all([loadBundle("web.chartjs_lib"), this.load()]);
        });

        useEffect(
            () => {
                if (!this.state.loading && this.state.data && window.Chart) {
                    this.drawCharts();
                }
            },
            () => [this.state.loading, this.state.data]
        );

        onMounted(() => {
            this._outside = (ev) => {
                if (this.state.hallMenuOpen && this.hallBox.el && !this.hallBox.el.contains(ev.target)) {
                    this.state.hallMenuOpen = false;
                }
            };
            document.addEventListener("click", this._outside);
        });
        onWillUnmount(() => {
            this.destroyCharts();
            document.removeEventListener("click", this._outside);
        });
    }

    // ── data ─────────────────────────────────────────────────────────────
    async load() {
        this.state.loading = true;
        this.state.failed = false;
        try {
            this.state.data = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "get_accounts_mis_data",
                [],
                { hall_id: this.state.hallIds.length ? this.state.hallIds : "all", period: this.state.period }
            );
        } catch (err) {
            console.error("Accounts MIS load error:", err);
            this.state.failed = true;
            this.notification.add(err?.data?.message || "Could not load Accounts MIS.", { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── hall multi-select ────────────────────────────────────────────────
    get hallLabel() {
        const ids = this.state.hallIds;
        if (!ids.length) return "All Residences";
        const halls = this.state.data?.halls || [];
        if (ids.length === 1) {
            return halls.find((h) => h.id === ids[0])?.name || "1 residence";
        }
        return `${ids.length} residences`;
    }

    get filteredHalls() {
        const q = this.state.hallSearch.trim().toLowerCase();
        const halls = this.state.data?.halls || [];
        return q ? halls.filter((h) => h.name.toLowerCase().includes(q)) : halls;
    }

    toggleHallMenu() {
        this.state.hallMenuOpen = !this.state.hallMenuOpen;
        if (this.state.hallMenuOpen) {
            this.state.hallDraft = [...this.state.hallIds];
            this.state.hallSearch = "";
        }
    }

    toggleHall(id) {
        const d = this.state.hallDraft;
        const i = d.indexOf(id);
        if (i >= 0) d.splice(i, 1);
        else d.push(id);
    }

    clearHallDraft() {
        this.state.hallDraft = [];
    }

    selectVisibleHalls() {
        const ids = new Set(this.state.hallDraft);
        this.filteredHalls.forEach((h) => ids.add(h.id));
        this.state.hallDraft = [...ids];
    }

    applyHalls() {
        const all = this.state.data?.halls || [];
        // selecting every hall is the same as "All"
        this.state.hallIds = this.state.hallDraft.length === all.length ? [] : [...this.state.hallDraft];
        this.state.hallMenuOpen = false;
        this.load();
    }

    get hallScoped() {
        return this.state.hallIds.length > 0;
    }

    onPeriodChange(ev) {
        this.state.period = ev.target.value;
        this.load();
    }

    // ── formatting ───────────────────────────────────────────────────────
    fmt(n) {
        const sym = this.state.data?.currency_symbol || "৳";
        const v = Math.round(Number(n) || 0);
        return `${v < 0 ? "-" : ""}${sym} ${Math.abs(v).toLocaleString("en-IN")}`;
    }

    pct(part, whole) {
        if (!whole) return 0;
        return Math.max(0, Math.min(100, Math.round((part / whole) * 100)));
    }

    methodIcon(method) {
        return METHOD_ICONS[method] || "fa-bank";
    }

    // ── derived lists ────────────────────────────────────────────────────
    get methods() {
        const d = this.state.data;
        return d ? ["all", ...new Set(d.accounts.map((a) => a.method))] : ["all"];
    }

    get methodTotal() {
        return this.filteredAccounts.reduce((s, a) => s + a.balance, 0);
    }

    get filteredAccounts() {
        const d = this.state.data;
        if (!d) return [];
        return d.accounts.filter((a) => this.state.method === "all" || a.method === this.state.method);
    }

    get visibleAccounts() {
        const list = this.filteredAccounts;
        return this.state.showEmpty ? list : list.filter((a) => Math.round(a.balance) !== 0);
    }

    get emptyAccountCount() {
        return this.filteredAccounts.filter((a) => Math.round(a.balance) === 0).length;
    }

    get netPosition() {
        const d = this.state.data;
        if (!d) return 0;
        return d.liquidity.total + d.position.receivable - d.position.payable_total;
    }

    get attentionItems() {
        const a = this.state.data?.attention;
        if (!a) return [];
        const items = [
            { key: "overdue", n: a.overdue_partners, label: "residents have overdue dues", icon: "fa-exclamation-triangle", tone: "danger", go: () => this.openReceivables(true) },
            { key: "drafts", n: a.draft_invoices, label: "draft fee invoices to post", icon: "fa-file-text-o", tone: "warn", go: () => this.goTo("action_dsl_acc_collections") },
            { key: "clear", n: a.clearances, label: "tenancy clearances waiting for accounts", icon: "fa-check-circle", tone: "warn", go: () => this.goTo("action_dsl_acc_clearances") },
            { key: "utility", n: a.utility_bills, label: "utility bills waiting for approval", icon: "fa-bolt", tone: "warn", go: () => this.goTo("action_dsl_acc_payables") },
        ];
        if (a.vendor_overdue > 0) {
            items.push({ key: "vod", n: this.fmt(a.vendor_overdue), label: "vendor bills are overdue", icon: "fa-clock-o", tone: "danger", go: () => this.openPayables() });
        }
        if (a.vendor_due_week > 0) {
            items.push({ key: "vdw", n: this.fmt(a.vendor_due_week), label: "vendor bills fall due this week", icon: "fa-calendar", tone: "warn", go: () => this.openPayables() });
        }
        return items.filter((i) => i.n);
    }

    get reports() {
        return MIS_REPORTS;
    }

    get primaryReports() {
        return MIS_REPORTS.slice(0, 4);
    }

    get secondaryReports() {
        return MIS_REPORTS.slice(4);
    }

    // ── navigation / drill-down ──────────────────────────────────────────
    goTo(xmlId) {
        this.action.doAction(`dsl_sl_accountant_dashboard.${xmlId}`);
    }

    openReport(reportKey) {
        const report = MIS_REPORTS.find((r) => r.key === reportKey);
        this.action.doAction({
            type: "ir.actions.client",
            tag: "dsl_fin_reports_panel",
            name: report?.title || "Financial Report",
            target: "main",
            context: { default_report: reportKey },
        });
    }

    openAccount(card) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: card.name,
            res_model: "account.move.line",
            domain: [["account_id", "in", card.account_ids], ["parent_state", "=", "posted"]],
            views: [[false, "list"], [false, "form"]],
            context: { search_default_group_by_date: 0 },
        });
    }

    openReceivables(overdueOnly = false) {
        const domain = [
            ["move_type", "=", "out_invoice"], ["state", "=", "posted"],
            ["payment_state", "in", ["not_paid", "partial"]],
        ];
        if (overdueOnly) {
            domain.push(["invoice_date_due", "<", new Date().toISOString().slice(0, 10)]);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: overdueOnly ? "Overdue Student Invoices" : "Student Receivables",
            res_model: "account.move",
            domain,
            views: [[false, "list"], [false, "form"]],
            context: { default_move_type: "out_invoice" },
        });
    }

    openPayables() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Vendor Bills to Pay",
            res_model: "account.move",
            domain: [
                ["move_type", "=", "in_invoice"], ["state", "=", "posted"],
                ["payment_state", "in", ["not_paid", "partial"]],
            ],
            views: [[false, "list"], [false, "form"]],
            context: { default_move_type: "in_invoice" },
        });
    }

    openDebtor(debtor) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: debtor.name,
            res_model: "account.move",
            domain: [
                ["partner_id", "=", debtor.partner_id], ["move_type", "=", "out_invoice"],
                ["state", "=", "posted"], ["payment_state", "in", ["not_paid", "partial"]],
            ],
            views: [[false, "list"], [false, "form"]],
        });
    }

    openPayment(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.payment",
            res_id: id,
            views: [[false, "form"]],
        });
    }

    openCostCenter(row) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: row.name,
            res_model: "job.center",
            res_id: row.id,
            views: [[false, "form"]],
        });
    }

    // ── charts ───────────────────────────────────────────────────────────
    destroyCharts() {
        this.charts.forEach((c) => c.destroy());
        this.charts = [];
    }

    drawCharts() {
        const Chart = window.Chart;
        const d = this.state.data;
        this.destroyCharts();
        const grid = { color: "rgba(226, 232, 240, 0.7)" };
        const compact = (v) => (Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + "M" : Math.abs(v) >= 1e3 ? Math.round(v / 1e3) + "k" : v);

        if (this.trendRef.el) {
            this.charts.push(new Chart(this.trendRef.el.getContext("2d"), {
                type: "bar",
                data: {
                    labels: d.trend.map((t) => t.label),
                    datasets: [
                        { label: "Income", data: d.trend.map((t) => t.income), backgroundColor: "#059669", borderRadius: 4 },
                        { label: "Expense", data: d.trend.map((t) => t.expense), backgroundColor: "#dc2626", borderRadius: 4 },
                    ],
                },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    plugins: { legend: { position: "top", labels: { boxWidth: 10, font: { size: 11, weight: "600" } } } },
                    scales: { y: { beginAtZero: true, grid, ticks: { callback: compact, font: { size: 10 } } }, x: { grid: { display: false } } },
                },
            }));
        }

        if (this.expenseRef.el && d.expense_cats.length) {
            this.charts.push(new Chart(this.expenseRef.el.getContext("2d"), {
                type: "doughnut",
                data: {
                    labels: d.expense_cats.map((c) => c.label),
                    datasets: [{ data: d.expense_cats.map((c) => c.value), backgroundColor: PALETTE, borderColor: "#fff", borderWidth: 2 }],
                },
                options: {
                    responsive: true, maintainAspectRatio: false, cutout: "62%",
                    plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
                },
            }));
        }

        if (this.dailyRef.el) {
            this.charts.push(new Chart(this.dailyRef.el.getContext("2d"), {
                type: "bar",
                data: {
                    labels: d.daily.map((x) => x.label),
                    datasets: [{ label: "Collected", data: d.daily.map((x) => x.value), backgroundColor: "#0b5db5", borderRadius: 4 }],
                },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: { y: { beginAtZero: true, grid, ticks: { callback: compact, font: { size: 10 } } }, x: { grid: { display: false }, ticks: { font: { size: 9 }, maxRotation: 60 } } },
                },
            }));
        }
    }
}

registry.category("actions").add("dsl_sl_accountant_dashboard.accounts_mis", AccountsMis);
