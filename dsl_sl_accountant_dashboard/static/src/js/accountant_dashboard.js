/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, useEffect, onWillUnmount } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { FinPanel } from "@dsl_financial_reports/js/fin_panel";
import { BbPanel } from "@dsl_bill_and_budget/js/bb_panel";

// Every navbar menu page opens this same component with a `section` param.
// The value maps to the internal tab that renders that page.
const SECTION_TO_TAB = {
    overview: "overview",
    collections: "collections",
    clearances: "clearances",
    payables: "payables",
    treasury: "treasury",
    bb: "bb",
    reports: "reports",
};

const SECTION_TITLES = {
    overview: "Accountant Overview",
    collections: "Cashier & Collections",
    clearances: "Tenancy Clearances",
    payables: "Vendor Bills & AP",
    treasury: "Treasury & Liquidity",
    bb: "Bill & Budget",
    reports: "Financial Statements & Aging",
};

export class AccountantDashboard extends Component {
    static template = "dsl_sl_accountant_dashboard.MainDashboard";
    static components = { FinPanel, BbPanel };

    parseFloat = parseFloat;
    parseInt = parseInt;
    Math = Math;

    get formattedReceiptAmount() {
        const amt = parseFloat(this.state.receiptForm.amount) || 0;
        return `${this.state.currency_symbol} ${amt.toFixed(2)}`;
    }

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        let activeCompanyId = 1;
        let activeCompanyName = "";
        try {
            const companyService = useService("company");
            if (companyService && companyService.currentCompany) {
                activeCompanyId = companyService.currentCompany.id;
                activeCompanyName = companyService.currentCompany.name;
            }
        } catch (e) {
            // fallback if company service unavailable
        }

        const requestedSection = this.props.action?.params?.section || this.props.action?.context?.section;
        const initialSection = SECTION_TO_TAB[requestedSection] ? requestedSection : "overview";

        this.state = useState({
            isLoading: true,
            // Which navbar menu page opened this dashboard (set by the menu's client action params)
            section: initialSection,
            activeTab: SECTION_TO_TAB[initialSection], // 'overview' | 'collections' | 'clearances' | 'payables' | 'treasury' | 'bb' | 'reports'
            isMobileMenuOpen: false,
            selectedHall: "all",
            selectedPeriod: "this_month",
            today_str: "",
            currency_symbol: "৳",
            company_id: activeCompanyId,
            company_name: activeCompanyName,
            hasLogoError: false,

            // Data Bundles
            halls: [],
            journals: [],
            kpi: {},
            collections: {
                recent_collections: [],
                pending_fee_invoices: [],
                top_debtors: [],
            },
            clearances: {
                pending_allocations: [],
                pending_renewals: [],
                pending_checkouts: [],
            },
            payables: {
                pending_utility_bills: [],
                open_vendor_bills: [],
            },
            reports: {},
            charts: {},

            searchQuery: "",
            debtorAgingFilter: "all", // 'all' | '0_30' | '31_60' | '61_90' | '90_plus'

            // Table Pagination Tracker (10 items per page)
            tablePages: {
                studentInvoices: 1,
                recentCollections: 1,
                topDebtors: 1,
                allocations: 1,
                renewals: 1,
                checkouts: 1,
                utilityBills: 1,
                vendorBills: 1,
                pettyCashVouchers: 1,
                reportDebtors: 1,
            },

            // Petty Cash Drawer Data
            petty_cash: {
                balance: 0.0,
                balance_formatted: "৳ 0.00",
                today_spent: 0.0,
                today_spent_formatted: "৳ 0.00",
                period_spent: 0.0,
                period_spent_formatted: "৳ 0.00",
                journals: [],
                recent_vouchers: [],
            },

            // Fast Action Modals
            showReceiptModal: false,
            receiptForm: {
                searchQuery: "",
                isSearching: false,
                searchResults: [],
                selectedStudent: null,
                selectedInvoiceId: "fifo", // 'fifo' or specific invoice id
                student_id: false,
                partner_id: false,
                fee_id: false,
                invoice_id: false,
                invoice_name: "",
                amount: "",
                journal_id: false,
                notes: "",
                isSubmitting: false,
                lastSuccess: null,
            },

            showPayBillModal: false,
            payBillForm: {
                bill_id: false,
                bill_name: "",
                partner_name: "",
                amount: "",
                journal_id: false,
                memo: "",
            },

            showRecommendModal: false,
            recommendForm: {
                model: "",
                id: false,
                student_name: "",
                note: "",
            },

            showPettyCashModal: false,
            pettyCashForm: {
                amount: "",
                journal_id: false,
                category: "Maintenance & Repairs",
                payee: "",
                description: "",
                isSubmitting: false,
            },

            showTransferModal: false,
            transferForm: {
                from_journal_id: false,
                to_journal_id: false,
                amount: "",
                ref: "",
            },
        });

