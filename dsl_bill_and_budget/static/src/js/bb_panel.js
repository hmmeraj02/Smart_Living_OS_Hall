/** @odoo-module **/

import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";

const KINDS = [
    { key: "budgets", label: "Budgets", icon: "fa-pie-chart", tone: "accent", model: "job.summary",
      desc: "Cost estimates sent for approval" },
    { key: "advances", label: "Advances", icon: "fa-money", tone: "warning", model: "cost.advance",
      desc: "Money requested before the work starts" },
    { key: "bills", label: "Bills & Adjustments", icon: "fa-file-text-o", tone: "success", model: "bill.adjustment",
      desc: "Vendor bills and advance adjustments" },
    { key: "centers", label: "Cost Centers", icon: "fa-bullseye", tone: "purple", model: "job.center",
      desc: "Budget vs actual for every cost center" },
];
const STATES = [
    { key: "", label: "All" },
    { key: "draft", label: "Draft" },
    { key: "forwarded", label: "Forwarded" },
    { key: "approved", label: "Approved" },
    { key: "paid", label: "Paid" },
    { key: "rejected", label: "Rejected" },
];

export class BbPanel extends Component {
    static template = "dsl_bill_and_budget.BbPanel";
    Math = Math;
    static props = {
        embedded: { type: Boolean, optional: true },
        hallId: { type: [Number, String, Boolean], optional: true },
        "*": true,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.kinds = KINDS;
        this.states = STATES;
        this.state = useState({
            ready: false,
            loading: false,
            error: "",
            view: "home", // home | list
            kind: "budgets",
            options: { halls: [], currency: "৳" },
            hall_ids: [],
            period: "all",
            search: "",
            stateFilter: "",
            mine: false,
            newOpen: false,
            home: null,
            list: { rows: [], total: 0, sums: null },
            limit: 40,
        });
        onWillStart(async () => {
            this.state.options = await this.orm.call("dsl.bb.panel", "get_options", []);
            this._syncHall(this.props.hallId);
            this.state.ready = true;
            await this.load();
        });
        onWillUpdateProps((next) => {
            if (next.hallId !== undefined && next.hallId !== this.props.hallId) {
                this._syncHall(next.hallId);
                this.load();
            }
        });
    }

    _syncHall(hallId) {
        const id = parseInt(hallId, 10);
        this.state.hall_ids = hallId && hallId !== "all" && id ? [id] : [];
    }

    get filters() {
        const s = this.state;
        const f = { hall_ids: s.hall_ids, state: s.stateFilter, mine: s.mine, search: s.search };
        const today = new Date();
        const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
        if (s.period === "month") {
            f.date_from = iso(new Date(today.getFullYear(), today.getMonth(), 1));
        } else if (s.period === "year") {
            f.date_from = iso(new Date(today.getFullYear(), 0, 1));
        }
        return f;
    }

    // ---------------------------------------------------------------- data
    async load() {
        if (!this.state.ready) {
            return;
        }
        this.state.loading = true;
        this.state.error = "";
        try {
            if (this.state.view === "home") {
                this.state.home = await this.orm.call("dsl.bb.panel", "get_home", [this.filters]);
            } else {
                await this.loadList(true);
            }
        } catch (e) {
            this.state.error = (e && e.data && e.data.message) || (e && e.message) || "Could not load data.";
        } finally {
            this.state.loading = false;
        }
    }

    async loadList(reset = true) {
        const res = await this.orm.call("dsl.bb.panel", "get_list", [
            this.state.kind, this.filters, reset ? 0 : this.state.list.rows.length, this.state.limit,
        ]);
        this.state.list = reset ? res : { ...res, rows: this.state.list.rows.concat(res.rows) };
    }

    async loadMore() {
        this.state.loading = true;
        try {
            await this.loadList(false);
        } finally {
            this.state.loading = false;
        }
    }

    // ---------------------------------------------------------------- navigation
    openKind(key, stateFilter = "") {
        this.state.view = "list";
        this.state.kind = key;
        this.state.stateFilter = stateFilter;
        this.state.mine = false;
        this.state.search = "";
        this.load();
    }

    goHome() {
        this.state.view = "home";
        this.state.stateFilter = "";
        this.state.mine = false;
        this.state.search = "";
        this.load();
    }

    get currentKind() {
        return KINDS.find((k) => k.key === this.state.kind);
    }

    setState(key) {
        this.state.stateFilter = key;
        this.load();
    }

    toggleMine() {
        this.state.mine = !this.state.mine;
        this.load();
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        clearTimeout(this._t);
        this._t = setTimeout(() => this.load(), 350);
    }

    onHall(ev) {
        const v = parseInt(ev.target.value, 10);
        this.state.hall_ids = v ? [v] : [];
        this.load();
    }

    onPeriod(ev) {
        this.state.period = ev.target.value;
        this.load();
    }

    // ---------------------------------------------------------------- records
    openRecord(model, id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    newRecord(model) {
        this.state.newOpen = false;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async rejectItem(item) {
        this.dialog.add(
            (await import("@web/core/confirmation_dialog/confirmation_dialog")).ConfirmationDialog,
            {
                title: "Reject",
                body: `Reject ${item.name}? This cannot be undone from the dashboard.`,
                confirmLabel: "Reject",
                confirm: async () => {
                    try {
                        await this.orm.call("dsl.bb.panel", "action_quick_reject", [item.model, item.id]);
                        this.notification.add(`${item.name} rejected`, { type: "warning" });
                    } catch (e) {
                        this.notification.add((e && e.data && e.data.message) || "Could not reject", { type: "danger" });
                    }
                    await this.load();
                },
                cancel: () => {},
            }
        );
    }

    async createBill(item) {
        try {
            const act = await this.orm.call("dsl.bb.panel", "action_open_bill", [item.model, item.id]);
            await this.action.doAction(act);
        } catch (e) {
            this.notification.add((e && e.data && e.data.message) || "Could not open the bill", { type: "danger" });
        }
    }

    // ---------------------------------------------------------------- formatting
    money(v) {
        if (v === null || v === undefined) {
            return "";
        }
        const sym = this.state.options.currency;
        return `${sym} ${Number(v).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
    }

    fmt(v) {
        if (v === null || v === undefined || Math.abs(v) < 0.005) {
            return "–";
        }
        const txt = Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        return v < 0 ? `(${txt})` : txt;
    }

    stateLabel(s) {
        return (STATES.find((x) => x.key === s) || { label: s }).label;
    }

    typeStat(kind, state) {
        const t = this.state.home && this.state.home.types[kind];
        return t ? t.states[state] || { count: 0 } : { count: 0 };
    }

    get attentionCount() {
        const q = this.state.home && this.state.home.queues;
        return q ? q.waiting.length + q.ready.length + q.drafts.length : 0;
    }

    pctClass(p) {
        if (p === null || p === undefined) {
            return "";
        }
        return p > 100 ? "bbp-over" : p > 80 ? "bbp-warn" : "bbp-ok";
    }
}

registry.category("actions").add("dsl_bb_panel", BbPanel);
