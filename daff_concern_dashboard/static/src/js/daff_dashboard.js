/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, useRef, onWillStart, onWillUnmount } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { loadBundle } from "@web/core/assets";
import { useService } from "@web/core/utils/hooks";

export class CentralDashboard extends Component {
    static template = "daff_concern_dashboard.ConcernDashboard";

    setup() {
        this.notification = useService("notification");
        this.actionService = useService("action");
        this.chartRef = useRef("progressChart");
        this.trendChartRef = useRef("inlineTrendChart");
        this.mixChartRef = useRef("inlineMixChart");
        this.chart = null;
        this.trendChart = null;
        this.mixChart = null;

        this.state = useState({
            date_from: "",
            date_to: "",
            graph_date_from: "",
            graph_date_to: "",
            activePreset: "",
            activeTab: "all",
            trendMode: "overview",
            mixMode: "balance",
            submitted: false,
            loading: false,
            graphLoading: false,
            table1: [],
            table2: null,
            table3a: [],
            table3b: [],
            table3c: [],
            table3d: [],
            table3e: [],
            table3f: [],
            monthly_overview_graph_data: [],
            chart_metrics: {},
            showGraph: false,
            graphTitle: "",
            currentGraphType: "",
            message: "Concern Dashboard",
            year: "",
            from_month: "",
            to_month: "",
            from_date_formatted: "",
            to_date_formatted: "",
            currency_symbol: "",
            company_id: null,
            company_name: "",
            company_address: "",
            company_website: "",
            printed_by: "",
            print_datetime: "",
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
        });

        onWillUnmount(() => {
            this._destroyAllCharts();
            this._cleanupPrintMode();
        });
    }

    // =====================
    // COMPUTED DATA GETTERS
    // =====================
    get collectionStats() {
        const m = this.state.chart_metrics || {};
        const total = m.total_invoice || 0;
        const collected = Math.max(0, m.invoice_collection || 0);
        const due = Math.max(0, m.current_due_invoice || 0);
        const denom = total > 0 ? total : (collected + due);
        const collectedPct = denom > 0 ? Math.min(100, Math.round((collected / denom) * 100)) : 0;
        const duePct = denom > 0 ? Math.max(0, 100 - collectedPct) : 0;
        return { collectedPct, duePct, hasData: denom > 0 };
    }

    get paymentStats() {
        const m = this.state.chart_metrics || {};
        const total = m.total_bill || 0;
        const paid = Math.max(0, m.bill_payment || 0);
        const due = Math.max(0, m.current_due_bill || 0);
        const denom = total > 0 ? total : (paid + due);
        const paidPct = denom > 0 ? Math.min(100, Math.round((paid / denom) * 100)) : 0;
        const duePct = denom > 0 ? Math.max(0, 100 - paidPct) : 0;
        return { paidPct, duePct, hasData: denom > 0 };
    }

    get kpiCards() {
        const closingBal = this.state.table3a.length ? this.state.table3a[0].name : "—";
        const row3b = this.state.table3b.length ? this.state.table3b[0] : null;
        const row3c = this.state.table3c.length ? this.state.table3c[0] : null;
        const pnlRow = this.state.table3d.find((r) => r.heading === "Net Profit/Loss") || null;
        const coll = this.collectionStats;
        const pay = this.paymentStats;

        return [
            {
                key: "closing",
                label: "Closing Bank & Cash",
                value: closingBal,
                subLabel: "Liquid Balance",
                subValue: "As of End Date",
                badge: "",
                progressPct: null,
                icon: "fa-university",
                tone: "indigo",
            },
            {
                key: "collection",
                label: "Total Collection",
                value: row3b ? row3b.data5 : "—",
                subLabel: "Current Due",
                subValue: row3b ? row3b.data3 : "",
                badge: coll.hasData ? `${coll.collectedPct}% collected` : "",
                progressPct: coll.hasData ? coll.collectedPct : null,
                icon: "fa-arrow-circle-down",
                tone: "emerald",
            },
            {
                key: "payment",
                label: "Total Payment",
                value: row3c ? row3c.data5 : "—",
                subLabel: "Current Due",
                subValue: row3c ? row3c.data3 : "",
                badge: pay.hasData ? `${pay.paidPct}% paid` : "",
                progressPct: pay.hasData ? pay.paidPct : null,
                icon: "fa-arrow-circle-up",
                tone: "amber",
            },
            {
                key: "pnl",
                label: "Net Profit / Loss",
                value: pnlRow ? pnlRow.data2 : "—",
                subLabel: "Target",
                subValue: pnlRow ? pnlRow.data1 : "",
                badge: pnlRow ? pnlRow.data3 : "",
                progressPct: null,
                icon: "fa-line-chart",
                tone: pnlRow && pnlRow.is_alert ? "rose" : "teal",
            },
        ];
    }

