/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";

export class BillingReportComponent extends Component {
    static template = "dsl_smart_billing_report.BillingReport";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        const ctx = (this.props && this.props.action && this.props.action.context) || {};
        const actionTag = (this.props && this.props.action && this.props.action.tag) || "";
        const isDue = (ctx.default_report_mode === "due") || actionTag.includes("due");
        const isMonthly = !isDue && ((ctx.default_report_mode === "monthly") || actionTag.includes("monthly"));
        const reportMode = isDue ? "due" : (isMonthly ? "monthly" : "daily");

        const formatDate = (d) => {
            const year = d.getFullYear();
            const month = String(d.getMonth() + 1).padStart(2, "0");
            const day = String(d.getDate()).padStart(2, "0");
            return `${year}-${month}-${day}`;
        };

        const today = new Date();
        const todayStr = formatDate(today);
        const thirtyDaysAgo = new Date(today.getTime() - (30 * 24 * 60 * 60 * 1000));
        const oneMonthAgoStr = formatDate(thirtyDaysAgo);

        let defaultStart = (ctx.default_start_date && ctx.default_start_date !== "False") ? ctx.default_start_date : "";
        let defaultEnd = (ctx.default_end_date && ctx.default_end_date !== "False") ? ctx.default_end_date : "";

        if (reportMode === "daily") {
            if (!defaultStart) defaultStart = todayStr;
            if (!defaultEnd) defaultEnd = todayStr;
        } else if (reportMode === "monthly" || reportMode === "due") {
            if (!defaultStart) defaultStart = oneMonthAgoStr;
            if (!defaultEnd) defaultEnd = todayStr;
        }

        const toIdArray = (val) => {
            if (!val) return [];
            if (Array.isArray(val)) return val.map(Number).filter(Boolean);
            if (typeof val === "string") return val.split(",").map(Number).filter(Boolean);
            if (typeof val === "number") return [val];
            return [];
        };

        const ctxHallIds = toIdArray(ctx.default_hall_ids || ctx.default_hall_id);
        const ctxLevelIds = toIdArray(ctx.default_level_ids || ctx.default_level_id);
        const ctxJournalIds = toIdArray(ctx.default_journal_ids || ctx.default_journal_id);
        const ctxUserIds = toIdArray(ctx.default_user_ids || ctx.default_user_id);
        const ctxStudentIds = toIdArray(ctx.default_student_ids || ctx.default_student_id);

        this.state = useState({
            reportMode: reportMode,
            startDate: defaultStart,
            endDate: defaultEnd,
            selectedHalls: ctxHallIds,
            selectedLevels: ctxLevelIds,
            selectedJournals: ctxJournalIds,
            selectedUsers: ctxUserIds,
            selectedStudents: ctxStudentIds,
            semesterId: (ctx.default_semester_id && ctx.default_semester_id !== "False") ? Number(ctx.default_semester_id) : "",
            semesterYear: (ctx.default_semester_year && ctx.default_semester_year !== "False") ? ctx.default_semester_year : "",
            dueReportType: (ctx.default_due_report_type && ctx.default_due_report_type !== "False") ? ctx.default_due_report_type : "dues",
            paymentType: (ctx.default_payment_type && ctx.default_payment_type !== "False") ? ctx.default_payment_type : "all",
            searchQuery: "",
            studentSearchQuery: "",
            currentPage: 1,
            pageSize: 100,
            loading: true,
            activeDropdown: null,
            options: {
                halls: [],
                levels: [],
                journals: [],
                users: [],
                students: [],
                semesters: [],
                semester_years: [],
                due_report_types: [],
                payment_types: [],
            },
            data: {
                title: isDue ? "Student Ledger" : (isMonthly ? "Monthly Collection Report" : "Daily Collection Report"),
                subtitle: isDue ? "Dues" : "",
                company_name: "",
                start_date: "",
                end_date: "",
                lines: [],
                totals: { total_reg: 0, total_rent: 0, total_other: 0, grand_total: 0, total_debit: 0, total_credit: 0, total_balance: 0, total_active_dues: 0, total_advance: 0, total_transactional_students: 0 },
                notes: {},
                filters: {},
            },
        });

