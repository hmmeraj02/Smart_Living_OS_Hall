/** @odoo-module **/

import { useState, onWillStart, onWillUpdateProps, onPatched } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

export class BudgetAccountsByLayerField extends X2ManyField {
    static template = "om_account_budget.BudgetAccountsByLayerField";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this._lastLoadedKey = null;
        this._inFlightKey = null;

        this.layerState = useState({
            loading: false,
            saving: false,
            copying: false,
            dirty: false,
            hasLayers: true,
            postId: false,
            budgetType: false,
            viewMode: "grouped", // "grouped" | "flat"
            groups: [],
            totalAccounts: 0,
            totalLayers: 0,
            grandTotalBalanceFmt: "",
            grandTotalPeriodActualFmt: "",
            currencySymbol: "",
            currencyPosition: "after",
            budgets: [],
            dateFrom: "",
            dateTo: "",
            savedPeriods: [],
            savedPeriodKeys: [],
            savedAmounts: {}, // { [accountId]: number } (last saved snapshot for Discard/Restore)
            draftAmounts: {}, // { [accountId]: number } (live numeric values for totals)
            draftStrings: {}, // { [accountId]: string } (raw user input text so editing never wipes)
            expanded: {},     // { [layerKey]: true }
            searchQuery: "",
            onlyPlanned: false,
        });

        onWillStart(async () => {
            await this._syncGroupedAccounts(this.props);
        });

        onWillUpdateProps(async (nextProps) => {
            const nextPostId = this._getPostId(nextProps);
            if (nextPostId !== this.layerState.postId) {
                this.layerState.dateFrom = "";
                this.layerState.dateTo = "";
                this.layerState.dirty = false;
                this.layerState.expanded = {};
                this.layerState.onlyPlanned = false;
                this.layerState.searchQuery = "";
            }
            await this._syncGroupedAccounts(nextProps);
        });