    get pairedTable3f() {
        const map = {};
        for (const row of this.state.table3f || []) {
            map[row.heading] = row.name;
        }
        return [
            {
                key: "rent",
                label: "Office Rent",
                icon: "fa-building-o",
                paid: map["Office Rent"] || "N/A",
                due: map["Office Rent Due"] || "N/A",
            },
            {
                key: "common_fund",
                label: "Common Fund",
                icon: "fa-handshake-o",
                paid: map["Common Fund Payment"] || "N/A",
                due: map["Common Fund Due"] || "N/A",
            },
            {
                key: "remuneration",
                label: "Remuneration",
                icon: "fa-money",
                paid: map["Remuneration Payment"] || "N/A",
                due: map["Remuneration Due Balance"] || "N/A",
            },
            {
                key: "tax_vat",
                label: "Tax & VAT",
                icon: "fa-percent",
                paid: map["Tax & VAT Payment"] || "N/A",
                due: map["Tax & VAT Payable"] || "N/A",
            },
        ];
    }

    get reserveTable3f() {
        const map = {};
        for (const row of this.state.table3f || []) {
            map[row.heading] = row.name;
        }
        return [
            {
                key: "gf_reserve",
                label: "G.F Reserve Fund / Bank Balance",
                icon: "fa-shield",
                value: map["G.F Reserve Fund/Bank Balance"] || "N/A",
            },
            {
                key: "emp_loan",
                label: "Advance / Personal Employee Loan",
                icon: "fa-id-card-o",
                value: map["Advance Payment / Personal Employees Loan"] || "N/A",
            },
        ];
    }

    get _table1Map() {
        const m = {};
        for (const row of this.state.table1 || []) {
            m[row.heading] = row.name;
        }
        return m;
    }

    get hasConcernManagementData() {
        return Boolean((this.state.table1 && this.state.table1.length) || this.state.table2);
    }

    get managementStats() {
        const t1 = this._table1Map;
        const t2 = this.state.table2 || {};
        return [
            { key: "students", label: "Total Students", value: this.formatDisplayValue(t1["Total No of Students"]), icon: "fa-graduation-cap", tone: "indigo" },
            { key: "employees", label: "Total Employees", value: this.formatDisplayValue(t1["Total No of Employees"]), icon: "fa-users", tone: "teal" },
            { key: "leads", label: "Total Leads", value: this.formatDisplayValue(t2.total_lead), icon: "fa-bullhorn", tone: "amber" },
            { key: "sales", label: "Admissions / Sales", value: this.formatDisplayValue(t2.total_sales), icon: "fa-check-circle", tone: "emerald" },
            { key: "meetings", label: "Meetings Held", value: this.formatDisplayValue(t1["Meetings Held This Month"]), icon: "fa-calendar", tone: "blue" },
            { key: "decisions", label: "Meeting Decisions", value: this.formatDisplayValue(t1["Total Decision from Meeting"]), icon: "fa-gavel", tone: "purple" },
            { key: "implemented", label: "Implemented", value: this.formatDisplayValue(t2.decision_implemented), icon: "fa-rocket", tone: "emerald" },
            { key: "visits", label: "Compliance Visits", value: this.formatDisplayValue(t1["No. of Compliance Visit"]), icon: "fa-shield", tone: "rose" },
        ];
    }