        this.onWindowClick = (ev) => {
            if (this.state.activeDropdown) {
                if (!ev.target.closest(".dsl-multiselect-dropdown")) {
                    this.state.activeDropdown = null;
                    this.fetchData();
                }
            }
        };
        window.addEventListener("click", this.onWindowClick);

        onWillUnmount(() => {
            window.removeEventListener("click", this.onWindowClick);
        });

        onWillStart(async () => {
            await this.loadFilterOptions();
            await this.fetchData();
        });
    }

    async loadFilterOptions() {
        try {
            const opts = await this.orm.call(
                "dsl.smart.billing.report.wizard",
                "get_filter_options",
                [],
                {}
            );
            if (opts) {
                this.state.options = {
                    halls: opts.halls || [],
                    levels: opts.levels || [],
                    journals: opts.journals || [],
                    users: opts.users || [],
                    students: opts.students || [],
                    semesters: opts.semesters || [],
                    semester_years: opts.semester_years || [],
                    due_report_types: opts.due_report_types || [],
                    payment_types: opts.payment_types || [],
                };
            }
        } catch (err) {
            console.error("Error loading filter options:", err);
        }
    }

    async fetchData() {
        this.state.loading = true;
        this.state.currentPage = 1;
        try {
            if (this.state.reportMode === "due") {
                const res = await this.orm.call(
                    "dsl.smart.billing.report.wizard",
                    "get_due_report_data",
                    [],
                    {
                        start_date: this.state.startDate,
                        end_date: this.state.endDate,
                        hall_ids: this.state.selectedHalls,
                        student_ids: this.state.selectedStudents,
                        semester_id: this.state.semesterId || false,
                        semester_year: this.state.semesterYear || false,
                        due_report_type: this.state.dueReportType,
                    }
                );
                if (res) {
                    this.state.data = res;
                }
            } else {
                const res = await this.orm.call(
                    "dsl.smart.billing.report.wizard",
                    "get_report_data",
                    [],
                    {
                        report_mode: this.state.reportMode,
                        start_date: this.state.startDate,
                        end_date: this.state.endDate,
                        hall_ids: this.state.selectedHalls,
                        level_ids: this.state.selectedLevels,
                        journal_ids: this.state.selectedJournals,
                        user_ids: this.state.selectedUsers,
                        payment_type: this.state.paymentType,
                    }
                );
                if (res) {
                    this.state.data = res;
                }
            }
        } catch (err) {
            console.error("Error loading report data:", err);
        } finally {
            this.state.loading = false;
        }
    }

    toggleDropdown(ev, name) {
        if (ev) {
            ev.stopPropagation();
        }
        if (this.state.activeDropdown === name) {
            this.state.activeDropdown = null;
            this.fetchData();
        } else {
            this.state.activeDropdown = name;
        }
    }

    applyFilter(ev) {
        if (ev) {
            ev.stopPropagation();
        }
        this.state.activeDropdown = null;
        this.fetchData();
    }

    toggleItem(collectionKey, id) {
        const numId = Number(id);
        const current = [...(this.state[collectionKey] || [])];
        const idx = current.indexOf(numId);
        if (idx > -1) {
            current.splice(idx, 1);
        } else {
            current.push(numId);
        }
        this.state[collectionKey] = current;
    }

    selectAll(collectionKey, optionsKey) {
        const opts = this.state.options[optionsKey] || [];
        this.state[collectionKey] = opts.map(o => Number(o.id));
    }

    clearAll(collectionKey) {
        this.state[collectionKey] = [];
    }

    isItemSelected(collectionKey, id) {
        const selected = this.state[collectionKey] || [];
        return selected.includes(Number(id));
    }

    getButtonLabel(collectionKey, optionsKey, singularName, pluralName) {
        const selected = this.state[collectionKey] || [];
        const opts = this.state.options[optionsKey] || [];
        if (selected.length === 0 || (opts.length > 0 && selected.length === opts.length)) {
            return `All ${pluralName}`;
        }
        if (selected.length === 1) {
            const match = opts.find(o => Number(o.id) === selected[0]);
            return match ? match.name : `1 ${singularName}`;
        }
        return `${selected.length} ${pluralName}`;
    }

    onStartDateChange(ev) {
        this.state.startDate = ev.target.value;
        this.state.currentPage = 1;
        this.fetchData();
    }

    onEndDateChange(ev) {
        this.state.endDate = ev.target.value;
        this.state.currentPage = 1;
        this.fetchData();
    }

    onPaymentTypeChange(ev) {
        this.state.paymentType = ev.target.value || "all";
        this.state.currentPage = 1;
        this.fetchData();
    }

    onDueReportTypeChange(ev) {
        this.state.dueReportType = ev.target.value;
        this.state.currentPage = 1;
        this.fetchData();
    }

    onSemesterChange(ev) {
        this.state.semesterId = ev.target.value ? Number(ev.target.value) : "";
        this.fetchData();
    }

    onSemesterYearChange(ev) {
        this.state.semesterYear = ev.target.value;
        this.fetchData();
    }

    onSearchChange(ev) {
        this.state.searchQuery = ev.target.value;
        this.state.currentPage = 1;
    }

    onRefresh() {
        this.fetchData();
    }

    get totalRecords() {
        return this.filteredLines.length;
    }

    get totalPages() {
        return Math.ceil(this.totalRecords / this.state.pageSize) || 1;
    }

    get startRecord() {
        if (this.totalRecords === 0) return 0;
        return (this.state.currentPage - 1) * this.state.pageSize + 1;
    }

    get endRecord() {
        return Math.min(this.state.currentPage * this.state.pageSize, this.totalRecords);
    }

    get paginatedLines() {
        const lines = this.filteredLines;
        const start = (this.state.currentPage - 1) * this.state.pageSize;
        return lines.slice(start, start + this.state.pageSize);
    }

    goToFirstPage() {
        if (this.state.currentPage !== 1) {
            this.state.currentPage = 1;
        }
    }

    goToPrevPage() {
        if (this.state.currentPage > 1) {
            this.state.currentPage--;
        }
    }

    goToNextPage() {
        if (this.state.currentPage < this.totalPages) {
            this.state.currentPage++;
        }
    }

    goToLastPage() {
        if (this.state.currentPage !== this.totalPages) {
            this.state.currentPage = this.totalPages;
        }
    }

    onPageSizeChange(ev) {
        this.state.pageSize = Number(ev.target.value) || 100;
        this.state.currentPage = 1;
    }

    get filteredLines() {
        const lines = (this.state.data && this.state.data.lines) || [];
        const q = (this.state.searchQuery || "").trim().toLowerCase();
        if (!q) {
            return lines;
        }
        if (this.state.reportMode === "due") {
            return lines.filter(r =>
                (r.student_name && r.student_name.toLowerCase().includes(q)) ||
                (r.student_id && String(r.student_id).toLowerCase().includes(q)) ||
                (r.student_id_string && String(r.student_id_string).toLowerCase().includes(q)) ||
                (r.reg_no && String(r.reg_no).toLowerCase().includes(q)) ||
                (r.hall_name && r.hall_name.toLowerCase().includes(q)) ||
                (r.level_name && r.level_name.toLowerCase().includes(q)) ||
                (r.room_name && r.room_name.toLowerCase().includes(q)) ||
                (r.hall_info && r.hall_info.toLowerCase().includes(q)) ||
                (r.dr_cr && r.dr_cr.toLowerCase().includes(q))
            );
        }
        return lines.filter(r =>
            (r.name && r.name.toLowerCase().includes(q)) ||
            (r.student_id && String(r.student_id).toLowerCase().includes(q)) ||
            (r.student_id_string && String(r.student_id_string).toLowerCase().includes(q)) ||
            (r.reg_no && String(r.reg_no).toLowerCase().includes(q)) ||
            (r.invoice_no && r.invoice_no.toLowerCase().includes(q)) ||
            (r.payment_mode && r.payment_mode.toLowerCase().includes(q)) ||
            (r.date && r.date.toLowerCase().includes(q))
        );
    }

    get dropdownStudents() {
        const students = (this.state.options && this.state.options.students) || [];
        const q = (this.state.studentSearchQuery || "").trim().toLowerCase();
        if (!q) {
            return students;
        }
        return students.filter(s =>
            (s.name && s.name.toLowerCase().includes(q)) ||
            (s.student_id && String(s.student_id).toLowerCase().includes(q)) ||
            (s.reg_no && String(s.reg_no).toLowerCase().includes(q)) ||
            (s.display && s.display.toLowerCase().includes(q))
        );
    }

    get pageTotals() {
        if (this.state.reportMode === "due") {
            const lines = this.paginatedLines;
            let debit = 0;
            let credit = 0;
            let balance = 0;
            for (const line of lines) {
                debit += Number(line.debit || 0);
                credit += Number(line.credit || 0);
                balance += Number(line.balance || 0);
            }
            return {
                total_debit: debit,
                total_credit: credit,
                total_balance: balance,
                total_balance_dr_cr: balance >= 0 ? "Dr" : "Cr",
            };
        }
        return this.totals;
    }

    get totals() {
        if (this.state.reportMode === "due") {
            const lines = this.filteredLines;
            let debit = 0;
            let credit = 0;
            let activeDues = 0;
            let advance = 0;
            for (const line of lines) {
                const d = Number(line.debit || 0);
                const c = Number(line.credit || 0);
                const b = Number(line.balance || 0);
                debit += d;
                credit += c;
                if (b > 0) {
                    activeDues += b;
                } else if (b < 0) {
                    advance += b;
                }
            }
            const balance = debit - credit;
            return {
                total_debit: debit,
                total_credit: credit,
                total_balance: balance,
                total_balance_dr_cr: balance >= 0 ? "Dr" : "Cr",
                total_active_dues: activeDues,
                total_advance: advance,
                total_transactional_students: lines.length,
            };
        }

        const lines = this.filteredLines;
        let reg = 0;
        let rent = 0;
        let other = 0;
        let tot = 0;
        for (const line of lines) {
            reg += Number(line.reg_amount || 0);
            rent += Number(line.rent_amount || 0);
            other += Number(line.other_amount || 0);
            tot += Number(line.total || 0);
        }
        return {
            total_reg: reg,
            total_rent: rent,
            total_other: other,
            grand_total: tot,
        };
    }

    formatNumber(val) {
        if (val === undefined || val === null || val === "" || isNaN(Number(val))) return "0.0";
        const num = Number(val);
        return num.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
    }

    formatBalance(val) {
        if (val === undefined || val === null || val === "" || isNaN(Number(val))) return "0.0";
        const num = Math.abs(Number(val));
        return num.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
    }

    _buildExportQuery() {
        const params = new URLSearchParams();
        params.append("start_date", this.state.startDate || "");
        params.append("end_date", this.state.endDate || "");
        if (this.state.selectedHalls.length) params.append("hall_ids", this.state.selectedHalls.join(","));
        const searchQuery = (this.state.searchQuery || "").trim();
        if (searchQuery) params.append("search_query", searchQuery);

        if (this.state.reportMode === "due") {
            if (this.state.selectedStudents.length) params.append("student_ids", this.state.selectedStudents.join(","));
            if (this.state.semesterId) params.append("semester_id", this.state.semesterId);
            if (this.state.semesterYear) params.append("semester_year", this.state.semesterYear);
            params.append("due_report_type", this.state.dueReportType || "dues");
        } else {
            params.append("report_mode", this.state.reportMode);
            if (this.state.selectedLevels.length) params.append("level_ids", this.state.selectedLevels.join(","));
            if (this.state.selectedJournals.length) params.append("journal_ids", this.state.selectedJournals.join(","));
            if (this.state.selectedUsers.length) params.append("user_ids", this.state.selectedUsers.join(","));
            params.append("payment_type", this.state.paymentType || "all");
        }
        return params.toString();
    }

    onDownloadPdf() {
        const endpoint = this.state.reportMode === "due" ? "/dsl_smart_billing_report/export_due_pdf" : "/dsl_smart_billing_report/export_pdf";
        const url = `${endpoint}?${this._buildExportQuery()}`;
        window.open(url, "_blank");
    }

    onDownloadXlsx() {
        const endpoint = this.state.reportMode === "due" ? "/dsl_smart_billing_report/export_due_xlsx" : "/dsl_smart_billing_report/export_xlsx";
        const url = `${endpoint}?${this._buildExportQuery()}`;
        window.location.href = url;
    }
}

// Register client actions
registry.category("actions").add("dsl_smart_billing_report.daily_collection_report", BillingReportComponent);
registry.category("actions").add("dsl_smart_billing_report.monthly_collection_report", BillingReportComponent);
registry.category("actions").add("dsl_smart_billing_report.due_report", BillingReportComponent);
