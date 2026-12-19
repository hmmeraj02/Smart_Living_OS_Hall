/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, useEffect, useRef, onWillUnmount, markup } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { rpc } from "@web/core/network/rpc";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";

export class CentralDashboard extends Component {
    static template = "dsl_sl_central_dashboard.MainDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        try {
            this.companyService = useService("company");
        } catch (e) {
            this.companyService = null;
        }
        this.fileViewer = useFileViewer();

        this.state = useState({
            isLoading: true,
            activeTab: "overview", // 'overview' | 'operations' | 'finance' | 'utility' | 'workforce' | 'dining' | 'safety'
            operationsSubTab: "allocations", // 'allocations' | 'renewals' | 'cancellations' | 'transfers' | 'inventory'
            workforceSubTab: "attendance", // 'attendance' | 'leaves' | 'payroll' | 'sla'
            diningSubTab: "sessions", // 'sessions' | 'meal_off' | 'guest_meals'
            selectedHall: "all",
            selectedPeriod: "this_month",
            today_str: "",

            // Company Info & Dynamic Logo
            company: {},
            hasCompanyLogoError: false,

            // Data Bundles
            halls: [],
            kpi: this._getDefaultKpi(),
            action_alerts: [],
            operations: {
                stage_counts: {},
                allocations_list: [],
                renewals_list: [],
                cancellations_list: [],
                transfers_list: [],
                inventory_grid: [],
            },
            finance: {
                top_debtors: [],
                recent_invoices: [],
                aging_0_30: 0,
                aging_31_60: 0,
                aging_61_90: 0,
                aging_90_plus: 0,
                total_overdue: 0,
            },
            utility: {
                bills_list: [],
                level_lines: [],
            },
            workforce: {
                employees_roster: [],
                staff_leaves_today: [],
                pending_staff_leaves: [],
                recent_payslips: [],
                payslip_batches: [],
                requisitions_list: [],
            },
            dining: {
                active_registrations_count: 0,
                pending_registrations_count: 0,
                meals_off_today_count: 0,
                guest_meals_today_count: 0,
                sessions_list: [],
                recent_meal_off: [],
                recent_guest_meals: [],
            },
            safety: {
                active_leaves: [],
                roll_call: [],
                complaints: [],
            },

            // Charts data
            chart_finance: {},
            chart_aging: {},
            chart_halls: {},
            chart_utility: {},
            chart_sla: {},
            chart_presence: {},
            chart_dept_payroll: {},
            chart_dept_leave: {},

            // Global Search State
            searchQuery: "",
            searchResults: [],
            isSearching: false,
            showSearchDropdown: false,

            // Action Alerts Dropdown Panel
            showAlertsDropdown: false,

            // Emergency Roll-Call Modal
            showRollCallModal: false,
            rollCallFilterHall: "all",
            rollCallSearch: "",
            isPrintingRollCall: false,

            // Phase 2: Table Search, Filter & Quick Action States
            rosterSearch: "",
            rosterFilter: "all", // 'all' | 'present' | 'leave' | 'absent'
            leavesSearch: "",
            payrollSearch: "",
            payrollBatchFilter: "all", // 'all' | 'draft' | 'close'
            payrollStatusFilter: "all", // 'all' | 'draft' | 'done'
            mealOffSearch: "",
            mealOffFilter: "all", // 'all' | 'submit' | 'approve' | 'cancel'
            guestMealSearch: "",
            guestMealFilter: "all", // 'all' | 'submit' | 'approve' | 'cancel'
            showMobileNav: false,
            tablePages: {},

            // AI assistant chat panel
            aiOpen: false,
            aiMaximized: false,
            aiMessages: [],
            aiInput: '',
            aiLoading: false,
            aiFile: null,
            aiListening: false,
        });

        this.getPage = this.getPage.bind(this);
        this.setPage = this.setPage.bind(this);
        this.getTotalPages = this.getTotalPages.bind(this);
        this.prevPage = this.prevPage.bind(this);
        this.nextPage = this.nextPage.bind(this);
        this.getPaginatedItems = this.getPaginatedItems.bind(this);
        this.getPaginationStart = this.getPaginationStart.bind(this);
        this.getPaginationEnd = this.getPaginationEnd.bind(this);
        this.getPageNumbers = this.getPageNumbers.bind(this);

        // Chart References
        this.financeRef = useRef("canvasFinance");
        this.agingRef = useRef("canvasAging");
        this.hallsRef = useRef("canvasHalls");
        this.utilityRef = useRef("canvasUtility");
        this.slaRef = useRef("canvasSla");
        this.workforceSlaRef = useRef("canvasWorkforceSla");
        this.presenceRef = useRef("canvasPresence");
        this.deptPayrollRef = useRef("canvasDeptPayroll");
        this.deptLeaveRef = useRef("canvasDeptLeave");

        this.aiBodyRef = useRef("aiBody");
        this.aiFileInputRef = useRef("aiFileInput");
        this._recognition = null;

        this.financeChart = null;
        this.agingChart = null;
        this.hallsChart = null;
        this.utilityChart = null;
        this.slaChart = null;
        this.workforceSlaChart = null;
        this.presenceChart = null;
        this.deptPayrollChart = null;
        this.deptLeaveChart = null;

        this.searchTimeout = null;
        this.renderChartsTimeout = null;

        onWillStart(async () => {
            await Promise.all([
                loadBundle("web.chartjs_lib"),
                this.fetchData(),
            ]);
        });

        useEffect(
            () => {
                if (!this.state.isLoading && window.Chart) {
                    this.scheduleRenderCharts(60);
                }
            },
            () => [this.state.activeTab, this.state.workforceSubTab, this.state.operationsSubTab, this.state.isLoading]
        );

        onWillUnmount(() => {
            if (this.renderChartsTimeout) {
                clearTimeout(this.renderChartsTimeout);
            }
            this.destroyAllCharts();
        });
    }

    _getDefaultKpi() {
        return {
            total_capacity: 0,
            total_allocated: 0,
            total_available: 0,
            occupancy_rate: 0,
            male_allocated: 0,
            female_allocated: 0,
            pipeline_pending: 0,
            clearance_count: 0,
            renew_pending: 0,
            trans_pending: 0,
            total_invoiced: 0,
            total_collected: 0,
            total_residual: 0,
            total_overdue: 0,
            collection_rate: 0,
            overdue_count: 0,
            current_utility_spend: 0,
            prev_utility_spend: 0,
            utility_variance_pct: 0,
            pending_vendor_bills_count: 0,
            staff_attendance_rate: 100,
            staff_present_count: 0,
            staff_total_count: 0,
            staff_on_leave_today: 0,
            pending_staff_leaves_count: 0,
            open_requisitions_count: 0,
            monthly_payroll_net: 0,
            monthly_payroll_gross: 0,
            monthly_payroll_basic: 0,
            monthly_payroll_deductions: 0,
            payroll_batch_name: "No Active Batch",
            payroll_batch_status: "N/A",
            payroll_batch_id: false,
            payslips_count: 0,
            payslips_waiting_count: 0,
            payslips_done_count: 0,
            dining_active_registrations_count: 0,
            dining_pending_registrations_count: 0,
            dining_meals_off_today_count: 0,
            dining_guest_meals_today_count: 0,
            total_operational_inflow: 0,
            total_operational_outflow: 0,
            net_operating_balance: 0,
            operating_margin_pct: 0,
            students_in_hall_count: 0,
            students_on_leave_count: 0,
            overdue_returns_count: 0,
            open_complaints_count: 0,
        };
    }

    async fetchData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call("dsl.sl.central.dashboard", "get_executive_dashboard_data", [], {
                hall_id: this.state.selectedHall !== "all" ? parseInt(this.state.selectedHall) : false,
                period: this.state.selectedPeriod,
            });

            this.state.tablePages = {};
            this.state.company = data.company || {};
            this.state.hasCompanyLogoError = false;
            this.state.halls = data.halls || [];
            this.state.kpi = Object.assign(this._getDefaultKpi(), data.kpi || {});
            this.state.action_alerts = data.action_alerts || [];
            this.state.today_str = data.today_str || "";

            this.state.chart_finance = data.chart_finance || {};
            this.state.chart_aging = data.chart_aging || {};
            this.state.chart_halls = data.chart_halls || {};
            this.state.chart_utility = data.chart_utility || {};
            this.state.chart_sla = data.chart_sla || {};
            this.state.chart_presence = data.chart_presence || {};

            this.state.chart_dept_payroll = data.chart_dept_payroll || {};
            this.state.chart_dept_leave = data.chart_dept_leave || {};

            this.state.operations = data.operations || {
                stage_counts: {},
                allocations_list: [],
                renewals_list: [],
                cancellations_list: [],
                transfers_list: [],
                inventory_grid: [],
            };

            this.state.finance = data.finance || {
                top_debtors: [],
                recent_invoices: [],
                aging_0_30: 0,
                aging_31_60: 0,
                aging_61_90: 0,
                aging_90_plus: 0,
                total_overdue: 0,
            };

            this.state.utility = data.utility || {
                bills_list: [],
                level_lines: [],
            };

            this.state.workforce = data.workforce || {
                employees_roster: [],
                staff_leaves_today: [],
                pending_staff_leaves: [],
                recent_payslips: [],
                payslip_batches: [],
                requisitions_list: [],
            };

            this.state.dining = data.dining || {
                active_registrations_count: 0,
                pending_registrations_count: 0,
                meals_off_today_count: 0,
                guest_meals_today_count: 0,
                sessions_list: [],
                recent_meal_off: [],
                recent_guest_meals: [],
            };

            this.state.safety = data.safety || {
                active_leaves: [],
                roll_call: [],
                complaints: [],
            };
        } catch (err) {
            console.error("Error fetching central dashboard data:", err);
            this.notification.add("Failed to load dashboard metrics.", { type: "danger" });
        } finally {
            this.state.isLoading = false;
        }
    }

    // ── Tab Navigation ───────────────────────────────────────────────────────

    setTab(tabName) {
        this.state.showAlertsDropdown = false;
        this.state.showMobileNav = false;
        if (this.state.activeTab === tabName) return;
        this.state.activeTab = tabName;
        this.scheduleRenderCharts(60);
    }

    toggleMobileNav() {
        this.state.showMobileNav = !this.state.showMobileNav;
    }

    closeMobileNav() {
        this.state.showMobileNav = false;
    }

    get activeTabMeta() {
        const tab = this.state.activeTab;
        const kpi = this.state.kpi || {};
        switch (tab) {
            case "operations":
                return {
                    label: "Real Estate & Pipelines",
                    icon: "fa-bed",
                    badge: kpi.pipeline_pending || null,
                    badgeClass: "bg-primary",
                };
            case "finance":
                return {
                    label: "Financials & Billing",
                    icon: "fa-money",
                    badge: kpi.overdue_count || null,
                    badgeClass: "bg-danger",
                };
            case "utility":
                return {
                    label: "Energy & Utilities",
                    icon: "fa-bolt",
                    badge: kpi.pending_vendor_bills_count || null,
                    badgeClass: "bg-warning",
                };
            case "workforce":
                return {
                    label: "Workforce, HR & Payroll",
                    icon: "fa-users",
                    badge: kpi.pending_staff_leaves_count ? `${kpi.pending_staff_leaves_count} Leaves` : (kpi.staff_present_count ? `${kpi.staff_present_count} Active` : null),
                    badgeClass: kpi.pending_staff_leaves_count ? "bg-warning" : "bg-success",
                };
            case "dining":
                return {
                    label: "Dining & Meals",
                    icon: "fa-cutlery",
                    badge: kpi.dining_meals_off_today_count ? `${kpi.dining_meals_off_today_count} Off` : null,
                    badgeClass: "bg-info",
                };
            case "safety":
                return {
                    label: "Student Presence & Safety",
                    icon: "fa-shield",
                    badge: kpi.students_on_leave_count ? `${kpi.students_on_leave_count} Away` : null,
                    badgeClass: "bg-info",
                };
            case "overview":
            default:
                return {
                    label: "Cockpit Overview",
                    icon: "fa-columns",
                    badge: null,
                    badgeClass: "",
                };
        }
    }

    setWorkforceSubTab(subTab) {
        this.state.workforceSubTab = subTab;
        this.scheduleRenderCharts(60);
    }

    navigateToWorkforce(subTab = "attendance") {
        this.state.activeTab = "workforce";
        this.state.workforceSubTab = subTab;
        this.scheduleRenderCharts(60);
    }

    setDiningSubTab(subTab) {
        this.state.diningSubTab = subTab;
    }

    navigateToDining(subTab = "sessions") {
        this.state.activeTab = "dining";
        this.state.diningSubTab = subTab;
    }

    scheduleRenderCharts(delay = 60) {
        if (this.renderChartsTimeout) {
            clearTimeout(this.renderChartsTimeout);
        }
        this.renderChartsTimeout = setTimeout(() => {
            if (!this.state.isLoading && window.Chart) {
                this.renderAllCharts();
            }
        }, delay);
    }

    resizeOrRenderCharts() {
        this.scheduleRenderCharts(0);
    }

    setOperationsSubTab(subTab) {
        this.state.operationsSubTab = subTab;
    }

    // ── Filter Triggers ──────────────────────────────────────────────────────

    async onHallChange(ev) {
        this.state.selectedHall = ev.target.value;
        this.destroyAllCharts();
        await this.fetchData();
    }

    async onPeriodChange(ev) {
        this.state.selectedPeriod = ev.target.value;
        this.destroyAllCharts();
        await this.fetchData();
    }

    async onRefresh() {
        this.destroyAllCharts();
        await this.fetchData();
        this.notification.add("Executive Cockpit refreshed with live university data.", { type: "success" });
    }

    // ── Global Typeahead Search ──────────────────────────────────────────────

    onSearchInput(ev) {
        const query = ev.target.value;
        this.state.searchQuery = query;

        if (this.searchTimeout) {
            clearTimeout(this.searchTimeout);
        }

        if (!query || query.trim().length < 2) {
            this.state.searchResults = [];
            this.state.showSearchDropdown = false;
            return;
        }

        this.searchTimeout = setTimeout(async () => {
            this.state.isSearching = true;
            try {
                const results = await this.orm.call("dsl.sl.central.dashboard", "search_dashboard_entities", [], {
                    query: query.trim(),
                });
                this.state.searchResults = results || [];
                this.state.showSearchDropdown = true;
            } catch (e) {
                console.error("Search error:", e);
            } finally {
                this.state.isSearching = false;
            }
        }, 250);
    }

    selectSearchResult(item) {
        this.state.showSearchDropdown = false;
        this.state.searchQuery = "";
        this.openRecord(item.model, item.res_id);
    }

    closeSearch() {
        this.state.showSearchDropdown = false;
    }

    // ── Action Alerts Dropdown ────────────────────────────────────────────────

    toggleAlertsDropdown() {
        this.state.showAlertsDropdown = !this.state.showAlertsDropdown;
    }

    closeAlertsDropdown() {
        this.state.showAlertsDropdown = false;
    }

    // ── Emergency Roll-Call Modal ────────────────────────────────────────────

    openEmergencyRollCall() {
        this.state.showRollCallModal = true;
        this.state.rollCallSearch = "";
        this.state.rollCallFilterHall = this.state.selectedHall;
    }

    closeEmergencyRollCall() {
        this.state.showRollCallModal = false;
    }

    onRollCallSearchInput(ev) {
        this.state.rollCallSearch = ev.target.value.toLowerCase();
        this.setPage("rollCall", 1);
    }

    onRollCallHallFilter(ev) {
        this.state.rollCallFilterHall = ev.target.value;
        this.setPage("rollCall", 1);
    }

    get filteredRollCall() {
        let list = this.state.safety.roll_call || [];
        if (this.state.rollCallFilterHall !== "all") {
            const hId = parseInt(this.state.rollCallFilterHall);
            const targetHall = this.state.halls.find(h => h.id === hId);
            if (targetHall) {
                list = list.filter(r => r.hall_name === targetHall.name);
            }
        }
        if (this.state.rollCallSearch) {
            const q = this.state.rollCallSearch;
            list = list.filter(r =>
                (r.student_name && r.student_name.toLowerCase().includes(q)) ||
                (r.student_id && r.student_id.toLowerCase().includes(q)) ||
                (r.room_name && r.room_name.toLowerCase().includes(q))
            );
        }
        return list;
    }

    printRollCall() {
        this.state.isPrintingRollCall = true;
        setTimeout(() => {
            window.print();
            this.state.isPrintingRollCall = false;
        }, 150);
    }

    exportDashboardReport() {
        window.print();
    }

    // ── Company Logo & Brand Icon ───────────────────────────────────────────

    get companyIconUrl() {
        if (this.state.company && this.state.company.logo_url) {
            return this.state.company.logo_url;
        }
        const currentCompany = this.companyService ? this.companyService.currentCompany : null;
        const cid = currentCompany ? currentCompany.id : 1;
        return `/web/image/res.company/${cid}/logo_web`;
    }

    onCompanyLogoError() {
        this.state.hasCompanyLogoError = true;
    }

    // ── Phase 2: Table Filtering & Computed Getters ──────────────────────────

    onRosterSearchInput(ev) {
        this.state.rosterSearch = (ev.target.value || "").toLowerCase();
        this.setPage("workforceEmployees", 1);
    }

    setRosterFilter(filter) {
        this.state.rosterFilter = filter;
        this.setPage("workforceEmployees", 1);
    }

    get filteredEmployeesRoster() {
        let list = this.state.workforce.employees_roster || [];
        const f = this.state.rosterFilter;
        if (f === "present") {
            list = list.filter(e => e.is_present);
        } else if (f === "leave") {
            list = list.filter(e => e.is_on_leave);
        } else if (f === "absent") {
            list = list.filter(e => !e.is_present && !e.is_on_leave);
        }
        if (this.state.rosterSearch) {
            const q = this.state.rosterSearch;
            list = list.filter(e =>
                (e.name && e.name.toLowerCase().includes(q)) ||
                (e.job_title && e.job_title.toLowerCase().includes(q)) ||
                (e.department && e.department.toLowerCase().includes(q)) ||
                (e.work_email && e.work_email.toLowerCase().includes(q)) ||
                (e.work_phone && e.work_phone.toLowerCase().includes(q))
            );
        }
        return list;
    }

    onLeavesSearchInput(ev) {
        this.state.leavesSearch = (ev.target.value || "").toLowerCase();
        this.setPage("pendingLeaves", 1);
    }

    get filteredPendingLeaves() {
        let list = this.state.workforce.pending_staff_leaves || [];
        if (this.state.leavesSearch) {
            const q = this.state.leavesSearch;
            list = list.filter(pl =>
                (pl.employee_name && pl.employee_name.toLowerCase().includes(q)) ||
                (pl.department && pl.department.toLowerCase().includes(q)) ||
                (pl.leave_type && pl.leave_type.toLowerCase().includes(q)) ||
                (pl.job_title && pl.job_title.toLowerCase().includes(q))
            );
        }
        return list;
    }

    setPayrollBatchFilter(filter) {
        this.state.payrollBatchFilter = filter;
        this.setPage("payslipBatches", 1);
    }

    get filteredPayslipBatches() {
        let list = this.state.workforce.payslip_batches || [];
        const f = this.state.payrollBatchFilter;
        if (f === "draft") {
            list = list.filter(b => b.state !== "close" && b.state !== "done");
        } else if (f === "close") {
            list = list.filter(b => b.state === "close" || b.state === "done");
        }
        return list;
    }

    onPayrollSearchInput(ev) {
        this.state.payrollSearch = (ev.target.value || "").toLowerCase();
        this.setPage("recentPayslips", 1);
    }

    setPayrollStatusFilter(filter) {
        this.state.payrollStatusFilter = filter;
        this.setPage("recentPayslips", 1);
    }

    get filteredRecentPayslips() {
        let list = this.state.workforce.recent_payslips || [];
        const f = this.state.payrollStatusFilter;
        if (f === "draft") {
            list = list.filter(p => p.state !== "done" && p.state !== "close");
        } else if (f === "done") {
            list = list.filter(p => p.state === "done" || p.state === "close");
        }
        if (this.state.payrollSearch) {
            const q = this.state.payrollSearch;
            list = list.filter(p =>
                (p.number && p.number.toLowerCase().includes(q)) ||
                (p.employee_name && p.employee_name.toLowerCase().includes(q)) ||
                (p.department && p.department.toLowerCase().includes(q))
            );
        }
        return list;
    }

    onMealOffSearchInput(ev) {
        this.state.mealOffSearch = (ev.target.value || "").toLowerCase();
        this.setPage("mealOff", 1);
    }

    setMealOffFilter(filter) {
        this.state.mealOffFilter = filter;
        this.setPage("mealOff", 1);
    }

    get filteredMealOff() {
        let list = this.state.dining.recent_meal_off || [];
        const f = this.state.mealOffFilter;
        if (f !== "all") {
            list = list.filter(m => m.state === f);
        }
        if (this.state.mealOffSearch) {
            const q = this.state.mealOffSearch;
            list = list.filter(m =>
                (m.name && m.name.toLowerCase().includes(q)) ||
                (m.user_name && m.user_name.toLowerCase().includes(q)) ||
                (m.session_name && m.session_name.toLowerCase().includes(q))
            );
        }
        return list;
    }

    onGuestMealSearchInput(ev) {
        this.state.guestMealSearch = (ev.target.value || "").toLowerCase();
        this.setPage("guestMeals", 1);
    }

    setGuestMealFilter(filter) {
        this.state.guestMealFilter = filter;
        this.setPage("guestMeals", 1);
    }

    get filteredGuestMeals() {
        let list = this.state.dining.recent_guest_meals || [];
        const f = this.state.guestMealFilter;
        if (f !== "all") {
            list = list.filter(g => g.state === f);
        }
        if (this.state.guestMealSearch) {
            const q = this.state.guestMealSearch;
            list = list.filter(g =>
                (g.name && g.name.toLowerCase().includes(q)) ||
                (g.user_name && g.user_name.toLowerCase().includes(q)) ||
                (g.session_name && g.session_name.toLowerCase().includes(q))
            );
        }
        return list;
    }

    // ── Phase 2: 1-Click Executive Quick Actions ─────────────────────────────

    async quickApproveLeave(leaveId) {
        try {
            await this.orm.call("hr.leave", "action_approve", [[leaveId]]);
            this.notification.add("Staff leave request approved successfully.", { type: "success" });
            await this.fetchData();
        } catch (e) {
            console.error("Leave approval error:", e);
            this.notification.add("Failed to approve leave: " + ((e.data && e.data.message) || e.message || e), { type: "danger" });
        }
    }

    async quickRefuseLeave(leaveId) {
        try {
            await this.orm.call("hr.leave", "action_refuse", [[leaveId]]);
            this.notification.add("Staff leave request refused.", { type: "info" });
            await this.fetchData();
        } catch (e) {
            console.error("Leave refusal error:", e);
            this.notification.add("Failed to refuse leave: " + ((e.data && e.data.message) || e.message || e), { type: "danger" });
        }
    }

    async quickApproveMealOff(mealOffId) {
        try {
            await this.orm.call("dsl.sl.dining.meal.off", "action_approve", [[mealOffId]]);
            this.notification.add("Meal off request approved.", { type: "success" });
            await this.fetchData();
        } catch (e) {
            console.error("Meal off approval error:", e);
            this.notification.add("Failed to approve meal off: " + ((e.data && e.data.message) || e.message || e), { type: "danger" });
        }
    }

    async quickCancelMealOff(mealOffId) {
        try {
            await this.orm.call("dsl.sl.dining.meal.off", "action_cancel", [[mealOffId]]);
            this.notification.add("Meal off request cancelled.", { type: "info" });
            await this.fetchData();
        } catch (e) {
            console.error("Meal off cancellation error:", e);
            this.notification.add("Failed to cancel meal off: " + ((e.data && e.data.message) || e.message || e), { type: "danger" });
        }
    }

    async quickApproveGuestMeal(guestMealId) {
        try {
            await this.orm.call("dsl.sl.dining.guest.meal", "action_approve", [[guestMealId]]);
            this.notification.add("Guest meal booking approved.", { type: "success" });
            await this.fetchData();
        } catch (e) {
            console.error("Guest meal approval error:", e);
            this.notification.add("Failed to approve guest meal: " + ((e.data && e.data.message) || e.message || e), { type: "danger" });
        }
    }

    // ── Phase 2: Client-Side Data Exporters (CSV) ───────────────────────────

    downloadCsv(filename, rows) {
        if (!rows || !rows.length) return;
        const processRow = (row) => row.map(val => {
            let text = val === null || val === undefined ? "" : String(val);
            text = text.replace(/"/g, '""');
            if (text.search(/("|,|\n|\r|#)/g) >= 0) text = `"${text}"`;
            return text;
        }).join(",");
        const csvString = "\uFEFF" + rows.map(processRow).join("\r\n");
        const blob = new Blob([csvString], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.setAttribute("href", url);
        link.setAttribute("download", filename);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    exportRosterCsv() {
        const rows = [["Employee Name", "Job Title", "Department", "Work Phone", "Email", "Status"]];
        const data = this.filteredEmployeesRoster;
        for (const e of data) {
            rows.push([e.name || "", e.job_title || "", e.department || "", e.work_phone || "", e.work_email || "", e.status || ""]);
        }
        this.downloadCsv(`staff_roster_${new Date().toISOString().slice(0, 10)}.csv`, rows);
        this.notification.add("Staff roster CSV exported.", { type: "success" });
    }

    exportLeavesCsv() {
        const rows = [["Employee Name", "Role", "Department", "Leave Type", "Duration", "Date From", "Date To", "Stage"]];
        const data = this.filteredPendingLeaves;
        for (const l of data) {
            rows.push([l.employee_name || "", l.job_title || "", l.department || "", l.leave_type || "", l.duration || "", l.date_from || "", l.date_to || "", l.state_label || ""]);
        }
        this.downloadCsv(`pending_leaves_${new Date().toISOString().slice(0, 10)}.csv`, rows);
        this.notification.add("Pending leaves CSV exported.", { type: "success" });
    }

    exportPayslipsCsv() {
        const rows = [["Payslip Reference", "Employee Name", "Department", "Basic", "Gross Wage", "Net Pay", "Deductions", "Status"]];
        const data = this.filteredRecentPayslips;
        for (const p of data) {
            rows.push([p.number || "", p.employee_name || "", p.department || "", p.basic || 0, p.gross || 0, p.net || 0, p.deductions || 0, p.state_label || ""]);
        }
        this.downloadCsv(`employee_payslips_${new Date().toISOString().slice(0, 10)}.csv`, rows);
        this.notification.add("Employee payslips CSV exported.", { type: "success" });
    }

    // ── Chart.js Lifecycle Management ────────────────────────────────────────

    destroyAllCharts() {
        if (this.financeChart) { this.financeChart.destroy(); this.financeChart = null; }
        if (this.agingChart) { this.agingChart.destroy(); this.agingChart = null; }
        if (this.hallsChart) { this.hallsChart.destroy(); this.hallsChart = null; }
        if (this.utilityChart) { this.utilityChart.destroy(); this.utilityChart = null; }
        if (this.slaChart) { this.slaChart.destroy(); this.slaChart = null; }
        if (this.workforceSlaChart) { this.workforceSlaChart.destroy(); this.workforceSlaChart = null; }
        if (this.presenceChart) { this.presenceChart.destroy(); this.presenceChart = null; }
        if (this.deptPayrollChart) { this.deptPayrollChart.destroy(); this.deptPayrollChart = null; }
        if (this.deptLeaveChart) { this.deptLeaveChart.destroy(); this.deptLeaveChart = null; }
    }

    _buildSlaChartConfig() {
        return {
            type: "bar",
            data: {
                labels: this.state.chart_sla.labels,
                datasets: [
                    {
                        label: "Avg Resolution Time",
                        data: this.state.chart_sla.resolution_hours,
                        backgroundColor: (c) => {
                            const val = c.raw;
                            return val > 5 ? "#ef4444" : (val > 3.5 ? "#f59e0b" : "#10b981");
                        },
                        borderRadius: 4,
                        barPercentage: 0.65,
                    },
                    {
                        type: "line",
                        label: "Target SLA Benchmark (6.0h)",
                        data: this.state.chart_sla.labels.map(() => 6.0),
                        borderColor: "#ef4444",
                        borderWidth: 2,
                        borderDash: [5, 5],
                        pointRadius: 0,
                        fill: false,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: "y",
                plugins: {
                    legend: { position: "top", labels: { boxWidth: 12, font: { size: 10.5 } } },
                    tooltip: {
                        callbacks: {
                            label: (c) => ` ${c.dataset.label}: ${c.raw} Hours`,
                        },
                    },
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        suggestedMax: 8,
                        ticks: { callback: (v) => v + "h", font: { size: 10.5 } },
                        grid: { color: "rgba(226, 232, 240, 0.6)" },
                    },
                    y: {
                        grid: { display: false },
                        ticks: { font: { size: 10.5, weight: "600" } },
                    },
                },
            },
        };
    }

    renderAllCharts() {
        this.destroyAllCharts();
        const Chart = window.Chart;
        if (!Chart) return;

        const getEl = (ref, id) => (ref && ref.el) ? ref.el : document.getElementById(id);
        const elFinance = getEl(this.financeRef, "ecd_canvas_finance");
        const elAging = getEl(this.agingRef, "ecd_canvas_aging");
        const elHalls = getEl(this.hallsRef, "ecd_canvas_halls");
        const elUtility = getEl(this.utilityRef, "ecd_canvas_utility");
        const elSla = getEl(this.slaRef, "ecd_canvas_sla");
        const elWorkforceSla = getEl(this.workforceSlaRef, "ecd_canvas_workforce_sla");
        const elPresence = getEl(this.presenceRef, "ecd_canvas_presence");

        // 1. Chart Finance
        if (elFinance && this.state.chart_finance.labels) {
            const ctx = elFinance.getContext("2d");
            this.financeChart = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: this.state.chart_finance.labels,
                    datasets: [
                        {
                            type: "bar",
                            label: "Invoiced (৳)",
                            data: this.state.chart_finance.invoiced,
                            backgroundColor: "rgba(11, 93, 181, 0.75)",
                            borderColor: "#0b5db5",
                            borderWidth: 1,
                            borderRadius: 4,
                            barPercentage: 0.6,
                        },
                        {
                            type: "line",
                            label: "Collected (৳)",
                            data: this.state.chart_finance.collected,
                            borderColor: "#10b981",
                            backgroundColor: "rgba(16, 185, 129, 0.12)",
                            borderWidth: 3,
                            tension: 0.35,
                            fill: true,
                            pointRadius: 4,
                            pointBackgroundColor: "#10b981",
                        },
                        {
                            type: "line",
                            label: "Overdue (৳)",
                            data: this.state.chart_finance.overdue,
                            borderColor: "#ef4444",
                            backgroundColor: "transparent",
                            borderWidth: 2,
                            borderDash: [5, 5],
                            tension: 0.3,
                            pointRadius: 3,
                            pointBackgroundColor: "#ef4444",
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11, weight: "bold" } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ${c.dataset.label}: ৳ ${Number(c.raw).toLocaleString()}`,
                            },
                        },
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            grid: { color: "rgba(226, 232, 240, 0.6)" },
                            ticks: {
                                callback: (v) => "৳" + (v >= 1000 ? (v / 1000).toFixed(0) + "k" : v),
                                font: { size: 10.5 },
                            },
                        },
                        x: { grid: { display: false }, ticks: { font: { size: 11, weight: "600" } } },
                    },
                },
            });
        }

        // 2. Chart Aging
        if (elAging && this.state.chart_aging.data) {
            const ctx = elAging.getContext("2d");
            this.agingChart = new Chart(ctx, {
                type: "doughnut",
                data: {
                    labels: this.state.chart_aging.labels,
                    datasets: [{
                        data: this.state.chart_aging.data,
                        backgroundColor: ["#10b981", "#3b82f6", "#f59e0b", "#ef4444"],
                        borderWidth: 2,
                        borderColor: "#ffffff",
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "70%",
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10.5 } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ৳ ${Number(c.raw).toLocaleString()}`,
                            },
                        },
                    },
                },
            });
        }

        // 3. Chart Halls (Bed Occupancy Breakdown)
        if (elHalls && this.state.chart_halls.labels) {
            const ctx = elHalls.getContext("2d");
            this.hallsChart = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: this.state.chart_halls.labels,
                    datasets: [
                        {
                            label: "Occupied Beds",
                            data: this.state.chart_halls.occupied,
                            backgroundColor: "#0b5db5",
                            borderRadius: 4,
                        },
                        {
                            label: "Reserved / In-Progress",
                            data: this.state.chart_halls.reserved || [],
                            backgroundColor: "#f59e0b",
                            borderRadius: 4,
                        },
                        {
                            label: "Vacant & Clean Ready",
                            data: this.state.chart_halls.vacant || this.state.chart_halls.available,
                            backgroundColor: "#10b981",
                            borderRadius: 4,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    indexAxis: "y",
                    plugins: {
                        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ${c.dataset.label}: ${c.raw} beds`,
                            },
                        },
                    },
                    scales: {
                        x: { stacked: true, grid: { color: "rgba(226, 232, 240, 0.6)" } },
                        y: { stacked: true, grid: { display: false }, ticks: { font: { size: 11, weight: "600" } } },
                    },
                },
            });
        }

        // 4. Chart Utility
        if (elUtility && this.state.chart_utility.labels) {
            const ctx = elUtility.getContext("2d");
            this.utilityChart = new Chart(ctx, {
                type: "line",
                data: {
                    labels: this.state.chart_utility.labels,
                    datasets: [
                        {
                            label: "Actual Utility Bill (৳)",
                            data: this.state.chart_utility.electricity,
                            borderColor: "#0284c7",
                            backgroundColor: "rgba(2, 132, 199, 0.25)",
                            fill: true,
                            tension: 0.35,
                            borderWidth: 2,
                            pointRadius: 2,
                        },
                        {
                            label: "Base Target (৳)",
                            data: this.state.chart_utility.water,
                            borderColor: "#06b6d4",
                            backgroundColor: "rgba(6, 182, 212, 0.2)",
                            fill: true,
                            tension: 0.35,
                            borderWidth: 2,
                            pointRadius: 2,
                        },
                        {
                            label: "Energy Savings (৳)",
                            data: this.state.chart_utility.gas,
                            borderColor: "#f59e0b",
                            backgroundColor: "rgba(245, 158, 11, 0.2)",
                            fill: true,
                            tension: 0.35,
                            borderWidth: 2,
                            pointRadius: 2,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ${c.dataset.label}: ৳ ${Number(c.raw).toLocaleString()}`,
                            },
                        },
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            grid: { color: "rgba(226, 232, 240, 0.6)" },
                            ticks: {
                                callback: (v) => "৳" + (v >= 1000 ? (v / 1000).toFixed(0) + "k" : v),
                            },
                        },
                        x: { grid: { display: false } },
                    },
                },
            });
        }

        // 5. Chart SLA (Horizontal Bar Chart with SLA Target Benchmark Line)
        if (this.state.chart_sla.labels) {
            if (elSla) {
                const ctx = elSla.getContext("2d");
                this.slaChart = new Chart(ctx, this._buildSlaChartConfig());
            }
            if (elWorkforceSla) {
                const ctxWf = elWorkforceSla.getContext("2d");
                this.workforceSlaChart = new Chart(ctxWf, this._buildSlaChartConfig());
            }
        }

        // 6. Chart Presence
        if (elPresence && this.state.chart_presence.labels) {
            const ctx = elPresence.getContext("2d");
            this.presenceChart = new Chart(ctx, {
                type: "line",
                data: {
                    labels: this.state.chart_presence.labels,
                    datasets: [
                        {
                            label: "In-Hall Present",
                            data: this.state.chart_presence.in_hall,
                            borderColor: "#0b5db5",
                            backgroundColor: "rgba(11, 93, 181, 0.15)",
                            fill: true,
                            tension: 0.3,
                            borderWidth: 2.5,
                            pointRadius: 3,
                        },
                        {
                            label: "On Approved Leave",
                            data: this.state.chart_presence.on_leave,
                            borderColor: "#f59e0b",
                            backgroundColor: "rgba(245, 158, 11, 0.15)",
                            fill: true,
                            tension: 0.3,
                            borderWidth: 2,
                            borderDash: [4, 4],
                            pointRadius: 3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
                    },
                    scales: {
                        y: { beginAtZero: true, grid: { color: "rgba(226, 232, 240, 0.6)" } },
                        x: { grid: { display: false } },
                    },
                },
            });
        }

        // 7. Chart Department Payroll Breakdown
        const elDeptPayroll = getEl(this.deptPayrollRef, "ecd_canvas_dept_payroll");
        if (elDeptPayroll && this.state.chart_dept_payroll.labels && this.state.chart_dept_payroll.labels.length) {
            const ctx = elDeptPayroll.getContext("2d");
            this.deptPayrollChart = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: this.state.chart_dept_payroll.labels,
                    datasets: [{
                        label: "Department Net Salary (৳)",
                        data: this.state.chart_dept_payroll.data,
                        backgroundColor: "rgba(16, 185, 129, 0.75)",
                        borderColor: "#10b981",
                        borderWidth: 1,
                        borderRadius: 4,
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ৳ ${Number(c.raw).toLocaleString()}`,
                            }
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: {
                                callback: (v) => "৳" + (v >= 1000 ? (v / 1000).toFixed(0) + "k" : v),
                                font: { size: 10.5 },
                            },
                        },
                        x: { ticks: { font: { size: 10.5, weight: "600" } } },
                    }
                }
            });
        }

        // 8. Chart Department Leave Frequency
        const elDeptLeave = getEl(this.deptLeaveRef, "ecd_canvas_dept_leave");
        if (elDeptLeave && this.state.chart_dept_leave.labels && this.state.chart_dept_leave.labels.length) {
            const ctx = elDeptLeave.getContext("2d");
            this.deptLeaveChart = new Chart(ctx, {
                type: "doughnut",
                data: {
                    labels: this.state.chart_dept_leave.labels,
                    datasets: [{
                        data: this.state.chart_dept_leave.data,
                        backgroundColor: ["#3b82f6", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4"],
                        borderWidth: 2,
                        borderColor: "#ffffff",
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "65%",
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ${c.label}: ${c.raw} days`,
                            }
                        }
                    }
                }
            });
        }
    }

    // ── Drill-Down & Action Handlers ─────────────────────────────────────────

    getSelectedHallId() {
        return this.state.selectedHall && this.state.selectedHall !== "all" ? parseInt(this.state.selectedHall) : false;
    }

    openRecord(model, resId) {
        if (!model || !resId) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    createRecord(model) {
        if (!model) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openOccupancy() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["sl_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Room Allocation & Occupancy",
            type: "ir.actions.act_window",
            res_model: "dsl.room",
            domain: domain,
            views: [[false, "kanban"], [false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openInvoices(overdueOnly = false) {
        const domain = [["move_type", "=", "out_invoice"], ["state", "=", "posted"]];
        if (overdueOnly) {
            domain.push(
                ["payment_state", "in", ["not_paid", "partial"]],
                ["amount_residual", ">", 0]
            );
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(
                "|", "|",
                ["sl_allocation_id.sl_id", "=", hallId],
                ["sl_allocation_renew_id.sl_id", "=", hallId],
                ["sl_transfer_id.new_sl_id", "=", hallId]
            );
        }
        this.action.doAction({
            name: overdueOnly ? "Overdue Invoices" : "Customer Invoices",
            type: "ir.actions.act_window",
            res_model: "account.move",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openDebtorLedger(partnerId) {
        if (!partnerId) return;
        this.action.doAction({
            name: "Student Ledger",
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: partnerId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAllocations(stateFilter = false) {
        const domain = [];
        if (stateFilter) {
            domain.push(["state", "=", stateFilter]);
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(["sl_id", "=", hallId]);
        }
        this.action.doAction({
            name: "Hall Allocation Requests",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.request",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openRenewals(stateFilter = false) {
        const domain = [];
        if (stateFilter) {
            domain.push(["state", "=", stateFilter]);
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(["sl_id", "=", hallId]);
        }
        this.action.doAction({
            name: "Allocation Renewals",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.renew",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openClearances(stateFilter = false) {
        const domain = [];
        if (stateFilter) {
            domain.push(["state", "=", stateFilter]);
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(["sl_id", "=", hallId]);
        }
        this.action.doAction({
            name: "Clearance & Cancellations",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.cancel",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openTransfers(stateFilter = false) {
        const domain = [];
        if (stateFilter) {
            domain.push(["state", "=", stateFilter]);
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(
                "|", "|",
                ["old_sl_id", "=", hallId],
                ["new_sl_id", "=", hallId],
                ["allocation_id.sl_id", "=", hallId]
            );
        }
        this.action.doAction({
            name: "Room Transfers",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.room.transfer",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openUtilityBills() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["sl_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Monthly Utility Bills",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.utility.bill",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openStaffAttendance() {
        this.action.doAction({
            name: "Staff Attendance",
            type: "ir.actions.act_window",
            res_model: "hr.attendance",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openRequisitions() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["sl_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Maintenance Requisitions",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.requisition",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openLeaves(overdueOnly = false) {
        const domain = [];
        if (overdueOnly) {
            const todayIso = new Date().toISOString().slice(0, 10);
            domain.push(
                ["state", "in", ["approved", "departed"]],
                ["arrival_date", "<", todayIso]
            );
        }
        const hallId = this.getSelectedHallId();
        if (hallId) {
            domain.push(["sl_id", "=", hallId]);
        }
        this.action.doAction({
            name: overdueOnly ? "Overdue Student Leave Returns" : "Student Outstation Leave Status",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.leave.status",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openComplaints() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["sl_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Student Complaints & Grievances",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.complain",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openStaffLeaves(pendingOnly = false) {
        const domain = pendingOnly ? [["state", "in", ["confirm", "validate1"]]] : [];
        this.action.doAction({
            name: pendingOnly ? "Pending Staff Leave Approvals" : "Staff Time Off & Leaves",
            type: "ir.actions.act_window",
            res_model: "hr.leave",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openPayrollBatches() {
        this.action.doAction({
            name: "Staff Payslip Batches",
            type: "ir.actions.act_window",
            res_model: "hr.payslip.run",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openPayslips(waitingOnly = false) {
        const domain = waitingOnly ? [["state", "in", ["draft", "verify"]]] : [];
        this.action.doAction({
            name: waitingOnly ? "Pending Payslips" : "Employee Payslips",
            type: "ir.actions.act_window",
            res_model: "hr.payslip",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openDiningRegistrations() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["building_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Dining Registrations",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.dining.registration",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openMealOff() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? ["|", ["application_id.building_id", "=", hallId], ["session_id.building_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Dining Meal Off",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.dining.meal.off",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openGuestMeals() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? ["|", ["application_id.building_id", "=", hallId], ["session_id.building_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Dining Guest Meals",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.dining.guest.meal",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openDiningSessions() {
        const hallId = this.getSelectedHallId();
        const domain = hallId ? [["building_id", "=", hallId]] : [];
        this.action.doAction({
            name: "Dining Sessions",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.dining.session",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openTickerAlert(alert) {
        this.state.showAlertsDropdown = false;
        if (!alert || !alert.action_model) return;
        this.action.doAction({
            name: alert.title,
            type: "ir.actions.act_window",
            res_model: alert.action_model,
            domain: alert.action_domain || [],
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    // ── Table Pagination Engine (4 Rows Per Page) ───────────────────────────

    PAGE_SIZE = 4;

    getPage(tableKey) {
        return (this.state.tablePages && this.state.tablePages[tableKey]) || 1;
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
        const cur = Math.min(Math.max(this.getPage(tableKey), 1), totalPages);
        const start = (cur - 1) * pageSize;
        return items.slice(start, start + pageSize);
    }

    getPaginationStart(items, tableKey, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return 0;
        const cur = Math.min(Math.max(this.getPage(tableKey), 1), this.getTotalPages(items, pageSize));
        return (cur - 1) * pageSize + 1;
    }

    getPaginationEnd(items, tableKey, pageSize = this.PAGE_SIZE) {
        if (!items || !items.length) return 0;
        const cur = Math.min(Math.max(this.getPage(tableKey), 1), this.getTotalPages(items, pageSize));
        return Math.min(cur * pageSize, items.length);
    }

    getPageNumbers(items, tableKey, pageSize = this.PAGE_SIZE) {
        const total = this.getTotalPages(items, pageSize);
        const current = Math.min(Math.max(this.getPage(tableKey), 1), total);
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

    // ---- AI Assistant chat panel ---------------------------------------
    toggleAi() {
        this.state.aiOpen = !this.state.aiOpen;
        if (this.state.aiOpen) {
            this.scrollAiSoon();
        } else {
            // Reset to compact size so it reopens small.
            this.state.aiMaximized = false;
        }
    }

    toggleAiMax() {
        this.state.aiMaximized = !this.state.aiMaximized;
        this.scrollAiSoon();
    }

    onAiKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.sendAi();
        }
    }

    async sendAi() {
        const text = (this.state.aiInput || "").trim();
        const file = this.state.aiFile;
        if ((!text && !file) || this.state.aiLoading) {
            return;
        }
        // Build the outgoing message (with file content/name) and the bubble
        // text shown to the user.
        let message = text;
        let displayText = text;
        if (file) {
            displayText = (text ? text + "\n" : "") + "📎 " + file.name;
            if (file.content) {
                message = (text ? text + "\n\n" : "") +
                    `[Attached file: ${file.name}]\n"""\n${file.content}\n"""`;
            } else {
                message = (text ? text + "\n" : "") +
                    `[Attached file: ${file.name} — binary, content not included]`;
            }
        }
        this.state.aiMessages.push({ role: "user", text: displayText });
        this.state.aiInput = "";
        this.state.aiFile = null;
        this.state.aiLoading = true;
        this.scrollAiSoon();
        try {
            const res = await rpc("/ai/chat", { message, channel_id: false });
            let answer;
            let files = [];
            if (res && res.success && res.response) {
                answer = res.response;
                files = res.files || [];
            } else if (res && res.error) {
                answer = "Error: " + res.error;
            } else {
                answer = "Sorry, I couldn't get a response.";
            }
            this.state.aiMessages.push({ role: "assistant", text: answer, files: files });
        } catch (e) {
            this.state.aiMessages.push({
                role: "assistant",
                text: "The AI service is unavailable right now. Please make sure the AI Assistant is installed and configured.",
                files: [],
            });
        } finally {
            this.state.aiLoading = false;
            this.scrollAiSoon();
        }
    }

    scrollAiSoon() {
        setTimeout(() => {
            if (this.aiBodyRef.el) {
                this.aiBodyRef.el.scrollTop = this.aiBodyRef.el.scrollHeight;
            }
        }, 50);
    }

    // ---- File attachment ----------------------------------------------
    pickAiFile() {
        if (this.aiFileInputRef.el) {
            this.aiFileInputRef.el.click();
        }
    }

    onAiFile(ev) {
        const file = ev.target.files && ev.target.files[0];
        ev.target.value = "";  // allow re-selecting the same file
        if (!file) {
            return;
        }
        const MAX_READ = 200 * 1024;  // only read text files up to 200 KB
        const textLike =
            /^(text\/|application\/(json|csv|xml))/.test(file.type || "") ||
            /\.(txt|csv|md|json|log|xml|py|js|html?)$/i.test(file.name);
        if (textLike && file.size <= MAX_READ) {
            const reader = new FileReader();
            reader.onload = () => {
                this.state.aiFile = {
                    name: file.name,
                    content: String(reader.result).slice(0, 4000),
                };
            };
            reader.onerror = () => {
                this.state.aiFile = { name: file.name, content: null };
            };
            reader.readAsText(file);
        } else {
            this.state.aiFile = { name: file.name, content: null };
        }
    }

    removeAiFile() {
        this.state.aiFile = null;
    }

    // ---- Voice input (Web Speech API) ---------------------------------
    toggleVoice() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) {
            this.state.aiMessages.push({
                role: "assistant",
                text: "Voice input isn't supported in this browser. Please use Chrome or Edge.",
            });
            this.scrollAiSoon();
            return;
        }
        if (this.state.aiListening) {
            if (this._recognition) {
                this._recognition.stop();
            }
            return;
        }
        const rec = new SR();
        rec.lang = "en-US";
        rec.interimResults = true;
        rec.continuous = false;
        this._recognition = rec;
        this._voiceBase = this.state.aiInput ? this.state.aiInput + " " : "";
        rec.onresult = (event) => {
            let transcript = "";
            for (let i = 0; i < event.results.length; i++) {
                transcript += event.results[i][0].transcript;
            }
            this.state.aiInput = this._voiceBase + transcript;
        };
        rec.onend = () => {
            this.state.aiListening = false;
        };
        rec.onerror = () => {
            this.state.aiListening = false;
        };
        this.state.aiListening = true;
        rec.start();
    }

    openAiFilePreview(file) {
        if (!file) {
            return;
        }
        if (file.is_pdf || file.is_image) {
            const viewerFile = {
                id: file.id,
                displayName: file.name || file.filename || "Document",
                name: file.name || file.filename,
                filename: file.filename || file.name,
                mimetype: file.mimetype || (file.is_pdf ? "application/pdf" : "application/octet-stream"),
                isPdf: !!file.is_pdf,
                isImage: !!file.is_image,
                isViewable: true,
                downloadUrl: file.url || `/web/content/${file.id}?download=true`,
                defaultSource: file.preview_url || (
                    file.is_pdf
                        ? `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(file.url || `/web/content/${file.id}`)}#pagemode=none`
                        : (file.url || `/web/content/${file.id}`)
                ),
            };
            try {
                this.fileViewer.open(viewerFile, [viewerFile]);
            } catch (e) {
                window.open(file.preview_url || file.url, "_blank");
            }
        } else {
            window.open(file.url || `/web/content/${file.id}?download=true`, "_blank");
        }
    }

    /**
     * Render a SAFE subset of the AI's Markdown as HTML: escapes everything
     * first, then re-adds bold, inline code, and bullet / numbered lists.
     * Returns an OWL markup() value so the template can render it via t-out.
     */
    formatAi(text) {
        const escapeHtml = (s) =>
            String(s)
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;");
        const inline = (s) => {
            let res = escapeHtml(s)
                .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
                .replace(/__(.+?)__/g, "<strong>$1</strong>")
                .replace(/`([^`]+?)`/g, "<code>$1</code>");
            // Parse any remaining markdown links [label](url)
            res = res.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (match, label, href) => {
                const cleanHref = href.replace(/&amp;/g, "&");
                return `<a href="${cleanHref}" target="_blank" class="dsl-ai-link"><i class="fa fa-external-link me-1"></i>${label}</a>`;
            });
            return res;
        };

        const lines = String(text || "").split(/\r?\n/);
        let html = "";
        let listType = null;
        const closeList = () => {
            if (listType) {
                html += `</${listType}>`;
                listType = null;
            }
        };

        for (const raw of lines) {
            const line = raw.replace(/\s+$/, "");

            // Hide raw markdown download link lines since native attachment cards are displayed
            if (/^\s*(?:(?:you can )?download (?:the )?(?:report|file|here)?:?\s*)?\[(?:download|view|export)?[^\]]*\]\(\/web\/(?:content|image)[^)]*\)\s*$/i.test(line)) {
                continue;
            }

            const bullet = line.match(/^\s*[\*\-•]\s+(.*)$/);
            const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
            if (bullet) {
                if (listType !== "ul") {
                    closeList();
                    html += '<ul class="dsl-ai-list">';
                    listType = "ul";
                }
                html += `<li>${inline(bullet[1])}</li>`;
            } else if (numbered) {
                if (listType !== "ol") {
                    closeList();
                    html += '<ol class="dsl-ai-list">';
                    listType = "ol";
                }
                html += `<li>${inline(numbered[1])}</li>`;
            } else if (line.trim() === "") {
                closeList();
            } else {
                closeList();
                html += `<div>${inline(line)}</div>`;
            }
        }
        closeList();
        return markup(html);
    }
}

registry.category("actions").add("dsl_sl_central_dashboard.main_action", CentralDashboard);