    get leadershipTiers() {
        const t1 = this._table1Map;
        const t2 = this.state.table2 || {};
        const items = [
            { key: "lead", role: "Leadership Role", name: this.formatDisplayValue(t1["Leadership Role"]), tone: "indigo" },
            { key: "t1", role: "1st Tier Leader", name: this.formatDisplayValue(t2.first_tier_leader), tone: "emerald" },
            { key: "t2", role: "2nd Tier Leader", name: this.formatDisplayValue(t2.second_tier_leader), tone: "amber" },
            { key: "t3", role: "3rd Tier Leader", name: this.formatDisplayValue(t2.third_tier_leader), tone: "teal" },
        ];
        return items.map((item) => ({
            ...item,
            initials: this._getInitials(item.name),
        }));
    }

    get supportTeam() {
        const t1 = this._table1Map;
        const t2 = this.state.table2 || {};
        return [
            { key: "corp", label: "Corporate Coordinator", value: this.formatDisplayValue(t1["Corporate Coordinator"]) },
            { key: "bd", label: "Business Dev. Coordinator", value: this.formatDisplayValue(t1["Business Development Coordinator"]) },
            { key: "acc", label: "Accounts Support", value: this.formatDisplayValue(t1["Accounts Support"]) },
            { key: "hr", label: "HR Support", value: this.formatDisplayValue(t1["HR Support"]) },
            { key: "sm", label: "Social Media Support", value: this.formatDisplayValue(t1["Social Media Support"]) },
            { key: "web", label: "Website Lookafter", value: this.formatDisplayValue(t1["Website Lookafter"]) },
            { key: "wiki", label: "Wiki Maintain", value: this.formatDisplayValue(t1["Wiki Maintain"]) },
            { key: "backup", label: "Data Backup", value: this.formatDisplayValue(t1["Data Backup"]) },
            { key: "audit", label: "Yearly Audit Status", value: this.formatDisplayValue(t1["Yearly Audit Status"]) },
            { key: "report", label: "Report Submission", value: this.formatDisplayValue(t2.report_submission) },
        ];
    }

    get digitalLinks() {
        const t2 = this.state.table2 || {};
        return [
            { key: "website", label: "Website", url: t2.website_link, icon: "fa-globe", tone: "indigo" },
            { key: "fb", label: "Facebook", url: t2.fb_page, icon: "fa-facebook-square", tone: "blue" },
            { key: "wiki", label: "Wiki", url: t2.wiki_link, icon: "fa-book", tone: "teal" },
            { key: "erp", label: "ERP / SmartEdu", url: t2.erp_link, icon: "fa-graduation-cap", tone: "purple" },
            { key: "sop", label: "Org. SOP", url: t2.organizational_sop, icon: "fa-file-text-o", tone: "slate" },
        ];
    }

    get mixLegendItems() {
        const map3e = {};
        for (const row of this.state.table3e || []) {
            map3e[row.heading] = row.name;
        }
        if (this.state.mixMode === "balance") {
            return [
                { key: "asset", label: "Total Asset", value: map3e["Total Asset"] || "0", color: "#4f46e5" },
                { key: "liability", label: "Total Liability", value: map3e["Total Liability"] || "0", color: "#f59e0b" },
                { key: "equity", label: "Total Equity", value: map3e["Total Equity"] || "0", color: "#10b981" },
            ];
        }
        return [
            { key: "rec", label: "Receivable", value: map3e["Receivable"] || "0", color: "#0ea5e9" },
            { key: "pay", label: "Payables", value: map3e["Payables"] || "0", color: "#ef4444" },
        ];
    }

    get graphTypes() {
        return ["Income", "Expense", "Net Profit/Loss"];
    }

    // =====================
    // HELPERS
    // =====================
    _getInitials(name) {
        if (!name || name === "N/A") {
            return "—";
        }
        const words = String(name).trim().split(/\s+/).filter(Boolean);
        if (words.length === 1) {
            return words[0].slice(0, 2).toUpperCase();
        }
        return (words[0][0] + words[1][0]).toUpperCase();
    }

    isNA(val) {
        return !val || val === "N/A";
    }

    formatDisplayValue(val) {
        if (val === 0) {
            return "0";
        }
        return val ? String(val) : "N/A";
    }

    getProgressWidth(pctStr) {
        if (!pctStr) {
            return "0%";
        }
        const num = parseFloat(String(pctStr).replace(/[^0-9.-]/g, ""));
        if (isNaN(num)) {
            return "0%";
        }
        const clamped = Math.min(100, Math.max(0, Math.abs(num)));
        return `${clamped}%`;
    }

