/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, onWillUpdateProps, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { download } from "@web/core/network/download";

const STORAGE_KEY = "dsl_fin_reports.filters.v1";

const REPORTS = [
    { key: "pl", label: "Profit & Loss", icon: "fa-line-chart", tone: "success",
      desc: "Income vs expenses – did the hall earn a surplus?", value: "surplus", caption: "Net surplus" },
    { key: "bs", label: "Balance Sheet", icon: "fa-balance-scale", tone: "accent",
      desc: "What the hall owns and owes", value: "total_assets", caption: "Total assets" },
    { key: "cf", label: "Cash Flow", icon: "fa-exchange", tone: "purple",
      desc: "Where the cash came from and where it went", value: "cash", caption: "Cash & bank" },
    { key: "equity", label: "Changes in Equity", icon: "fa-pie-chart", tone: "warning",
      desc: "How the owners' capital and surplus moved", value: "equity", caption: "Total equity" },
    { key: "aged", label: "Aged Receivables", icon: "fa-hourglass-half", tone: "danger",
      desc: "Who owes the hall, and for how long", value: "receivables", caption: "Outstanding" },
    { key: "aged_pay", label: "Aged Payables", icon: "fa-credit-card", tone: "dark",
      desc: "What the hall owes its vendors", value: null, caption: "" },
    { key: "tb", label: "Trial Balance", icon: "fa-table", tone: "accent",
      desc: "Debit and credit of every account", value: null, caption: "" },
    { key: "gl", label: "General Ledger", icon: "fa-book", tone: "dark",
      desc: "Every transaction, account by account", value: null, caption: "" },
    { key: "payment_register", label: "Payment Report", icon: "fa-exchange", tone: "success",
      desc: "Receipt & payment register with opening, cash available and closing balances" },
    { key: "cash_book", label: "Cash / Bank / Day Book", icon: "fa-university", tone: "accent",
      desc: "Dated cash and bank movements with a running balance" },
    { key: "gl_group", label: "General Ledger (Group / Category)", icon: "fa-list-alt", tone: "purple",
      desc: "Group accounts by reporting layer, account group or category" },
];

const PRESETS = [
    { key: "this_month", label: "This month" },
    { key: "last_month", label: "Last month" },
    { key: "this_quarter", label: "This quarter" },
    { key: "this_fy", label: "This year (to date)" },
    { key: "last_fy", label: "Last year" },
    { key: "all", label: "All time" },
    { key: "custom", label: "Custom range" },
];

// how many levels of the layer tree are open by default (99 = down to accounts)
const DEFAULT_DEPTH = { pl: 2, bs: 3, cf: 2, equity: 2, tb: 3, gl: 99 };

const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parse = (s) => {
    const [y, m, d] = s.split("-").map(Number);
    return new Date(y, m - 1, d);
};

/**
 * Dropdown with a built-in search box, for long lists (accounts, journals…).
 * props: options [{id, name}], value, allLabel, placeholder, onSelect(value)
 */
export class SearchSelect extends Component {
    static template = "dsl_financial_reports.SearchSelect";
    static props = {
        options: Array,
        value: { optional: true },
        allLabel: { type: String, optional: true },
        placeholder: { type: String, optional: true },
        onSelect: Function,
    };

    setup() {
        this.root = useRef("root");
        this.state = useState({ open: false, query: "", hi: 0 });
        this._outside = (ev) => {
            if (this.state.open && this.root.el && !this.root.el.contains(ev.target)) {
                this.state.open = false;
            }
        };
        onMounted(() => document.addEventListener("click", this._outside));
        onWillUnmount(() => document.removeEventListener("click", this._outside));
    }

    get label() {
        const o = this.props.options.find((x) => String(x.id) === String(this.props.value));
        return o ? o.name : this.props.allLabel || "All";
    }

    get filtered() {
        const q = this.state.query.trim().toLowerCase();
        const list = q ? this.props.options.filter((o) => o.name.toLowerCase().includes(q)) : this.props.options;
        return list.slice(0, 300);
    }

    isSel(id) {
        const v = this.props.value;
        return (v === undefined || v === null ? "" : v + "") === (id === undefined || id === null ? "" : id + "");
    }

