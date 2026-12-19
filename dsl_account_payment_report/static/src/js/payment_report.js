/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class PaymentReportComponent extends Component {
    static template = "dsl_account_payment_report.PaymentReport";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        // Compute default date range (1st of current month to today)
        const now = new Date();
        const y = now.getFullYear();
        const m = String(now.getMonth() + 1).padStart(2, "0");
        const d = String(now.getDate()).padStart(2, "0");
        const defaultFrom = `${y}-${m}-01`;
        const defaultTo = `${y}-${m}-${d}`;

        const ctx = (this.props && this.props.action && this.props.action.context) || {};

        this.state = useState({
            fromDate: ctx.default_from_date || defaultFrom,
            toDate: ctx.default_to_date || defaultTo,
            reportType: ctx.default_payment_report_type || "customer",
            searchQuery: "",
            loading: true,
            expandedHeads: {},
            data: {
                lines: [],
                grouped_lines: [],
                totals: { cash: 0, bank: 0, inv_amount: 0, due: 0, rec_amount: 0 },
                statement_title: "Sales Payment Statement",
                inv_column_label: "INV / MR",
                inv_amount_label: "INV. AMOUNT",
                summary_inv_label: "Total Inv. Amount",
                summary_rec_label: "Total Rec. Amount",
                from_date: "",
                to_date: "",
            },
        });

        onWillStart(async () => {
            await this.fetchData();
        });
    }

    async fetchData() {
        this.state.loading = true;
        try {
            const res = await this.orm.call(
                "dsl.account.payment.report.wizard",
                "get_report_data",
                [],
                {
                    from_date: this.state.fromDate,
                    to_date: this.state.toDate,
                    payment_report_type: this.state.reportType,
                }
            );
            this.state.data = res;
            const expandedHeads = {};
            for (const group of res.grouped_lines || []) {
                expandedHeads[group.key] = true;
            }
            this.state.expandedHeads = expandedHeads;
        } catch (err) {
            console.error("Error loading payment report data:", err);
        } finally {
            this.state.loading = false;
        }
    }

    onFromDateChange(ev) {
        this.state.fromDate = ev.target.value;
        this.fetchData();
    }

    onToDateChange(ev) {
        this.state.toDate = ev.target.value;
        this.fetchData();
    }

    onReportTypeChange(ev) {
        this.state.reportType = ev.target.value;
        this.fetchData();
    }

    onSearchChange(ev) {
        this.state.searchQuery = ev.target.value;
    }

    onRefresh() {
        this.fetchData();
    }

    toggleHead(key) {
        this.state.expandedHeads[key] = !this.state.expandedHeads[key];
    }

    isExpanded(key) {
        return Boolean(this.state.expandedHeads[key]);
    }

    lineMatches(line, query) {
        return (
            (line.partner_name && line.partner_name.toLowerCase().includes(query)) ||
            (line.communication && line.communication.toLowerCase().includes(query)) ||
            (line.date && line.date.toLowerCase().includes(query)) ||
            (line.head_name && line.head_name.toLowerCase().includes(query))
        );
    }

    sumLines(lines) {
        let cash = 0;
        let bank = 0;
        let inv = 0;
        let due = 0;
        for (const line of lines || []) {
            cash += line.cash || 0;
            bank += line.bank || 0;
            inv += line.inv_amount || 0;
            due += line.due || 0;
        }
        return {
            cash: cash,
            bank: bank,
            inv_amount: inv,
            due: due,
            rec_amount: cash + bank,
        };
    }

    get filteredGroups() {
        const groups = (this.state.data && this.state.data.grouped_lines) || [];
        const q = (this.state.searchQuery || "").trim().toLowerCase();
        if (!q) {
            return groups;
        }
        const filtered = [];
        for (const group of groups) {
            const headMatches = (group.head_name || "").toLowerCase().includes(q);
            const sourceMatches = (group.head_source || "").toLowerCase().includes(q);
            if (headMatches || sourceMatches) {
                filtered.push(group);
                continue;
            }
            const details = (group.details || []).filter(line => this.lineMatches(line, q));
            if (details.length) {
                filtered.push({
                    ...group,
                    ...this.sumLines(details),
                    line_count: details.length,
                    details: details,
                });
            }
        }
        return filtered;
    }

    get filteredLines() {
        return this.filteredGroups.flatMap(group => group.details || []);
    }

    get totals() {
        return this.sumLines(this.filteredGroups);
    }

    rowAmount(row) {
        const paid = Number(row.cash || 0) + Number(row.bank || 0);
        if (Math.abs(paid) >= 0.005) {
            return paid;
        }
        if (Math.abs(Number(row.due || 0)) >= 0.005) {
            return Number(row.due || 0);
        }
        return Number(row.inv_amount || 0);
    }

    formatNumber(val) {
        const num = Number(val || 0);
        return num.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
    }

    onDownloadPdf() {
        const url = `/dsl_account_payment_report/export_pdf?from_date=${this.state.fromDate}&to_date=${this.state.toDate}&report_type=${this.state.reportType}`;
        window.open(url, "_blank");
    }

    onDownloadXlsx() {
        const url = `/dsl_account_payment_report/export_xlsx?from_date=${this.state.fromDate}&to_date=${this.state.toDate}&report_type=${this.state.reportType}`;
        window.location.href = url;
    }
}

registry.category("actions").add("dsl_account_payment_report.payment_report", PaymentReportComponent);