    parseRemarks(text) {
        if (!text) {
            return [];
        }
        return String(text)
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean)
            .map((line, index) => {
                const sepIdx = line.indexOf("|");
                if (sepIdx !== -1) {
                    return {
                        key: `${index}-${line.slice(0, 20)}`,
                        date: line.slice(0, sepIdx).trim(),
                        text: line.slice(sepIdx + 1).trim(),
                    };
                }
                return {
                    key: `${index}-${line.slice(0, 20)}`,
                    date: "",
                    text: line,
                };
            });
    }

    // =====================
    // CHART LIFECYCLE
    // =====================
    _destroyChartInstance(instanceRef, canvasEl) {
        try {
            if (canvasEl && typeof Chart !== "undefined" && Chart.getChart) {
                const existing = Chart.getChart(canvasEl);
                if (existing) {
                    existing.destroy();
                }
            }
        } catch (err) {
            console.warn("Error clearing chart canvas:", err);
        }
        if (instanceRef) {
            try {
                instanceRef.destroy();
            } catch (err) {
                console.warn("Error destroying chart:", err);
            }
        }
    }

    _destroyChart() {
        const canvas = this.chartRef.el || document.getElementById("progressChart");
        this._destroyChartInstance(this.chart, canvas);
        this.chart = null;
    }

    _destroyInlineCharts() {
        this._destroyChartInstance(this.trendChart, this.trendChartRef.el);
        this.trendChart = null;
        this._destroyChartInstance(this.mixChart, this.mixChartRef.el);
        this.mixChart = null;
    }

    _destroyAllCharts() {
        this._destroyChart();
        this._destroyInlineCharts();
    }

    _scheduleInlineCharts() {
        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                this._renderInlineTrendChart();
                this._renderInlineMixChart();
            });
        });
    }

    _renderInlineTrendChart() {
        const ctx = this.trendChartRef.el;
        if (!ctx || typeof Chart === "undefined") {
            return;
        }
        this._destroyChartInstance(this.trendChart, ctx);
        this.trendChart = null;

        const graphData = this.state.monthly_overview_graph_data || [];
        const labels = graphData.map((r) => r.month);
        const mode = this.state.trendMode;
        const symbol = this.state.currency_symbol ? ` ${this.state.currency_symbol}` : "";

        let datasets = [];
        if (mode === "overview") {
            const incomeVals = graphData.map((r) => (r["Income"] && r["Income"].actual) || 0);
            const expenseVals = graphData.map((r) => Math.abs((r["Expense"] && r["Expense"].actual) || 0));
            const pnlVals = graphData.map((r) => (r["Net Profit/Loss"] && r["Net Profit/Loss"].actual) || 0);

            datasets = [
                {
                    type: "bar",
                    label: "Income",
                    data: incomeVals,
                    backgroundColor: "rgba(16, 185, 129, 0.78)",
                    borderColor: "#10b981",
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 26,
                },
                {
                    type: "bar",
                    label: "Expense",
                    data: expenseVals,
                    backgroundColor: "rgba(244, 63, 94, 0.75)",
                    borderColor: "#f43f5e",
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 26,
                },
                {
                    type: "line",
                    label: "Net Profit / Loss",
                    data: pnlVals,
                    borderColor: "#4f46e5",
                    backgroundColor: "rgba(79, 70, 229, 0.12)",
                    borderWidth: 2.5,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    pointBackgroundColor: "#ffffff",
                    pointBorderColor: "#4f46e5",
                    pointBorderWidth: 2,
                    tension: 0.35,
                    fill: false,
                },
            ];
        } else {
            const isExpense = mode === "Expense";
            const targetVals = graphData.map((r) => (r[mode] && r[mode].target) || 0);
            const actualVals = graphData.map((r) => {
                const raw = (r[mode] && r[mode].actual) || 0;
                return isExpense ? Math.abs(raw) : raw;
            });
            const actualColors = graphData.map((r) => {
                const rawT = (r[mode] && r[mode].target) || 0;
                const rawA = (r[mode] && r[mode].actual) || 0;
                const dispA = isExpense ? Math.abs(rawA) : rawA;
                const isBad = isExpense ? (rawT > 0 && dispA > rawT) : rawA < 0;
                return isBad ? "rgba(239, 68, 68, 0.78)" : "rgba(16, 185, 129, 0.78)";
            });

            datasets = [
                {
                    type: "bar",
                    label: "Target",
                    data: targetVals,
                    backgroundColor: "rgba(99, 102, 241, 0.72)",
                    borderColor: "#6366f1",
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 28,
                },
                {
                    type: "bar",
                    label: "Actual",
                    data: actualVals,
                    backgroundColor: actualColors,
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 28,
                },
            ];
        }

        this.trendChart = new Chart(ctx, {
            type: "bar",
            data: { labels, datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: {
                        display: true,
                        position: "top",
                        align: "end",
                        labels: {
                            usePointStyle: true,
                            pointStyle: "circle",
                            boxWidth: 8,
                            font: { size: 11, weight: "600" },
                            color: "#475569",
                        },
                    },
                    tooltip: {
                        backgroundColor: "rgba(15, 23, 42, 0.94)",
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
                            label: (context) => {
                                const val = context.parsed.y || 0;
                                return ` ${context.dataset.label}: ${val.toLocaleString()}${symbol}`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { color: "#64748b", font: { size: 11 } },
                    },
                    y: {
                        beginAtZero: true,
                        grid: { color: "rgba(226, 232, 240, 0.75)" },
                        ticks: { color: "#64748b", font: { size: 11 } },
                    },
                },
            },
        });
    }

    _renderInlineMixChart() {
        const ctx = this.mixChartRef.el;
        if (!ctx || typeof Chart === "undefined") {
            return;
        }
        this._destroyChartInstance(this.mixChart, ctx);
        this.mixChart = null;

        const m = this.state.chart_metrics || {};
        const symbol = this.state.currency_symbol ? ` ${this.state.currency_symbol}` : "";
        let labels;
        let values;
        let colors;

        if (this.state.mixMode === "balance") {
            labels = ["Total Asset", "Total Liability", "Total Equity"];
            values = [m.total_asset || 0, m.total_liability || 0, m.total_equity || 0];
            colors = ["#4f46e5", "#f59e0b", "#10b981"];
        } else {
            labels = ["Receivable", "Payables"];
            values = [m.receivable || 0, m.payables || 0];
            colors = ["#0ea5e9", "#ef4444"];
        }

        const total = values.reduce((acc, v) => acc + v, 0);
        const displayValues = total > 0 ? values : [1];
        const displayColors = total > 0 ? colors : ["#e2e8f0"];
        const displayLabels = total > 0 ? labels : ["No Balance Data"];

        this.mixChart = new Chart(ctx, {
            type: "doughnut",
            data: {
                labels: displayLabels,
                datasets: [
                    {
                        data: displayValues,
                        backgroundColor: displayColors,
                        borderColor: "#ffffff",
                        borderWidth: 3,
                        hoverOffset: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "66%",
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        enabled: total > 0,
                        backgroundColor: "rgba(15, 23, 42, 0.94)",
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
                            label: (context) => {
                                const val = context.parsed || 0;
                                const pct = total > 0 ? ((val / total) * 100).toFixed(1) : "0.0";
                                return ` ${context.label}: ${val.toLocaleString()}${symbol} (${pct}%)`;
                            },
                        },
                    },
                },
            },
        });
    }

    // =====================
    // UI ACTIONS
    // =====================
    setActiveTab(tab) {
        this.state.activeTab = tab;
        if (tab === "all" || tab === "financial") {
            this._scheduleInlineCharts();
        } else {
            this._destroyInlineCharts();
        }
    }

    setTrendMode(mode) {
        this.state.trendMode = mode;
        requestAnimationFrame(() => this._renderInlineTrendChart());
    }

    setMixMode(mode) {
        this.state.mixMode = mode;
        requestAnimationFrame(() => this._renderInlineMixChart());
    }

    openCreateConcernData() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Concern Data",
            res_model: "concern.data",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
            context: {
                default_year: this.state.year || String(new Date().getFullYear()),
                default_date: this.state.date_to || this._toIsoDate(new Date()),
            },
        });
    }

    _cleanupPrintMode() {
        document.body.classList.remove("daff-dashboard-printing");
        const styleEl = document.getElementById("daff-print-page-style");
        if (styleEl) {
            styleEl.remove();
        }
    }

    _toIsoDate(dateObj) {
        const y = dateObj.getFullYear();
        const m = String(dateObj.getMonth() + 1).padStart(2, "0");
        const d = String(dateObj.getDate()).padStart(2, "0");
        return `${y}-${m}-${d}`;
    }

    applyPreset(preset) {
        const now = new Date();
        const year = now.getFullYear();
        const month = now.getMonth();
        let start;
        let end;

        if (preset === "this_month") {
            start = new Date(year, month, 1);
            end = new Date(year, month + 1, 0);
        } else if (preset === "last_month") {
            start = new Date(year, month - 1, 1);
            end = new Date(year, month, 0);
        } else if (preset === "this_quarter") {
            const qStartMonth = Math.floor(month / 3) * 3;
            start = new Date(year, qStartMonth, 1);
            end = new Date(year, qStartMonth + 3, 0);
        } else if (preset === "this_year") {
            start = new Date(year, 0, 1);
            end = new Date(year, 11, 31);
        } else {
            return;
        }

        this.state.activePreset = preset;
        this.state.date_from = this._toIsoDate(start);
        this.state.date_to = this._toIsoDate(end);
        this.onSubmit();
    }

    onDateChange(field) {
        return (ev) => {
            this.state[field] = ev.target.value;
            if (field === "date_from" || field === "date_to") {
                this.state.activePreset = "";
            }
        };
    }

    onPrint() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, "0");
        this.state.print_datetime = `${pad(now.getDate())}/${pad(now.getMonth() + 1)}/${now.getFullYear()}, ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;

        const originalTitle = document.title;
        document.title = "";

        this._cleanupPrintMode();
        const styleEl = document.createElement("style");
        styleEl.id = "daff-print-page-style";
        styleEl.textContent = "@page { size: A4 portrait; margin: 12mm 12mm 14mm 12mm; }";
        document.head.appendChild(styleEl);
        document.body.classList.add("daff-dashboard-printing");

        const cleanup = () => {
            document.title = originalTitle;
            this._cleanupPrintMode();
        };
        window.addEventListener("afterprint", cleanup, { once: true });

        requestAnimationFrame(() => {
            window.print();
            setTimeout(cleanup, 500);
        });
    }

    onReload() {
        this._destroyAllCharts();
        this.state.submitted = false;
        this.state.loading = false;
        this.state.showGraph = false;
        this.state.activePreset = "";
        this.state.activeTab = "all";
        this.state.trendMode = "overview";
        this.state.mixMode = "balance";
        this.state.date_from = "";
        this.state.date_to = "";
        this.state.graph_date_from = "";
        this.state.graph_date_to = "";
        this.state.table1 = [];
        this.state.table2 = null;
        this.state.table3a = [];
        this.state.table3b = [];
        this.state.table3c = [];
        this.state.table3d = [];
        this.state.table3e = [];
        this.state.table3f = [];
        this.state.monthly_overview_graph_data = [];
        this.state.chart_metrics = {};
        this.state.year = "";
        this.state.from_month = "";
        this.state.to_month = "";
        this.state.from_date_formatted = "";
        this.state.to_date_formatted = "";
        this.state.company_id = null;
        this.state.company_name = "";
        this.state.company_address = "";
        this.state.company_website = "";
        this.state.printed_by = "";
    }

    _formatHeaderDates() {
        const monthNames = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ];
        if (this.state.date_from) {
            const parts = this.state.date_from.split("-");
            if (parts.length === 3) {
                this.state.year = parts[0];
                const fromMonth = monthNames[parseInt(parts[1], 10) - 1] || "";
                this.state.from_month = fromMonth;
                this.state.from_date_formatted = `${fromMonth}(${parts[2]}/${parts[1]}/${parts[0].slice(-2)})`;
            }
        }
        if (this.state.date_to) {
            const parts = this.state.date_to.split("-");
            if (parts.length === 3) {
                const toMonth = monthNames[parseInt(parts[1], 10) - 1] || "";
                this.state.to_month = toMonth;
                this.state.to_date_formatted = `${toMonth}(${parts[2]}/${parts[1]}/${parts[0].slice(-2)})`;
            }
        }
    }

    _validateDates(dateFrom, dateTo) {
        if (!dateFrom || !dateTo) {
            this.notification.add("Please select both Start Date and End Date.", {
                type: "warning",
            });
            return false;
        }
        if (dateFrom > dateTo) {
            this.notification.add("End Date cannot be earlier than Start Date.", {
                type: "warning",
            });
            return false;
        }
        return true;
    }

    async onSubmit() {
        if (!this._validateDates(this.state.date_from, this.state.date_to)) {
            return;
        }

        this._formatHeaderDates();
        this._destroyInlineCharts();
        this.state.submitted = true;
        this.state.loading = true;

        try {
            const result = await rpc("/web/dataset/call_kw", {
                model: "concern.data",
                method: "get_message",
                args: [],
                kwargs: {
                    date_from: this.state.date_from,
                    date_to: this.state.date_to,
                },
            });

            this.state.table1 = result.table1_data || [];
            this.state.table2 = result.table2_data || null;
            this.state.table3a = result.table3a_data || [];
            this.state.table3b = result.table3b_data || [];
            this.state.table3c = result.table3c_data || [];
            this.state.table3d = result.table3d_data || [];
            this.state.monthly_overview_graph_data = result.monthly_overview_graph_data || [];
            this.state.chart_metrics = result.chart_metrics || {};
            this.state.table3e = result.table3e_data || [];
            this.state.table3f = result.table3f_data || [];
            this.state.currency_symbol = result.currency_symbol || "";
            this.state.company_id = result.company_id || null;
            this.state.company_name = result.company_name || "";
            this.state.company_address = result.company_address || "";
            this.state.company_website = result.company_website || "";
            this.state.printed_by = result.printed_by || "";
            this.state.message = result.message || "Data loaded successfully!";
        } catch (err) {
            console.error("Error loading Concern Dashboard:", err);
            this.notification.add("Failed to load dashboard data. Please try again.", {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
            if (this.state.activeTab === "all" || this.state.activeTab === "financial") {
                this._scheduleInlineCharts();
            }
        }
    }

    // =====================
    // EXPANDED GRAPH MODAL
    // =====================
    _setGraphMeta(heading) {
        this.state.currentGraphType = heading;
        if (heading === "Income") {
            this.state.graphTitle = "Income Growth";
        } else if (heading === "Expense") {
            this.state.graphTitle = "Expense Growth";
        } else if (heading === "Net Profit/Loss") {
            this.state.graphTitle = "Net Profit/Loss Growth";
        }
    }

    openGraph(row, isUpdate = false) {
        const heading = (row && row.heading) || (this.state.trendMode !== "overview" ? this.state.trendMode : "Income");
        this._setGraphMeta(heading);
        this.state.showGraph = true;

        if (!isUpdate) {
            this.state.graph_date_from = this.state.date_from;
            this.state.graph_date_to = this.state.date_to;
        }

        requestAnimationFrame(() => this._renderModalChart(heading));
    }

    switchGraphType(heading) {
        if (this.state.currentGraphType === heading) {
            return;
        }
        this._setGraphMeta(heading);
        requestAnimationFrame(() => this._renderModalChart(heading));
    }

    onBackdropClick(ev) {
        if (ev.target === ev.currentTarget) {
            this.closeGraph();
        }
    }

    _renderModalChart(heading) {
        const ctx = this.chartRef.el || document.getElementById("progressChart");
        if (!ctx || typeof Chart === "undefined") {
            return;
        }

        const graphData = this.state.monthly_overview_graph_data || [];
        const isExpense = heading === "Expense";
        const symbol = this.state.currency_symbol ? ` ${this.state.currency_symbol}` : "";

        const labels = graphData.map((r) => r.month);
        const targetValues = [];
        const actualValues = [];
        const targetBackgroundColors = [];
        const targetBorderColors = [];
        const actualBackgroundColors = [];
        const actualBorderColors = [];

        for (const r of graphData) {
            const entry = r[heading] || {};
            const rawTarget = entry.target || 0;
            const rawActual = entry.actual || 0;
            const displayActual = isExpense ? Math.abs(rawActual) : rawActual;

            targetValues.push(rawTarget);
            actualValues.push(displayActual);

            targetBackgroundColors.push("rgba(99, 102, 241, 0.72)");
            targetBorderColors.push("rgba(99, 102, 241, 1)");

            const isBad = isExpense
                ? (rawTarget > 0 && displayActual > rawTarget)
                : rawActual < 0;

            if (isBad) {
                actualBackgroundColors.push("rgba(239, 68, 68, 0.72)");
                actualBorderColors.push("rgba(239, 68, 68, 1)");
            } else {
                actualBackgroundColors.push("rgba(16, 185, 129, 0.72)");
                actualBorderColors.push("rgba(16, 185, 129, 1)");
            }
        }

        this._destroyChart();

        this.chart = new Chart(ctx, {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: "Monthly Target",
                        data: targetValues,
                        backgroundColor: targetBackgroundColors,
                        borderColor: targetBorderColors,
                        borderWidth: 1.5,
                        borderRadius: 6,
                        maxBarThickness: 36,
                    },
                    {
                        label: "Monthly Actual",
                        data: actualValues,
                        backgroundColor: actualBackgroundColors,
                        borderColor: actualBorderColors,
                        borderWidth: 1.5,
                        borderRadius: 6,
                        maxBarThickness: 36,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: "top",
                        labels: {
                            usePointStyle: true,
                            pointStyle: "circle",
                            font: { size: 12, weight: "600" },
                            color: "#475569",
                        },
                    },
                    title: { display: false },
                    tooltip: {
                        backgroundColor: "rgba(15, 23, 42, 0.94)",
                        titleFont: { size: 13, weight: "bold" },
                        bodyFont: { size: 12 },
                        padding: 12,
                        cornerRadius: 8,
                        callbacks: {
                            label: (context) => {
                                const r = graphData[context.dataIndex];
                                if (!r) return "";

                                const entry = r[heading] || {};
                                const targetNum = entry.target || 0;
                                const rawActual = entry.actual || 0;
                                const actualNum = isExpense ? Math.abs(rawActual) : rawActual;
                                const diff = isExpense
                                    ? targetNum - actualNum
                                    : actualNum - targetNum;

                                let pctStr = "";
                                if (targetNum !== 0) {
                                    const pct = (actualNum / Math.abs(targetNum)) * 100;
                                    pctStr = ` (${pct.toFixed(2)}%)`;
                                }
                                const sign = diff >= 0 ? "+" : "";

                                if (context.datasetIndex === 0) {
                                    return `Target: ${targetNum.toLocaleString()}${symbol}`;
                                }
                                const diffLabel = isExpense ? "Variance" : "Growth";
                                return `Actual: ${actualNum.toLocaleString()}${symbol}${pctStr} | ${diffLabel}: ${sign}${diff.toLocaleString()}${symbol}`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        offset: true,
                        ticks: { autoSkip: false, color: "#64748b" },
                        grid: { display: false },
                    },
                    y: {
                        beginAtZero: true,
                        ticks: { color: "#64748b" },
                        grid: { color: "rgba(226, 232, 240, 0.7)" },
                    },
                },
            },
        });
    }

    closeGraph() {
        this.state.showGraph = false;
        this._destroyChart();
    }

    async updateGraph() {
        if (!this._validateDates(this.state.graph_date_from, this.state.graph_date_to)) {
            return;
        }

        this._destroyChart();
        this.state.graphLoading = true;

        try {
            const result = await rpc("/web/dataset/call_kw", {
                model: "concern.data",
                method: "get_graph_data",
                args: [],
                kwargs: {
                    date_from: this.state.graph_date_from,
                    date_to: this.state.graph_date_to,
                },
            });
            this.state.monthly_overview_graph_data = result.monthly_overview_graph_data || [];
            if (result.currency_symbol) {
                this.state.currency_symbol = result.currency_symbol;
            }
            this.openGraph({ heading: this.state.currentGraphType }, true);
        } catch (err) {
            console.error("Error updating graph data:", err);
            this.notification.add("Failed to update graph data. Please try again.", {
                type: "danger",
            });
        } finally {
            this.state.graphLoading = false;
        }
    }
}

registry.category("actions").add("daff_concern_dashboard", CentralDashboard);