    toggle() {
        this.state.open = !this.state.open;
        this.state.query = "";
        this.state.hi = 0;
        if (this.state.open) {
            setTimeout(() => this.root.el && this.root.el.querySelector("input")?.focus(), 0);
        }
    }

    pick(value) {
        this.state.open = false;
        this.props.onSelect(value);
    }

    onKey(ev) {
        const n = this.filtered.length;
        if (ev.key === "ArrowDown") {
            this.state.hi = Math.min(n - 1, this.state.hi + 1);
            ev.preventDefault();
        } else if (ev.key === "ArrowUp") {
            this.state.hi = Math.max(0, this.state.hi - 1);
            ev.preventDefault();
        } else if (ev.key === "Enter") {
            const o = this.filtered[this.state.hi];
            if (o) {
                this.pick(o.id);
            }
            ev.preventDefault();
        } else if (ev.key === "Escape") {
            this.state.open = false;
        }
    }
}

export class FinPanel extends Component {
    static template = "dsl_financial_reports.FinPanel";
    static components = { SearchSelect };
    static props = {
        embedded: { type: Boolean, optional: true },
        hallId: { type: [Number, String, Boolean], optional: true },
        "*": true,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.reports = REPORTS;
        this.presets = PRESETS;
        this.hallBoxRef = useRef("hallBox");
        this._reqId = 0;

        this.state = useState({
            ready: false,
            loading: false,
            error: "",
            options: { halls: [], currency: "৳", currency_decimals: 2 },
            report: "home",
            moreOpen: false,
            preset: "this_fy",
            date_from: "",
            date_to: "",
            compare: "none",
            hall_ids: [],
            include_unassigned: true,
            posted_only: true,
            show_zero: false,
            opening_bf: true,
            hallMenuOpen: false,
            hallSearch: "",
            filtersOpen: false, // mobile bottom-sheet
            exportOpen: false,
            depth: DEFAULT_DEPTH.pl,
            book_type: "day", journal_id: "", account_id: "", group_id: "", category: "",
            group_by: "layer", detail: "detail", opPage: 0,
            toggled: {},
            search: "",
            data: null,
            overview: null,
            aged: null,
            agedKind: "receivable",
            ledger: null,
            ledgerLoading: false,
        });

        onWillStart(async () => {
            this.state.options = await this.orm.call("dsl.fin.report", "get_options", []);
            this._restore();
            if (this.props.hallId !== undefined) {
                this._syncHall(this.props.hallId);
            }
            this._applyPreset(this.state.preset, false);
            this.state.ready = true;
        });
        onWillUpdateProps((next) => {
            // keep the hall filter in sync with the dashboard's own hall selector
            if (next.hallId !== undefined && next.hallId !== this.props.hallId) {
                this._syncHall(next.hallId);
                this.load();
            }
        });
        onMounted(() => {
            this.load();
            this._outside = (ev) => {
                if (this.hallBoxRef.el && !this.hallBoxRef.el.contains(ev.target)) {
                    this.state.hallMenuOpen = false;
                }
                if (!ev.target.closest(".fr-export")) {
                    this.state.exportOpen = false;
                }
            };
            document.addEventListener("click", this._outside);
        });
        onWillUnmount(() => {
            document.removeEventListener("click", this._outside);
        });
    }

    // ------------------------------------------------------------------
    // Filters
    // ------------------------------------------------------------------
    get filters() {
        const s = this.state;
        return {
            date_from: s.date_from,
            date_to: s.date_to,
            compare: s.compare,
            hall_ids: s.hall_ids,
            include_unassigned: s.include_unassigned,
            posted_only: s.posted_only,
            show_zero: s.show_zero,
            opening_bf: s.opening_bf,
            book_type: s.report === 'cash_book' ? s.book_type : 'day',
            journal_id: s.journal_id, account_ids: s.account_id ? [Number(s.account_id)] : [],
            group_ids: s.report === 'gl_group' && s.group_id ? [Number(s.group_id)] : [],
            category: s.report === 'gl_group' ? s.category : '', group_by: s.group_by, detail: s.detail,
        };
    }

