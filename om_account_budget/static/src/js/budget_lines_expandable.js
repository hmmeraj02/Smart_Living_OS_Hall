/** @odoo-module **/

import { useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { ListRenderer } from "@web/views/list/list_renderer";

export class BudgetLinesListRenderer extends ListRenderer {
    static recordRowTemplate = "om_account_budget.BudgetLinesRecordRow";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.breakdownState = useState({
            expanded: {},      // { [resId]: true }
            loading: {},       // { [resId]: true }
            showZero: {},      // { [resId]: boolean }
            dataByLine: {},    // { [resId]: breakdownPayload }
        });
    }

    get firstVisibleFieldColumn() {
        const cols = this.columns || [];
        for (const col of cols) {
            if (col.type === "field") {
                return col;
            }
        }
        return null;
    }

    isExpandableColumn(column, record) {
        const firstCol = this.firstVisibleFieldColumn;
        return Boolean(
            firstCol &&
            column.id === firstCol.id &&
            record &&
            record.resId &&
            record !== this.editedRecord
        );
    }

    isExpanded(record) {
        return Boolean(record && record.resId && this.breakdownState.expanded[record.resId]);
    }

    isLoadingBreakdown(record) {
        return Boolean(record && record.resId && this.breakdownState.loading[record.resId]);
    }

    getBreakdownData(record) {
        if (!record || !record.resId) {
            return null;
        }
        return this.breakdownState.dataByLine[record.resId] || null;
    }

    getShowZero(record) {
        return Boolean(record && record.resId && this.breakdownState.showZero[record.resId]);
    }

    onClickCapture(record, ev) {
        if (ev && ev.target && ev.target.closest(".o_budget_expand_btn")) {
            return;
        }
        return super.onClickCapture(record, ev);
    }

    async onCellClicked(record, column, ev) {
        if (ev && ev.target && ev.target.closest(".o_budget_expand_btn")) {
            return;
        }
        return super.onCellClicked(record, column, ev);
    }

    async _fetchBreakdown(resId, showZero) {
        this.breakdownState.loading[resId] = true;
        try {
            const payload = await this.orm.call(
                "crossovered.budget.lines",
                "get_account_breakdown_data",
                [resId, Boolean(showZero)]
            );
            this.breakdownState.dataByLine[resId] = payload || { rows: [], total_entries: 0 };
        } catch (err) {
            console.error("Failed to fetch budget line breakdown:", err);
            this.breakdownState.dataByLine[resId] = {
                rows: [],
                total_entries: 0,
                error: true,
            };
        } finally {
            this.breakdownState.loading[resId] = false;
        }
    }

    async toggleBreakdown(record) {
        if (!record || !record.resId) {
            return;
        }
        const resId = record.resId;
        if (this.breakdownState.expanded[resId]) {
            delete this.breakdownState.expanded[resId];
            return;
        }
        this.breakdownState.expanded[resId] = true;
        await this._fetchBreakdown(resId, this.breakdownState.showZero[resId] || false);
    }

    async onToggleShowZero(record, ev) {
        if (!record || !record.resId) {
            return;
        }
        const resId = record.resId;
        const checked = Boolean(ev && ev.target && ev.target.checked);
        this.breakdownState.showZero[resId] = checked;
        await this._fetchBreakdown(resId, checked);
    }

    async openAccountEntries(record, accountId) {
        if (!record || !record.resId || !accountId) {
            return;
        }
        const action = await this.orm.call(
            "crossovered.budget.lines",
            "action_open_line_account_entries",
            [record.resId, accountId]
        );
        if (action) {
            this.actionService.doAction(action);
        }
    }
}

export class BudgetLinesExpandableField extends X2ManyField {
    static components = {
        ...X2ManyField.components,
        ListRenderer: BudgetLinesListRenderer,
    };
}

export const budgetLinesExpandableField = {
    ...x2ManyField,
    component: BudgetLinesExpandableField,
};

registry.category("fields").add("budget_lines_expandable", budgetLinesExpandableField);