        this.velocityChart = null;
        this.agingChart = null;
        this.cashFlowChart = null;
        this.renderTimeout = null;
        this.studentSearchTimeout = null;

        // Bind Pagination Methods (4 rows per page)
        this.getPage = this.getPage.bind(this);
        this.setPage = this.setPage.bind(this);
        this.getTotalPages = this.getTotalPages.bind(this);
        this.prevPage = this.prevPage.bind(this);
        this.nextPage = this.nextPage.bind(this);
        this.getPaginatedItems = this.getPaginatedItems.bind(this);
        this.getPaginationStart = this.getPaginationStart.bind(this);
        this.getPaginationEnd = this.getPaginationEnd.bind(this);
        this.getPageNumbers = this.getPageNumbers.bind(this);

        onWillStart(async () => {
            await Promise.all([
                loadBundle("web.chartjs_lib"),
                this.fetchData(),
            ]);
        });

        useEffect(
            () => {
                if (!this.state.isLoading && window.Chart) {
                    this.scheduleRenderCharts(70);
                }
            },
            () => [this.state.activeTab, this.state.isLoading]
        );

        onWillUnmount(() => {
            if (this.renderTimeout) clearTimeout(this.renderTimeout);
            if (this.studentSearchTimeout) clearTimeout(this.studentSearchTimeout);
            this.destroyAllCharts();
        });
    }

    // ── RPC Data Fetching ───────────────────────────────────────────────────

    async fetchData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "get_accountant_dashboard_data",
                [],
                {
                    hall_id: this.state.selectedHall,
                    period: this.state.selectedPeriod,
                }
            );

            this.state.currency_symbol = data.currency_symbol || "৳";
            this.state.today_str = data.today_str || "";
            if (data.company_id) {
                this.state.company_id = data.company_id;
            }
            if (data.company_name) {
                this.state.company_name = data.company_name;
            }
            this.state.halls = data.halls || [];
            this.state.journals = data.journals || [];
            this.state.kpi = data.kpi || {};
            this.state.collections = data.collections || { recent_collections: [], pending_fee_invoices: [], top_debtors: [] };
            this.state.petty_cash = data.petty_cash || {
                balance: 0.0,
                balance_formatted: "৳ 0.00",
                today_spent: 0.0,
                today_spent_formatted: "৳ 0.00",
                period_spent: 0.0,
                period_spent_formatted: "৳ 0.00",
                journals: [],
                recent_vouchers: [],
            };
            this.state.clearances = data.clearances || { pending_allocations: [], pending_renewals: [], pending_checkouts: [] };
            this.state.payables = data.payables || { pending_utility_bills: [], open_vendor_bills: [] };
            this.state.reports = data.reports || {};
            this.state.charts = data.charts || {};

            // Auto-select first cash/bank journal for forms if available
            if (this.state.journals.length > 0) {
                const cashJ = this.state.journals.find(j => j.type === "cash") || this.state.journals[0];
                const bankJ = this.state.journals.find(j => j.type === "bank") || this.state.journals[0];
                this.state.receiptForm.journal_id = cashJ.id;
                this.state.payBillForm.journal_id = bankJ.id;
                this.state.pettyCashForm.journal_id = cashJ.id;
                this.state.transferForm.from_journal_id = cashJ.id;
                this.state.transferForm.to_journal_id = bankJ.id;
            }
        } catch (err) {
            console.error("Accountant Dashboard Fetch Error:", err);
            const errMsg = err?.data?.message || err?.message || "Failed to load financial metrics from server.";
            this.notification.add(errMsg, { type: "danger" });
        } finally {
            this.state.isLoading = false;
        }
    }

    async refreshData() {
        await this.fetchData();
        this.notification.add("Financial ledgers and balances updated.", { type: "info" });
    }

    // ── Filters & Tab Switchers ─────────────────────────────────────────────

    onHallChange(ev) {
        this.state.selectedHall = ev.target.value;
        this.fetchData();
    }

    onPeriodChange(ev) {
        this.state.selectedPeriod = ev.target.value;
        this.fetchData();
    }

    setTab(tab) {
        this.state.activeTab = tab;
        this.state.isMobileMenuOpen = false;
    }

    toggleMobileMenu() {
        this.state.isMobileMenuOpen = !this.state.isMobileMenuOpen;
    }

    // ── Menu-page presentation helpers ──────────────────────────────────────

    get pageTitle() {
        return SECTION_TITLES[this.state.activeTab] || SECTION_TITLES.overview;
    }

    get showPageHeader() {
        // Financial Statements and Bill & Budget render their own header + filters
        return !["reports", "bb"].includes(this.state.activeTab);
    }

    get showHallFilter() {
        // Bill & Budget has its own filters; everything else is hall-aware
        return this.state.activeTab !== "bb";
    }

    get showPeriodFilter() {
        return ["overview", "collections", "clearances", "payables", "treasury"].includes(this.state.activeTab);
    }

    get showQuickActions() {
        return ["overview", "collections", "clearances"].includes(this.state.activeTab);
    }

    get showRefresh() {
        return !["bb", "reports"].includes(this.state.activeTab);
    }

    get attentionItems() {
        const k = this.state.kpi || {};
        const items = [
            { key: "overdue", count: k.overdue_students_count || 0, label: "residents have overdue dues", icon: "fa-exclamation-triangle", action: "action_dsl_acc_collections" },
            { key: "drafts", count: k.draft_invoices_count || 0, label: "draft fee invoices waiting to be posted", icon: "fa-file-text-o", action: "action_dsl_acc_collections" },
            { key: "clearances", count: k.total_clearances_pending || 0, label: "tenancy clearances waiting for accounts", icon: "fa-check-circle", action: "action_dsl_acc_clearances" },
            { key: "utility", count: k.utility_bills_pending_count || 0, label: "utility bills waiting for approval", icon: "fa-bolt", action: "action_dsl_acc_payables" },
        ];
        return items.filter((i) => i.count > 0);
    }

    get jumpItems() {
        return [
            { action: "action_dsl_acc_collections", label: "Collections", hint: "Collect fees, clearances", icon: "fa-money" },
            { action: "action_dsl_acc_payables", label: "Vendor Bills & AP", hint: "Bills to approve and pay", icon: "fa-file-text" },
            { action: "action_dsl_acc_treasury", label: "Treasury", hint: "Cash, bank, cash flow", icon: "fa-university" },
            { action: "action_dsl_acc_bb", label: "Bill & Budget", hint: "Approvals, budgets, bills", icon: "fa-file-text-o" },
            { action: "action_dsl_acc_reports", label: "Reports", hint: "Statements, ledgers, aging", icon: "fa-bar-chart" },
        ];
    }

    goTo(actionXmlId) {
        this.action.doAction(`dsl_sl_accountant_dashboard.${actionXmlId}`);
    }

    get companyLogoUrl() {
        const companyId = this.state.company_id || 1;
        return `/web/image/res.company/${companyId}/logo`;
    }

    onCompanyLogoError() {
        this.state.hasLogoError = true;
    }

    // ── Charts Rendering (Chart.js Engine) ───────────────────────────────────

    scheduleRenderCharts(delay = 50) {
        if (this.renderTimeout) clearTimeout(this.renderTimeout);
        this.renderTimeout = setTimeout(() => this.renderCurrentTabCharts(), delay);
    }

    destroyAllCharts() {
        if (this.velocityChart) { this.velocityChart.destroy(); this.velocityChart = null; }
        if (this.agingChart) { this.agingChart.destroy(); this.agingChart = null; }
        if (this.cashFlowChart) { this.cashFlowChart.destroy(); this.cashFlowChart = null; }
    }

    renderCurrentTabCharts() {
        const Chart = window.Chart;
        if (!Chart) return;
        this.destroyAllCharts();

        // 1. Cashier & Collections Tab Charts
        if (this.state.activeTab === "collections") {
            const elVelocity = document.getElementById("ac_canvas_velocity");
            if (elVelocity && this.state.charts.velocity) {
                const ctx = elVelocity.getContext("2d");
                this.velocityChart = new Chart(ctx, {
                    type: "bar",
                    data: {
                        labels: this.state.charts.velocity.labels || [],
                        datasets: [
                            {
                                label: "Invoiced Dues (৳)",
                                data: this.state.charts.velocity.invoiced || [],
                                backgroundColor: "rgba(11, 93, 181, 0.4)",
                                borderColor: "#0b5db5",
                                borderWidth: 1.5,
                                borderRadius: 4,
                            },
                            {
                                label: "Realized Collections (৳)",
                                data: this.state.charts.velocity.collected || [],
                                backgroundColor: "rgba(5, 150, 105, 0.85)",
                                borderColor: "#059669",
                                borderWidth: 1.5,
                                borderRadius: 4,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { mode: "index", intersect: false },
                        plugins: {
                            legend: { position: "top", labels: { font: { weight: "600", size: 11 } } },
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                grid: { color: "rgba(226, 232, 240, 0.6)" },
                                ticks: { font: { size: 10 } },
                            },
                            x: {
                                grid: { display: false },
                                ticks: { font: { size: 10 }, maxRotation: 45 },
                            },
                        },
                    },
                });
            }

            const elAging = document.getElementById("ac_canvas_aging");
            if (elAging && this.state.charts.aging) {
                const ctx = elAging.getContext("2d");
                this.agingChart = new Chart(ctx, {
                    type: "doughnut",
                    data: {
                        labels: this.state.charts.aging.labels || [],
                        datasets: [
                            {
                                data: this.state.charts.aging.data || [],
                                backgroundColor: [
                                    "#059669", // 0-30d Current Emerald
                                    "#d97706", // 31-60d Moderate Amber
                                    "#ea580c", // 61-90d High Orange
                                    "#dc2626", // 90+d Critical Crimson
                                ],
                                borderWidth: 2,
                                borderColor: "#ffffff",
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: "bottom", labels: { font: { weight: "600", size: 10 }, boxWidth: 12 } },
                        },
                        cutout: "68%",
                    },
                });
            }
        }

        // 2. Treasury & Liquidity Tab Charts
        if (this.state.activeTab === "treasury") {
            const elCashFlow = document.getElementById("ac_canvas_cash_flow");
            if (elCashFlow && this.state.charts.cash_flow) {
                const ctx = elCashFlow.getContext("2d");
                this.cashFlowChart = new Chart(ctx, {
                    type: "line",
                    data: {
                        labels: this.state.charts.cash_flow.labels || [],
                        datasets: [
                            {
                                label: "Total Inflows (৳)",
                                data: this.state.charts.cash_flow.cash_in || [],
                                borderColor: "#059669",
                                backgroundColor: "rgba(5, 150, 105, 0.1)",
                                fill: true,
                                tension: 0.3,
                                borderWidth: 2,
                            },
                            {
                                label: "Disbursements / Expenses (৳)",
                                data: this.state.charts.cash_flow.cash_out || [],
                                borderColor: "#dc2626",
                                backgroundColor: "rgba(220, 38, 38, 0.05)",
                                fill: true,
                                tension: 0.3,
                                borderWidth: 2,
                            },
                            {
                                label: "Net Cash Flow (৳)",
                                data: this.state.charts.cash_flow.net || [],
                                borderColor: "#0b1e36",
                                borderDash: [4, 4],
                                tension: 0.3,
                                borderWidth: 2,
                                fill: false,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { mode: "index", intersect: false },
                        plugins: {
                            legend: { position: "top", labels: { font: { weight: "600", size: 11 } } },
                        },
                        scales: {
                            y: { beginAtZero: true, grid: { color: "rgba(226, 232, 240, 0.6)" } },
                            x: { grid: { display: false } },
                        },
                    },
                });
            }
        }
    }

    // ── Fast Action Modal 1: Quick Fee Collection Receipt ───────────────────

    async onStudentSearchInput(ev) {
        const query = ev.target.value;
        this.state.receiptForm.searchQuery = query;

        if (this.studentSearchTimeout) {
            clearTimeout(this.studentSearchTimeout);
        }

        if (!query || query.trim().length === 0) {
            this.state.receiptForm.searchResults = [];
            this.state.receiptForm.isSearching = false;
            return;
        }

        this.state.receiptForm.isSearching = true;
        this.studentSearchTimeout = setTimeout(async () => {
            try {
                const results = await this.orm.call(
                    "dsl.sl.accountant.dashboard",
                    "search_students_for_receipt",
                    [],
                    { query: query.trim(), limit: 12 }
                );
                this.state.receiptForm.searchResults = results || [];
            } catch (err) {
                console.error("Student search error:", err);
                this.state.receiptForm.searchResults = [];
            } finally {
                this.state.receiptForm.isSearching = false;
            }
        }, 220);
    }

    selectStudent(student) {
        this.state.receiptForm.selectedStudent = student;
        this.state.receiptForm.student_id = student.student_id || false;
        this.state.receiptForm.partner_id = student.partner_id || false;
        this.state.receiptForm.student_name = student.name;
        this.state.receiptForm.searchQuery = student.name;
        this.state.receiptForm.searchResults = [];
        this.state.receiptForm.isSearching = false;
        this.state.receiptForm.selectedInvoiceId = "fifo";
        this.state.receiptForm.invoice_id = false;
        this.state.receiptForm.invoice_name = "";
        this.state.receiptForm.amount = student.total_due > 0 ? student.total_due : "";
        const idStr = student.student_id_string || student.reg_no || "";
        this.state.receiptForm.notes = `Fee receipt for ${student.name}${idStr ? ' (' + idStr + ')' : ''}`;
    }

    clearSelectedStudent() {
        this.state.receiptForm.selectedStudent = null;
        this.state.receiptForm.student_id = false;
        this.state.receiptForm.partner_id = false;
        this.state.receiptForm.searchQuery = "";
        this.state.receiptForm.searchResults = [];
        this.state.receiptForm.isSearching = false;
        this.state.receiptForm.selectedInvoiceId = "fifo";
        this.state.receiptForm.invoice_id = false;
        this.state.receiptForm.invoice_name = "";
        this.state.receiptForm.amount = "";
        this.state.receiptForm.notes = "";
        this.state.receiptForm.lastSuccess = null;
    }

    onInvoiceSelectionChange(ev) {
        const val = ev.target.value;
        this.state.receiptForm.selectedInvoiceId = val;
        if (val === "fifo") {
            this.state.receiptForm.invoice_id = false;
            this.state.receiptForm.invoice_name = "";
            this.state.receiptForm.amount = this.state.receiptForm.selectedStudent?.total_due || "";
            this.state.receiptForm.notes = `FIFO Fee Payment for ${this.state.receiptForm.selectedStudent?.name || 'Resident'}`;
        } else {
            const invId = parseInt(val);
            const openInvs = this.state.receiptForm.selectedStudent?.open_invoices || [];
            const inv = openInvs.find(i => i.id === invId);
            if (inv) {
                this.state.receiptForm.invoice_id = inv.id;
                this.state.receiptForm.invoice_name = inv.name;
                this.state.receiptForm.amount = inv.amount_residual || inv.amount_total || "";
                this.state.receiptForm.notes = `Payment for invoice ${inv.name} (${this.state.receiptForm.selectedStudent?.name || ''})`;
            }
        }
    }

    async openQuickReceiptModal(target = false) {
        this.state.receiptForm.lastSuccess = null;
        this.state.receiptForm.isSubmitting = false;
        this.state.receiptForm.searchResults = [];
        this.state.receiptForm.isSearching = false;

        if (this.state.journals.length > 0 && !this.state.receiptForm.journal_id) {
            const cashJ = this.state.journals.find(j => j.type === "cash") || this.state.journals[0];
            this.state.receiptForm.journal_id = cashJ.id;
        }

        if (target && (target.partner_id || target.student_id || target.id)) {
            const searchQ = target.partner_name || target.name || "";
            this.state.receiptForm.searchQuery = searchQ;
            this.state.showReceiptModal = true;
            try {
                const results = await this.orm.call(
                    "dsl.sl.accountant.dashboard",
                    "search_students_for_receipt",
                    [],
                    { query: searchQ, limit: 5 }
                );
                if (results && results.length > 0) {
                    const matched = results.find(r => 
                        (target.student_id && r.student_id === target.student_id) ||
                        (target.partner_id && r.partner_id === target.partner_id) ||
                        (r.name.toLowerCase() === searchQ.toLowerCase())
                    ) || results[0];
                    this.selectStudent(matched);
                    if (target.amount_residual && target.id) {
                        this.state.receiptForm.selectedInvoiceId = target.id;
                        this.state.receiptForm.invoice_id = target.id;
                        this.state.receiptForm.invoice_name = target.name || "";
                        this.state.receiptForm.amount = target.amount_residual;
                        this.state.receiptForm.notes = `Payment for invoice ${target.name}`;
                    }
                }
            } catch (e) {
                console.error("Error pre-populating target in receipt modal:", e);
            }
        } else {
            this.clearSelectedStudent();
            this.state.showReceiptModal = true;
        }
    }

    closeReceiptModal() {
        this.state.showReceiptModal = false;
        this.state.receiptForm.lastSuccess = null;
        this.state.receiptForm.isSubmitting = false;
    }

    resetReceiptFormForAnother() {
        this.clearSelectedStudent();
    }

    viewCreatedPayment(paymentId) {
        if (!paymentId) return;
        this.action.doAction({
            name: "Payment Receipt",
            type: "ir.actions.act_window",
            res_model: "account.payment",
            res_id: paymentId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async submitQuickReceipt() {
        if (this.state.receiptForm.isSubmitting) return;

        const { amount, journal_id, notes, student_id, partner_id, selectedInvoiceId, selectedStudent, searchQuery } = this.state.receiptForm;

        if (!selectedStudent && !student_id && !partner_id && !searchQuery.trim()) {
            this.notification.add("Please search and select a resident/student first.", { type: "warning" });
            return;
        }

        if (!amount || parseFloat(amount) <= 0) {
            this.notification.add("Please enter a valid collection amount greater than 0.", { type: "warning" });
            return;
        }

        if (!journal_id) {
            this.notification.add("Please select a payment journal / cash counter.", { type: "warning" });
            return;
        }

        this.state.receiptForm.isSubmitting = true;
        try {
            const targetInvoiceId = selectedInvoiceId !== "fifo" ? parseInt(selectedInvoiceId) : false;
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_quick_collect_fee",
                [],
                {
                    student_id: student_id || (selectedStudent ? selectedStudent.student_id : false),
                    partner_id: partner_id || (selectedStudent ? selectedStudent.partner_id : false),
                    fee_id: false,
                    invoice_id: targetInvoiceId || false,
                    amount: parseFloat(amount),
                    journal_id: parseInt(journal_id),
                    notes: notes || (selectedStudent ? `Fee receipt for ${selectedStudent.name}` : `Fee collection`),
                }
            );

            this.state.receiptForm.lastSuccess = {
                message: res.message || "Payment collected successfully.",
                payment_id: res.payment_id,
                payment_name: res.payment_name,
                reconciled_invoices: res.reconciled_invoices || [],
                amount: parseFloat(amount),
                student_name: selectedStudent ? selectedStudent.name : searchQuery,
            };

            this.notification.add(res.message || "Payment collected successfully.", { type: "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Fee collection error:", err);
            const msg = err.data?.message || err.message || "Failed to record payment.";
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.receiptForm.isSubmitting = false;
        }
    }

    async postInvoice(invoiceId) {
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_post_invoice",
                [],
                { invoice_id: invoiceId }
            );
            this.notification.add(res.message || "Invoice posted successfully.", { type: "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Error posting invoice:", err);
            this.notification.add(err.data?.message || err.message || "Failed to post invoice.", { type: "danger" });
        }
    }

    async postAllDraftInvoices() {
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_post_all_draft_invoices",
                [],
                {}
            );
            this.notification.add(res.message || "Draft invoices posted.", { type: res.status || "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Error posting draft invoices:", err);
            this.notification.add(err.data?.message || err.message || "Failed to post draft invoices.", { type: "danger" });
        }
    }

    // ── Fast Action Modal 2: Tenancy Recommendation Clearance ───────────────

    openRecommendModal(model, id, studentName) {
        this.state.recommendForm.model = model;
        this.state.recommendForm.id = id;
        this.state.recommendForm.student_name = studentName;
        this.state.recommendForm.note = "Verified payment proof & accounts clearance.";
        this.state.showRecommendModal = true;
    }

    closeRecommendModal() {
        this.state.showRecommendModal = false;
    }

    async submitRecommendation() {
        const { model, id, note } = this.state.recommendForm;
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_approve_tenancy_recommendation",
                [],
                {
                    record_model: model,
                    record_id: id,
                    note,
                }
            );
            this.notification.add(res.message || "Accounts clearance approved.", { type: "success" });
            this.closeRecommendModal();
            await this.fetchData();
        } catch (err) {
            console.error("Recommendation error:", err);
            this.notification.add(err.data?.message || err.message || "Failed to approve clearance.", { type: "danger" });
        }
    }

    // ── Fast Action: 1-Click Utility Bill Approval ──────────────────────────

    async approveUtilityBill(billId) {
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_approve_utility_bill",
                [],
                { bill_id: billId }
            );
            this.notification.add(res.message || "Utility bill approved.", { type: "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Utility approval error:", err);
            this.notification.add(err.data?.message || err.message || "Approval failed.", { type: "danger" });
        }
    }

    // ── Fast Action: 1-Click Pay Vendor Bill Modal ───────────────────────────

    openPayBillModal(bill) {
        this.state.payBillForm.bill_id = bill.id;
        this.state.payBillForm.bill_name = bill.name || `BILL-${bill.id}`;
        this.state.payBillForm.partner_name = bill.partner_name || "Vendor";
        this.state.payBillForm.amount = bill.amount_residual || bill.amount_total || "";
        this.state.payBillForm.memo = `Payment for ${bill.name} (${bill.partner_name})`;
        if (this.state.journals.length > 0) {
            const bankJ = this.state.journals.find(j => j.type === "bank") || this.state.journals[0];
            this.state.payBillForm.journal_id = bankJ.id;
        }
        this.state.showPayBillModal = true;
    }

    closePayBillModal() {
        this.state.showPayBillModal = false;
    }

    async submitPayBill() {
        const { bill_id, journal_id, amount, memo } = this.state.payBillForm;
        if (!amount || parseFloat(amount) <= 0) {
            this.notification.add("Please specify a valid payment amount.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_quick_pay_vendor_bill",
                [],
                {
                    bill_id,
                    journal_id: parseInt(journal_id),
                    amount: parseFloat(amount),
                    memo,
                }
            );
            this.notification.add(res.message || "Vendor bill payment completed.", { type: "success" });
            this.closePayBillModal();
            await this.fetchData();
        } catch (err) {
            console.error("Vendor payment error:", err);
            this.notification.add(err.data?.message || err.message || "Failed to register vendor payment.", { type: "danger" });
        }
    }

    // ── Table Filtering & Exports ───────────────────────────────────────────

    setDebtorAgingFilter(filterKey) {
        this.state.debtorAgingFilter = this.state.debtorAgingFilter === filterKey ? "all" : filterKey;
        if (this.state.tablePages) {
            this.state.tablePages.topDebtors = 1;
            this.state.tablePages.reportDebtors = 1;
        }
    }

    async exportDebtorsXlsx() {
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_export_debtors_xlsx",
                [],
                {
                    hall_id: this.state.selectedHall,
                    period: this.state.selectedPeriod,
                }
            );
            if (!res || !res.file_content) {
                this.notification.add("No debtor data available to export.", { type: "info" });
                return;
            }
            const byteCharacters = atob(res.file_content);
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }
            const byteArray = new Uint8Array(byteNumbers);
            const blob = new Blob([byteArray], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = res.file_name || `Resident_Debtors_${new Date().toISOString().slice(0, 10)}.xlsx`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            this.notification.add("Debtors ledger exported to Excel (XLSX).", { type: "success" });
        } catch (err) {
            console.error("XLSX Export Error:", err);
            this.notification.add("Failed to generate XLSX spreadsheet.", { type: "danger" });
        }
    }

    getFilteredInvoices() {
        const query = (this.state.searchQuery || "").toLowerCase().trim();
        const list = this.state.collections.pending_fee_invoices || [];
        if (!query) return list;
        return list.filter(i => 
            (i.name && i.name.toLowerCase().includes(query)) ||
            (i.partner_name && i.partner_name.toLowerCase().includes(query))
        );
    }

    getFilteredDebtors() {
        const query = (this.state.searchQuery || "").toLowerCase().trim();
        const filter = this.state.debtorAgingFilter || "all";
        let list = this.state.collections.top_debtors || [];

        if (filter === "0_30") {
            list = list.filter(d => d.max_days_overdue <= 30);
        } else if (filter === "31_60") {
            list = list.filter(d => d.max_days_overdue > 30 && d.max_days_overdue <= 60);
        } else if (filter === "61_90") {
            list = list.filter(d => d.max_days_overdue > 60 && d.max_days_overdue <= 90);
        } else if (filter === "90_plus") {
            list = list.filter(d => d.max_days_overdue > 90);
        }

        if (!query) return list;
        return list.filter(d => 
            (d.name && d.name.toLowerCase().includes(query)) ||
            (d.phone && d.phone.toLowerCase().includes(query))
        );
    }

    // ── Table Pagination Engine (4 Rows Per Page) ───────────────────────────

    PAGE_SIZE = 4;

    getPage(tableKey) {
        if (!this.state.tablePages) {
            this.state.tablePages = {};
        }
        return this.state.tablePages[tableKey] || 1;
    }

    setPage(tableKey, pageNum) {
        if (!this.state.tablePages) {
            this.state.tablePages = {};
        }
        const p = parseInt(pageNum) || 1;
        this.state.tablePages[tableKey] = Math.max(1, p);
    }

    getTotalPages(items, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return 1;
        return Math.ceil(items.length / pageSize) || 1;
    }

    prevPage(tableKey) {
        const cur = this.getPage(tableKey);
        if (cur > 1) {
            this.setPage(tableKey, cur - 1);
        }
    }

    nextPage(tableKey, items, pageSize = this.PAGE_SIZE) {
        const cur = this.getPage(tableKey);
        const max = this.getTotalPages(items, pageSize);
        if (cur < max) {
            this.setPage(tableKey, cur + 1);
        }
    }

    getPaginatedItems(items, tableKey, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return [];
        const total = items.length;
        const totalPages = Math.ceil(total / pageSize) || 1;
        let cur = this.getPage(tableKey);
        if (cur > totalPages) {
            cur = totalPages;
            if (this.state.tablePages) {
                this.state.tablePages[tableKey] = cur;
            }
        } else if (cur < 1) {
            cur = 1;
            if (this.state.tablePages) {
                this.state.tablePages[tableKey] = 1;
            }
        }
        const start = (cur - 1) * pageSize;
        return items.slice(start, start + pageSize);
    }

    getPaginationStart(items, tableKey, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return 0;
        const cur = Math.min(this.getPage(tableKey), this.getTotalPages(items, pageSize));
        return (cur - 1) * pageSize + 1;
    }

    getPaginationEnd(items, tableKey, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return 0;
        const cur = Math.min(this.getPage(tableKey), this.getTotalPages(items, pageSize));
        return Math.min(cur * pageSize, items.length);
    }

    getPageNumbers(items, tableKey, pageSize = this.PAGE_SIZE) {
        const total = this.getTotalPages(items, pageSize);
        const current = this.getPage(tableKey);
        if (total <= 1) return [1];
        if (total <= 7) {
            const pages = [];
            for (let i = 1; i <= total; i++) pages.push(i);
            return pages;
        }
        if (current <= 4) {
            return [1, 2, 3, 4, 5, '...', total];
        }
        if (current >= total - 3) {
            return [1, '...', total - 4, total - 3, total - 2, total - 1, total];
        }
        return [1, '...', current - 1, current, current + 1, '...', total];
    }

    // ── Fast Action Modal 3: Petty Cash Expense ──────────────────────────────

    openPettyCashModal(journalId = false) {
        this.state.pettyCashForm.amount = "";
        this.state.pettyCashForm.description = "";
        this.state.pettyCashForm.payee = "";
        this.state.pettyCashForm.category = "Maintenance & Repairs";
        this.state.pettyCashForm.isSubmitting = false;

        if (journalId && typeof journalId === "number") {
            this.state.pettyCashForm.journal_id = journalId;
        } else {
            const cashJ = (this.state.petty_cash.journals && this.state.petty_cash.journals.length > 0)
                ? this.state.petty_cash.journals[0]
                : (this.state.journals.find(j => j.type === "cash") || this.state.journals[0]);
            if (cashJ) {
                this.state.pettyCashForm.journal_id = cashJ.id;
            }
        }
        this.state.showPettyCashModal = true;
    }

    closePettyCashModal() {
        this.state.showPettyCashModal = false;
        this.state.pettyCashForm.isSubmitting = false;
    }

    get selectedPettyJournal() {
        const jId = parseInt(this.state.pettyCashForm.journal_id);
        return this.state.journals.find(j => j.id === jId) || null;
    }

    get selectedPettyRemainingBalance() {
        const j = this.selectedPettyJournal;
        const curBal = j ? j.balance : 0.0;
        const expense = parseFloat(this.state.pettyCashForm.amount) || 0.0;
        return curBal - expense;
    }

    async submitPettyCash() {
        if (this.state.pettyCashForm.isSubmitting) return;

        const { amount, journal_id, description, payee, category } = this.state.pettyCashForm;
        if (!amount || parseFloat(amount) <= 0) {
            this.notification.add("Please specify a valid expense amount greater than 0.", { type: "warning" });
            return;
        }
        if (!journal_id) {
            this.notification.add("Please select a petty cash / cash drawer journal.", { type: "warning" });
            return;
        }

        this.state.pettyCashForm.isSubmitting = true;
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_create_petty_cash_voucher",
                [],
                {
                    journal_id: parseInt(journal_id),
                    amount: parseFloat(amount),
                    description: description || "Petty Cash Office Expense",
                    payee: payee || "",
                    category: category || "Maintenance & Repairs",
                }
            );
            this.notification.add(res.message || "Petty cash voucher recorded successfully.", { type: "success" });
            this.closePettyCashModal();
            await this.fetchData();
        } catch (err) {
            console.error("Petty cash error:", err);
            const msg = err.data?.message || err.message || "Failed to create petty cash voucher.";
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.pettyCashForm.isSubmitting = false;
        }
    }

    // ── Fast Action Modal 4: Internal Fund Transfer (Cash to Bank) ───────────

    openTransferModal() {
        this.state.transferForm.amount = "";
        this.state.transferForm.ref = "Cash Counter Sweep to Bank";
        this.state.showTransferModal = true;
    }

    closeTransferModal() {
        this.state.showTransferModal = false;
    }

    async submitTransfer() {
        const { from_journal_id, to_journal_id, amount, ref } = this.state.transferForm;
        if (!amount || parseFloat(amount) <= 0) {
            this.notification.add("Please specify a transfer amount.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.accountant.dashboard",
                "action_internal_fund_transfer",
                [],
                {
                    from_journal_id: parseInt(from_journal_id),
                    to_journal_id: parseInt(to_journal_id),
                    amount: parseFloat(amount),
                    ref,
                }
            );
            this.notification.add(res.message || "Internal transfer completed.", { type: "success" });
            this.closeTransferModal();
            await this.fetchData();
        } catch (err) {
            console.error("Transfer error:", err);
            this.notification.add(err.data?.message || err.message || "Transfer failed.", { type: "danger" });
        }
    }

    // ── Deep Drills & Official Report Launchers ──────────────────────────────

    openRecord(resModel, resId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAllCollections() {
        this.action.doAction({
            name: "Cashier Money Receipts",
            type: "ir.actions.act_window",
            res_model: "dsl.smart.billing.collection",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openAllInvoices() {
        this.action.doAction({
            name: "Customer Fee Invoices",
            type: "ir.actions.act_window",
            res_model: "account.move",
            domain: [["move_type", "=", "out_invoice"]],
            views: [[false, "list"], [false, "form"]],
            context: { default_move_type: "out_invoice" },
            target: "current",
        });
    }

    openAllVendorBills() {
        this.action.doAction({
            name: "Vendor Bills",
            type: "ir.actions.act_window",
            res_model: "account.move",
            domain: [["move_type", "=", "in_invoice"]],
            views: [[false, "list"], [false, "form"]],
            context: { default_move_type: "in_invoice" },
            target: "current",
        });
    }

    openAllUtilityBills() {
        this.action.doAction({
            name: "Utility Bills",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.utility.bill",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openBankRec(journalId) {
        this.action.doAction({
            name: "Bank Statement Line Matching",
            type: "ir.actions.act_window",
            res_model: "account.bank.statement.line",
            domain: [["journal_id", "=", journalId], ["is_reconciled", "=", false]],
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openGeneralLedger() {
        this.action.doAction({
            name: "General Ledger Items",
            type: "ir.actions.act_window",
            res_model: "account.move.line",
            domain: [["parent_state", "=", "posted"]],
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openTrialBalance() {
        this.action.doAction({
            name: "Trial Balance Accounts",
            type: "ir.actions.act_window",
            res_model: "account.account",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openAgedReceivables() {
        this.openAllInvoices();
    }

    openProfitAndLoss() {
        this.action.doAction({
            name: "Financial Journal Entries",
            type: "ir.actions.act_window",
            res_model: "account.move",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("dsl_sl_accountant_dashboard.main_action", AccountantDashboard);