    _restore() {
        try {
            const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
            for (const k of ["preset", "compare", "posted_only", "show_zero", "opening_bf", "include_unassigned"]) {
                if (saved[k] !== undefined) {
                    this.state[k] = saved[k];
                }
            }
            if (Array.isArray(saved.hall_ids)) {
                const valid = new Set(this.state.options.halls.map((h) => h.id));
                this.state.hall_ids = saved.hall_ids.filter((id) => valid.has(id));
            }
            if (saved.preset === "custom" && saved.date_from && saved.date_to) {
                this.state.date_from = saved.date_from;
                this.state.date_to = saved.date_to;
            }
        } catch {
            /* storage unavailable: defaults are fine */
        }
    }

    _syncHall(hallId) {
        const id = parseInt(hallId, 10);
        this.state.hall_ids = hallId && hallId !== "all" && id ? [id] : [];
    }

    _persist() {
        try {
            const s = this.state;
            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify({
                    preset: s.preset, compare: s.compare, posted_only: s.posted_only, show_zero: s.show_zero, opening_bf: s.opening_bf,
                    include_unassigned: s.include_unassigned, hall_ids: s.hall_ids,
                    date_from: s.date_from, date_to: s.date_to,
                })
            );
        } catch {
            /* ignore */
        }
    }

    _applyPreset(key, reload = true) {
        const o = this.state.options;
        const today = parse(o.today || iso(new Date()));
        let from = today;
        let to = today;
        const y = today.getFullYear();
        const m = today.getMonth();
        if (key === "this_month") {
            from = new Date(y, m, 1);
            to = new Date(y, m + 1, 0);
        } else if (key === "last_month") {
            from = new Date(y, m - 1, 1);
            to = new Date(y, m, 0);
        } else if (key === "this_quarter") {
            const q = Math.floor(m / 3) * 3;
            from = new Date(y, q, 1);
            to = new Date(y, q + 3, 0);
        } else if (key === "this_fy") {
            from = parse(o.fy_start);
            to = today;
        } else if (key === "last_fy") {
            const s = parse(o.fy_start);
            const e = parse(o.fy_end);
            from = new Date(s.getFullYear() - 1, s.getMonth(), s.getDate());
            to = new Date(e.getFullYear() - 1, e.getMonth() + 1, 0);
        } else if (key === "all") {
            from = new Date(2000, 0, 1);
            to = today;
        } else {
            return;
        }
        this.state.date_from = iso(from);
        this.state.date_to = iso(to);
        if (reload) {
            this.load();
        }
    }

    onPreset(ev) {
        this.state.preset = ev.target.value;
        if (this.state.preset !== "custom") {
            this._applyPreset(this.state.preset);
        }
        this._persist();
    }

    onDateChange() {
        this.state.preset = "custom";
        if (this.state.date_from && this.state.date_to) {
            this._persist();
            this.load();
        }
    }

    onCompare(ev) {
        this.state.compare = ev.target.value;
        this._persist();
        this.load();
    }

    toggleOption(name) {
        this.state[name] = !this.state[name];
        this._persist();
        this.load();
    }

    // ---- halls
    get hallLabel() {
        const n = this.state.hall_ids.length;
        if (!n) {
            return "All halls";
        }
        if (n === 1) {
            const h = this.state.options.halls.find((x) => x.id === this.state.hall_ids[0]);
            return h ? h.name : "1 hall";
        }
        return `${n} halls`;
    }

    get filteredHalls() {
        const q = this.state.hallSearch.trim().toLowerCase();
        const halls = this.state.options.halls;
        return q ? halls.filter((h) => h.name.toLowerCase().includes(q)) : halls;
    }

    toggleHallMenu(ev) {
        ev.stopPropagation();
        this.state.hallMenuOpen = !this.state.hallMenuOpen;
    }

    toggleHall(id) {
        const ids = this.state.hall_ids;
        const i = ids.indexOf(id);
        if (i >= 0) {
            ids.splice(i, 1);
        } else {
            ids.push(id);
        }
    }

    selectAllHalls() {
        this.state.hall_ids = [];
        this.applyHalls();
    }

    applyHalls() {
        this.state.hallMenuOpen = false;
        this._persist();
        this.load();
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    openCard(key) {
        if (key === "aged_pay") {
            this.state.agedKind = "payable";
            key = "aged";
        } else if (key === "aged") {
            this.state.agedKind = "receivable";
        }
        this.setReport(key);
    }

    goHome() {
        this.setReport("home");
    }

    get currentReport() {
        const k = this.state.report === "aged" && this.state.agedKind === "payable" ? "aged_pay" : this.state.report;
        return REPORTS.find((r) => r.key === k);
    }

    cardValue(card) {
        const ov = this.state.overview;
        if (!ov || !card.value) {
            return "";
        }
        const v = ov[card.value];
        return this.money(Array.isArray(v) ? v[0] : v);
    }

    setReport(key) {
        this.state.report = key;
        this.state.data = null;
        Object.assign(this.state, {journal_id: '', account_id: '', group_id: '', category: '', opPage: 0});
        this.state.moreOpen = false;
        this.state.depth = DEFAULT_DEPTH[key] || 2;
        this.state.toggled = {};
        this.state.search = "";
        this.state.filtersOpen = false;
        this.load();
    }

    async load() {
        if (!this.state.ready) {
            return;
        }
        const req = ++this._reqId;
        const s = this.state;
        s.loading = true;
        s.opPage = 0;
        s.error = "";
        try {
            let result;
            if (s.report === "home") {
                result = await this.orm.call("dsl.fin.report", "get_overview", [this.filters]);
                if (req === this._reqId) {
                    s.overview = result;
                }
            } else if (s.report === "aged") {
                result = await this.orm.call("dsl.fin.report", "get_aged", [this.filters, s.agedKind]);
                if (req === this._reqId) {
                    s.aged = result;
                }
            } else {
                result = await this.orm.call("dsl.fin.report", this.isOperational ? "get_operational" : "get_statement", [s.report, this.filters]);
                if (req === this._reqId) {
                    s.data = result;
                }
            }
        } catch (e) {
            if (req === this._reqId) {
                s.error = (e && e.data && e.data.message) || (e && e.message) || "Could not load the report.";
            }
        } finally {
            if (req === this._reqId) {
                s.loading = false;
            }
        }
    }

    setAgedKind(kind) {
        this.state.agedKind = kind;
        this.load();
    }

    // ------------------------------------------------------------------
    // Table helpers
    // ------------------------------------------------------------------
    get isOperational() {
        return ['payment_register', 'cash_book', 'gl_group'].includes(this.state.report);
    }

    onOperationalFilter(ev) {
        this.state[ev.target.name] = ev.target.value;
        if (ev.target.name === 'book_type') this.state.journal_id = '';
        this.load();
    }

    onOperationalPick(name, value) {
        this.state[name] = value === null || value === undefined ? "" : value;
        this.load();
    }

    get operationalAccounts() {
        return (this.state.options.accounts || []).filter(a => this.state.report === 'gl_group' || a.cash);
    }

    get operationalJournals() {
        return (this.state.options.cash_journals || []).filter(j => this.state.report !== 'cash_book' || this.state.book_type === 'day' || j.type === this.state.book_type);
    }

    get operationalRows() {
        const q = this.state.search.trim().toLowerCase();
        return (this.state.data?.rows || []).map((r, i) => ({...r, key: i})).filter(r => !q || r.cells.join(' ').toLowerCase().includes(q));
    }

    get operationalPageRows() {
        return this.operationalRows.slice(this.state.opPage * 100, (this.state.opPage + 1) * 100);
    }

    openOperationalMove(row) {
        if (row.move_id) this.action.doAction({type: 'ir.actions.act_window', res_model: 'account.move', res_id: row.move_id, views: [[false, 'form']], target: 'current'});
    }

    get maxDepth() {
        return 99;
    }

    setDepth(depth) {
        this.state.depth = depth;
        this.state.toggled = {};
    }

    isOpen(row) {
        const t = this.state.toggled[row.key];
        if (t !== undefined) {
            return t;
        }
        return row.lvl + 1 < this.state.depth;
    }

    toggleRow(row) {
        if (row.has_children) {
            this.state.toggled[row.key] = !this.isOpen(row);
        }
    }

    get visibleRows() {
        const data = this.state.data;
        if (!data) {
            return [];
        }
        const q = this.state.search.trim().toLowerCase();
        const shown = new Set();
        const byKey = {};
        const visible = [];
        for (const r of data.rows) {
            byKey[r.key] = r;
            let show = true;
            if (q) {
                show = (r.name + " " + r.code).toLowerCase().includes(q) || r.type === "total" || r.type === "subtotal";
            } else if (r.parent) {
                const p = byKey[r.parent];
                show = !!p && shown.has(p.key) && this.isOpen(p);
            }
            if (show) {
                shown.add(r.key);
                visible.push(r);
            }
        }
        return visible;
    }

    rowClass(row) {
        return `fr-row fr-${row.type} fr-lvl-${Math.min(row.lvl, 5)}${row.lvl === 0 && row.type === "layer" ? " fr-group" : ""}`;
    }

    fmt(value, col) {
        if (value === null || value === undefined || value === "") {
            return "";
        }
        if (col && col.type === "pct") {
            return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
        }
        if (Math.abs(value) < 0.005) {
            return "–";
        }
        const dec = this.state.options.currency_decimals ?? 2;
        const txt = Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
        return value < 0 ? `(${txt})` : txt;
    }

    fmtBal(value) {
        if (value === null || value === undefined) {
            return "";
        }
        if (Math.abs(value) < 0.005) {
            return "–";
        }
        const dec = this.state.options.currency_decimals ?? 2;
        const txt = Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
        return `${txt} ${value < 0 ? "Cr" : "Dr"}`;
    }

    money(value) {
        if (value === null || value === undefined) {
            return "";
        }
        const sym = this.state.options.currency;
        const abs = Math.abs(value);
        let txt;
        if (abs >= 10000000) {
            txt = (abs / 10000000).toFixed(2) + " Cr";
        } else if (abs >= 100000) {
            txt = (abs / 100000).toFixed(2) + " L";
        } else {
            txt = abs.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 });
        }
        return `${value < 0 ? "-" : ""}${sym} ${txt}`;
    }

    cellClass(value, col, row) {
        let cls = "fr-num";
        if (typeof value === "number" && value < -0.005 && (col.type === "pct" || col.key === "change")) {
            cls += " fr-neg";
        }
        if (col.type === "pct" || col.key === "change") {
            cls += " fr-muted";
        }
        return cls;
    }

    delta(cur, prev, invert = false) {
        if (prev === null || prev === undefined || Math.abs(prev) < 0.005) {
            return null;
        }
        const pct = ((cur - prev) / Math.abs(prev)) * 100;
        const good = invert ? pct <= 0 : pct >= 0;
        return { text: `${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(1)}%`, good };
    }

    // ------------------------------------------------------------------
    // Ledger drawer
    // ------------------------------------------------------------------
    async openLedger(row) {
        if (!row.account_id) {
            return;
        }
        this.state.ledger = { account: { id: row.account_id, code: row.code, name: row.name }, lines: [], count: 0 };
        await this._fetchLedger(0);
    }

    async _fetchLedger(offset) {
        const l = this.state.ledger;
        this.state.ledgerLoading = true;
        try {
            const res = await this.orm.call("dsl.fin.report", "get_ledger", [l.account.id, this.filters, offset, 80]);
            const lines = offset ? l.lines.concat(res.lines) : res.lines;
            this.state.ledger = { ...res, lines };
        } catch (e) {
            this.notification.add((e && e.data && e.data.message) || "Could not load ledger", { type: "danger" });
        } finally {
            this.state.ledgerLoading = false;
        }
    }

    ledgerMore() {
        this._fetchLedger(this.state.ledger.lines.length);
    }

    closeLedger() {
        this.state.ledger = null;
    }

    openMove(line) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: line.move_id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openPartner(row) {
        if (!row.partner_id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move.line",
            name: row.name,
            domain: [
                ["partner_id", "=", row.partner_id],
                ["account_id.account_type", "=", this.state.agedKind === "receivable" ? "asset_receivable" : "liability_payable"],
                ["parent_state", "=", "posted"],
                ["reconciled", "=", false],
            ],
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openLayerConfig() {
        this.action.doAction("dsl_financial_reports.action_dsl_coa_layer");
    }

    // ------------------------------------------------------------------
    // Export
    // ------------------------------------------------------------------
    async exportAs(fmt) {
        this.state.exportOpen = false;
        const kind = this.state.report;
        try {
            await download({
                url: "/dsl_fin/export",
                data: { data: JSON.stringify({ kind, fmt, filters: this.filters, aged_kind: this.state.agedKind }) },
            });
        } catch {
            this.notification.add("Export failed. Please try again.", { type: "danger" });
        }
    }

    printPage() {
        window.print();
    }
}

registry.category("actions").add("dsl_fin_reports_panel", FinPanel);