        onPatched(() => {
            const key = this._getSyncKey(this.props);
            if (key !== this._lastLoadedKey && key !== this._inFlightKey) {
                this._syncGroupedAccounts(this.props);
            }
        });
    }

    _getPostId(props) {
        const p = props || this.props;
        return p && p.record && p.record.resId ? p.record.resId : false;
    }

    _getAccountIds(props) {
        const p = props || this.props;
        const list = p && p.record && p.record.data ? p.record.data[p.name] : null;
        if (!list || !Array.isArray(list.currentIds)) {
            return [];
        }
        return list.currentIds.filter((id) => typeof id === "number");
    }

    _getCompanyId(props) {
        const p = props || this.props;
        const comp = p && p.record && p.record.data ? p.record.data.company_id : false;
        if (Array.isArray(comp) && comp.length) {
            return comp[0];
        }
        if (typeof comp === "number") {
            return comp;
        }
        return false;
    }

    _getSyncKey(props, dateFromOverride = null, dateToOverride = null) {
        const ids = this._getAccountIds(props).slice().sort((a, b) => a - b);
        const companyId = this._getCompanyId(props) || 0;
        const postId = this._getPostId(props) || 0;
        const df = dateFromOverride !== null ? dateFromOverride : (this.layerState.dateFrom || "");
        const dt = dateToOverride !== null ? dateToOverride : (this.layerState.dateTo || "");
        return `${postId}:${companyId}:${df}:${dt}:${ids.join(",")}`;
    }

    async _syncGroupedAccounts(props, force = false, dateFromOverride = null, dateToOverride = null) {
        const key = this._getSyncKey(props, dateFromOverride, dateToOverride);
        if (!force && (key === this._lastLoadedKey || key === this._inFlightKey)) {
            return;
        }
        const ids = this._getAccountIds(props);
        const companyId = this._getCompanyId(props);
        const postId = this._getPostId(props);
        const df = dateFromOverride !== null ? dateFromOverride : (this.layerState.dateFrom || false);
        const dt = dateToOverride !== null ? dateToOverride : (this.layerState.dateTo || false);

        this._inFlightKey = key;
        this.layerState.loading = true;

        try {
            const payload = await this.orm.call(
                "account.budget.post",
                "get_accounts_grouped_by_layer",
                [ids, companyId, postId, df, dt]
            );
            if (payload) {
                this.layerState.hasLayers = Boolean(payload.has_layers);
                this.layerState.postId = payload.post_id || false;
                this.layerState.budgetType = payload.budget_type || false;
                this.layerState.groups = payload.groups || [];
                this.layerState.totalAccounts = payload.total_accounts || 0;
                this.layerState.totalLayers = payload.total_layers || 0;
                this.layerState.grandTotalBalanceFmt = payload.grand_total_balance_fmt || "";
                this.layerState.grandTotalPeriodActualFmt = payload.grand_total_period_actual_fmt || "";
                this.layerState.currencySymbol = payload.currency_symbol || "";
                this.layerState.currencyPosition = payload.currency_position || "after";
                this.layerState.budgets = payload.budgets || [];
                this.layerState.savedPeriods = payload.saved_periods || [];
                this.layerState.savedPeriodKeys = payload.saved_period_keys || [];
                this.layerState.dateFrom = payload.date_from || "";
                this.layerState.dateTo = payload.date_to || "";

                const nextDrafts = {};
                const nextStrings = {};
                for (const grp of this.layerState.groups) {
                    for (const acc of grp.accounts || []) {
                        const val = acc.planned || 0;
                        nextDrafts[acc.id] = val;
                        nextStrings[acc.id] = val === 0 ? "" : String(val);
                    }
                }
                this.layerState.savedAmounts = { ...nextDrafts };
                this.layerState.draftAmounts = nextDrafts;
                this.layerState.draftStrings = nextStrings;
                this.layerState.dirty = false;

                if (!this.layerState.hasLayers) {
                    this.layerState.viewMode = "flat";
                }
            }
            this._lastLoadedKey = this._getSyncKey(props);
        } catch (err) {
            console.error("Failed to load accounts grouped by reporting layer:", err);
        } finally {
            if (this._inFlightKey === key) {
                this._inFlightKey = null;
            }
            this.layerState.loading = false;
        }
    }

    // =====================
    // COMPUTED GETTERS
    // =====================
    get isGroupedMode() {
        return this.layerState.hasLayers && this.layerState.viewMode === "grouped";
    }

    get canPlanHeadwise() {
        return Boolean(this.layerState.postId);
    }

    get periodOptions() {
        const seen = new Set();
        const savedSet = new Set(this.layerState.savedPeriodKeys || []);
        const opts = [];
        for (const b of this.layerState.budgets || []) {
            for (const p of b.periods || []) {
                if (seen.has(p.key)) {
                    continue;
                }
                seen.add(p.key);
                opts.push({
                    ...p,
                    isSaved: savedSet.has(p.key),
                });
            }
        }
        opts.sort((a, b) => (a.date_from || "").localeCompare(b.date_from || ""));
        return opts;
    }

    get activePeriodKey() {
        if (!this.layerState.dateFrom || !this.layerState.dateTo) {
            return "__custom__";
        }
        const key = `${this.layerState.dateFrom}|${this.layerState.dateTo}`;
        return this.periodOptions.some((o) => o.key === key) ? key : "__custom__";
    }

    get filteredGroups() {
        const query = (this.layerState.searchQuery || "").trim().toLowerCase();
        const onlyPlanned = Boolean(this.layerState.onlyPlanned);
        const groups = this.layerState.groups || [];
        if (!query && !onlyPlanned) {
            return groups;
        }
        const result = [];
        for (const grp of groups) {
            let accounts = grp.accounts || [];
            if (onlyPlanned) {
                accounts = accounts.filter((acc) => this.getAccountPlanned(acc) !== 0);
            }
            if (!accounts.length && onlyPlanned) {
                continue;
            }
            if (!query) {
                result.push({
                    ...grp,
                    accounts,
                    account_count: accounts.length,
                });
                continue;
            }
            const layerText = `${grp.layer_code || ""} ${grp.layer_name || ""} ${grp.parent_label || ""}`.toLowerCase();
            if (layerText.includes(query)) {
                result.push({
                    ...grp,
                    accounts,
                    account_count: accounts.length,
                });
                continue;
            }
            const matchedAccounts = accounts.filter((acc) => {
                const accText = `${acc.code || ""} ${acc.name || ""} ${acc.type_label || ""} ${acc.layer_name || ""}`.toLowerCase();
                return accText.includes(query);
            });
            if (matchedAccounts.length) {
                result.push({
                    ...grp,
                    accounts: matchedAccounts,
                    account_count: matchedAccounts.length,
                });
            }
        }
        return result;
    }

    get filteredFlatAccounts() {
        const list = [];
        for (const grp of this.filteredGroups) {
            for (const acc of grp.accounts || []) {
                list.push(acc);
            }
        }
        list.sort((a, b) => {
            const c = (a.code || "").localeCompare(b.code || "");
            return c !== 0 ? c : (a.name || "").localeCompare(b.name || "");
        });
        return list;
    }

    get allExpanded() {
        const groups = this.filteredGroups;
        if (!groups.length) {
            return false;
        }
        return groups.every((g) => this.isLayerExpanded(g.layer_key));
    }

    // =====================
    // LIVE AMOUNT HELPERS
    // =====================
    formatCurrency(val) {
        const num = Number(val || 0);
        const formatted = num.toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
        const sym = this.layerState.currencySymbol || "";
        if (!sym) {
            return formatted;
        }
        if (this.layerState.currencyPosition === "before") {
            return `${sym} ${formatted}`;
        }
        return `${formatted} ${sym}`;
    }

    getAccountPlanned(acc) {
        if (!acc) {
            return 0;
        }
        const raw = this.layerState.draftAmounts[acc.id];
        const num = Number(raw);
        return isNaN(num) ? 0 : num;
    }

    getAccountPlannedInputValue(acc) {
        if (!acc) {
            return "";
        }
        const str = this.layerState.draftStrings[acc.id];
        if (str !== undefined) {
            return str;
        }
        const val = this.getAccountPlanned(acc);
        return val === 0 ? "" : String(val);
    }

    getLayerPlannedTotal(grp) {
        let total = 0;
        for (const acc of (grp && grp.accounts) || []) {
            total += this.getAccountPlanned(acc);
        }
        return total;
    }

    getLayerPlannedCount(grp) {
        let count = 0;
        for (const acc of (grp && grp.accounts) || []) {
            if (this.getAccountPlanned(acc) !== 0) {
                count += 1;
            }
        }
        return count;
    }

    getGrandPlannedTotal() {
        let total = 0;
        for (const grp of this.layerState.groups || []) {
            for (const acc of grp.accounts || []) {
                total += this.getAccountPlanned(acc);
            }
        }
        return total;
    }

    getGrandPlannedCount() {
        let count = 0;
        for (const grp of this.layerState.groups || []) {
            for (const acc of grp.accounts || []) {
                if (this.getAccountPlanned(acc) !== 0) {
                    count += 1;
                }
            }
        }
        return count;
    }

    // =====================
    // UI INTERACTIONS
    // =====================
    isLayerExpanded(layerKey) {
        if ((this.layerState.searchQuery || "").trim() || this.layerState.onlyPlanned) {
            return true;
        }
        return Boolean(this.layerState.expanded[layerKey]);
    }

    toggleLayer(layerKey) {
        if (this.layerState.expanded[layerKey]) {
            delete this.layerState.expanded[layerKey];
        } else {
            this.layerState.expanded[layerKey] = true;
        }
    }

    toggleExpandAll() {
        const groups = this.filteredGroups;
        if (this.allExpanded) {
            this.layerState.expanded = {};
        } else {
            const next = {};
            for (const g of groups) {
                next[g.layer_key] = true;
            }
            this.layerState.expanded = next;
        }
    }

    toggleOnlyPlanned() {
        this.layerState.onlyPlanned = !this.layerState.onlyPlanned;
    }

    setLayerViewMode(mode) {
        this.layerState.viewMode = mode;
    }

    onSearchInput(ev) {
        this.layerState.searchQuery = ev && ev.target ? ev.target.value : "";
    }

    clearSearch() {
        this.layerState.searchQuery = "";
    }

    async onPeriodSelectChange(ev) {
        const key = ev && ev.target ? ev.target.value : "";
        if (!key || key === "__custom__") {
            return;
        }
        const parts = key.split("|");
        if (parts.length === 2) {
            await this._syncGroupedAccounts(this.props, true, parts[0], parts[1]);
        }
    }

    async onSavedPeriodClick(sp) {
        if (!sp || !sp.date_from || !sp.date_to) {
            return;
        }
        await this._syncGroupedAccounts(this.props, true, sp.date_from, sp.date_to);
    }

    async onDurationDateChange(field, ev) {
        const val = ev && ev.target ? ev.target.value : "";
        const nextFrom = field === "dateFrom" ? val : this.layerState.dateFrom;
        const nextTo = field === "dateTo" ? val : this.layerState.dateTo;
        this.layerState[field] = val;
        if (nextFrom && nextTo && nextFrom <= nextTo) {
            await this._syncGroupedAccounts(this.props, true, nextFrom, nextTo);
        }
    }

    onPlannedInput(accId, ev) {
        const raw = ev && ev.target ? ev.target.value : "";
        // Allow digits, optional single decimal point, and commas while typing without wiping zeros
        const cleaned = raw.replace(/,/g, "").trim();
        this.layerState.draftStrings[accId] = raw;
        const parsed = cleaned === "" || cleaned === "." ? 0 : parseFloat(cleaned);
        this.layerState.draftAmounts[accId] = isNaN(parsed) || parsed < 0 ? 0 : parsed;
        this.layerState.dirty = true;
    }

    onPlannedBlur(accId) {
        const num = this.layerState.draftAmounts[accId] || 0;
        this.layerState.draftStrings[accId] = num === 0 ? "" : String(num);
    }

    onDiscardChanges() {
        const saved = this.layerState.savedAmounts || {};
        const nextDrafts = {};
        const nextStrings = {};
        for (const grp of this.layerState.groups || []) {
            for (const acc of grp.accounts || []) {
                const val = saved[acc.id] || 0;
                nextDrafts[acc.id] = val;
                nextStrings[acc.id] = val === 0 ? "" : String(val);
            }
        }
        this.layerState.draftAmounts = nextDrafts;
        this.layerState.draftStrings = nextStrings;
        this.layerState.dirty = false;
        this.notification.add("Unsaved changes discarded and restored to last saved values.", {
            type: "info",
        });
    }

    onPlannedKeydown(ev) {
        if (!ev || ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        const inputs = Array.from(document.querySelectorAll(".o_bal_plan_input"));
        const idx = inputs.indexOf(ev.target);
        if (idx !== -1 && idx + 1 < inputs.length) {
            inputs[idx + 1].focus();
            inputs[idx + 1].select();
        }
    }

    async onCopyPreviousMonth() {
        if (!this.layerState.postId || !this.layerState.dateFrom || !this.layerState.dateTo) {
            return;
        }
        this.layerState.copying = true;
        try {
            const res = await this.orm.call(
                "account.budget.post",
                "copy_previous_period_plans",
                [this.layerState.postId, this.layerState.dateFrom, this.layerState.dateTo]
            );
            if (!res || !res.found) {
                this.notification.add(
                    "No previous planned period found to copy from.",
                    { type: "info" }
                );
                return;
            }
            const amounts = res.amounts || {};
            const nextDrafts = { ...this.layerState.draftAmounts };
            const nextStrings = { ...this.layerState.draftStrings };
            let copiedCount = 0;
            for (const grp of this.layerState.groups || []) {
                let grpMatched = false;
                for (const acc of grp.accounts || []) {
                    const key = String(acc.id);
                    const val = amounts[key] !== undefined ? Number(amounts[key]) : 0;
                    const cleanVal = isNaN(val) ? 0 : val;
                    nextDrafts[acc.id] = cleanVal;
                    nextStrings[acc.id] = cleanVal === 0 ? "" : String(cleanVal);
                    if (cleanVal !== 0) {
                        copiedCount += 1;
                        grpMatched = true;
                    }
                }
                if (grpMatched) {
                    this.layerState.expanded[grp.layer_key] = true;
                }
            }
            this.layerState.draftAmounts = nextDrafts;
            this.layerState.draftStrings = nextStrings;
            this.layerState.dirty = true;
            this.notification.add(
                `Copied ${copiedCount} planned amounts from ${res.source_label}. Click "Save Plan" to apply.`,
                { type: "success" }
            );
        } catch (err) {
            console.error("Failed to copy previous period plans:", err);
            this.notification.add("Could not copy previous period planned amounts.", { type: "danger" });
        } finally {
            this.layerState.copying = false;
        }
    }

    async onSaveAndSync() {
        if (!this.layerState.postId) {
            this.notification.add("Please save this Budgetary Position first.", { type: "warning" });
            return;
        }
        if (!this.layerState.dateFrom || !this.layerState.dateTo) {
            this.notification.add("Please select both Start Date and End Date.", { type: "warning" });
            return;
        }
        if (this.layerState.dateTo < this.layerState.dateFrom) {
            this.notification.add("End Date cannot be earlier than Start Date.", { type: "warning" });
            return;
        }

        const payloadAmounts = {};
        for (const grp of this.layerState.groups || []) {
            for (const acc of grp.accounts || []) {
                payloadAmounts[String(acc.id)] = this.getAccountPlanned(acc);
            }
        }

        this.layerState.saving = true;
        try {
            const res = await this.orm.call(
                "account.budget.post",
                "save_account_plans_and_sync",
                [
                    this.layerState.postId,
                    this.layerState.dateFrom,
                    this.layerState.dateTo,
                    payloadAmounts,
                    false,
                ]
            );
            this.layerState.dirty = false;
            if (res && res.synced_message) {
                this.notification.add(res.synced_message, { type: "success" });
            }
            await this._syncGroupedAccounts(this.props, true, this.layerState.dateFrom, this.layerState.dateTo);
            if (this.props.record && !this.props.record.dirty && this.props.record.load) {
                try {
                    await this.props.record.load();
                } catch (reloadErr) {
                    console.warn("Parent record reload skipped:", reloadErr);
                }
            }
        } catch (err) {
            console.error("Failed to save head-wise planned amounts:", err);
            this.notification.add("Failed to save planned amounts. Please check dates and try again.", {
                type: "danger",
            });
        } finally {
            this.layerState.saving = false;
        }
    }

    async onAddAccounts() {
        await this.onAdd({});
    }

    async onRemoveAccount(accountId) {
        if (this.props.readonly || !accountId) {
            return;
        }
        await this.list.addAndRemove({ remove: [accountId] });
        await this._syncGroupedAccounts(this.props, true);
    }

    async onOpenAccount(accountId) {
        if (!accountId) {
            return;
        }
        const loadedRec = (this.list.records || []).find((r) => r.resId === accountId);
        if (loadedRec) {
            return this.openRecord(loadedRec);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.account",
            res_id: accountId,
            views: [[false, "form"]],
            target: "new",
        });
    }
}

export const budgetAccountsByLayerField = {
    ...x2ManyField,
    component: BudgetAccountsByLayerField,
};

registry.category("fields").add("budget_accounts_by_layer", budgetAccountsByLayerField);
