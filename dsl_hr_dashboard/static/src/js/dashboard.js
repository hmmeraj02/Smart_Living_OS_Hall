/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const actionRegistry = registry.category("actions");

function getTodayIso() {
    const d = new Date();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${d.getFullYear()}-${month}-${day}`;
}

function getStartOfMonthIso() {
    const d = new Date();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    return `${d.getFullYear()}-${month}-01`;
}

function getEndOfMonthIso() {
    const d = new Date();
    const lastDay = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    return `${d.getFullYear()}-${month}-${String(lastDay).padStart(2, '0')}`;
}

export class DslHrDashboard extends Component {
    static template = "dsl_hr_dashboard.DslHrDashboardMain";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this._individualSearchTimer = null;
        this._lookupSearchTimer = null;

        const now = new Date();
        const currentMonth = String(now.getMonth() + 1);
        const currentYear = String(now.getFullYear());

        this.state = useState({
            // Navigation
            currentMenu: 'management',
            isSidebarCollapsed: localStorage.getItem('dsl_hr_nav_collapsed') === 'true',
            mobileOpen: false,
            isLoading: false,

            // Filter dropdown options
            departments: [],
            employees: [],
            months: [],
            years: [],

            // Daily Management State
            filterStartDate: getTodayIso(),
            filterEndDate: getTodayIso(),
            filterDepartment: '',
            filterEmployee: '',
            activeTileStatus: 'all',
            managementData: {
                summary: {
                    total_employees: 0,
                    present: 0,
                    late: 0,
                    absent: 0,
                    on_leave: 0,
                    early_departure: 0,
                    missing_punch: 0,
                },
                details: []
            },

            // Monthly Attendance State
            monthlyFilterMonth: currentMonth,
            monthlyFilterYear: currentYear,
            monthlyFilterDepartment: '',
            activeMonthlyTileFilter: 'all',
            monthlyData: {
                summary: {
                    total_employees: 0,
                    total_absent_days: 0,
                    total_leave_days: 0,
                    total_late_incidents: 0,
                    total_ot_hours: 0,
                    period_str: '',
                },
                rows: []
            },

            // Individual Attendance State
            individualEmployeeId: null,
            individualSearchTerm: '',
            individualFromDate: getStartOfMonthIso(),
            individualToDate: getEndOfMonthIso(),
            activeIndividualTileFilter: 'all',
            individualData: {
                emp_info: null,
                summary: {
                    total_days: 0,
                    present_days: 0,
                    late_days: 0,
                    total_late_minutes: 0,
                    early_exit_days: 0,
                    leave_days: 0,
                    absent_days: 0,
                    total_worked_hours: '-',
                    total_ot_hours: '-',
                    period_str: '',
                },
                rows: []
            },
            individualAutocompleteResults: [],
            showIndividualAutocomplete: false,

            // Central Leave State
            leaveFilterDepartment: '',
            leaveSummaryData: {
                details: []
            },

            // Leave Lookup State
            searchTerm: '',
            leaveLookupData: {},
            lookupAutocompleteResults: [],
            showLookupAutocomplete: false,
        });

        onWillStart(async () => {
            await this.loadFilterMeta();
            await this.loadCurrentMenuData();
        });
    }

    // Sidebar & Navigation
    toggleSidebar() {
        this.state.isSidebarCollapsed = !this.state.isSidebarCollapsed;
        localStorage.setItem('dsl_hr_nav_collapsed', this.state.isSidebarCollapsed ? 'true' : 'false');
    }

    toggleMobileSidebar() {
        this.state.mobileOpen = !this.state.mobileOpen;
    }

    closeMobileSidebar() {
        this.state.mobileOpen = false;
    }

    async selectMenu(menu) {
        if (this.state.currentMenu === menu) {
            return;
        }
        this.state.currentMenu = menu;
        this.closeMobileSidebar();
        await this.loadCurrentMenuData();
    }

    // Initial Filter Metadata
    async loadFilterMeta() {
        try {
            const meta = await this.orm.call('dsl.hr.dashboard', 'get_dashboard_filters', []);
            if (meta) {
                this.state.departments = meta.departments || [];
                this.state.employees = meta.employees || [];
                this.state.months = meta.months || [];
                this.state.years = meta.years || [];

                if (meta.user_department_id) {
                    const deptStr = String(meta.user_department_id);
                    this.state.filterDepartment = deptStr;
                    this.state.monthlyFilterDepartment = deptStr;
                    this.state.leaveFilterDepartment = deptStr;
                }
                if (meta.current_month) {
                    this.state.monthlyFilterMonth = String(meta.current_month);
                }
                if (meta.current_year) {
                    this.state.monthlyFilterYear = String(meta.current_year);
                }
                if (meta.user_employee_id) {
                    this.state.individualEmployeeId = meta.user_employee_id;
                    this.state.individualSearchTerm = meta.user_employee_name || '';
                } else if (this.state.employees.length > 0) {
                    this.state.individualEmployeeId = this.state.employees[0].id;
                    this.state.individualSearchTerm = this.state.employees[0].name || '';
                }
            }
        } catch (error) {
            console.error("Error loading dashboard filters:", error);
        }
    }

    // Load Data for Active Menu
    async loadCurrentMenuData() {
        this.state.isLoading = true;
        try {
            const menu = this.state.currentMenu;
            if (menu === 'management') {
                const res = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_daily_management_data',
                    [
                        this.state.filterStartDate,
                        this.state.filterEndDate,
                        this.state.filterDepartment || false,
                        this.state.filterEmployee || false
                    ]
                );
                this.state.managementData = res || { summary: {}, details: [] };
            } else if (menu === 'monthly_attendance') {
                const res = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_monthly_attendance_data',
                    [
                        this.state.monthlyFilterMonth,
                        this.state.monthlyFilterYear,
                        this.state.monthlyFilterDepartment || false
                    ]
                );
                this.state.monthlyData = res || { summary: {}, rows: [] };
            } else if (menu === 'individual_attendance') {
                const res = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_individual_attendance_data',
                    [
                        this.state.individualEmployeeId,
                        this.state.individualFromDate,
                        this.state.individualToDate,
                        this.state.individualSearchTerm
                    ]
                );
                this.state.individualData = res || { emp_info: null, summary: {}, rows: [] };
            } else if (menu === 'leave_summary') {
                const res = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_leave_summary_data',
                    [this.state.leaveFilterDepartment || false]
                );
                this.state.leaveSummaryData = res || { details: [] };
            } else if (menu === 'leave_lookup') {
                if (this.state.searchTerm) {
                    const res = await this.orm.call(
                        'dsl.hr.dashboard',
                        'get_employee_leave_lookup',
                        [this.state.searchTerm]
                    );
                    this.state.leaveLookupData = res || {};
                }
            }
        } catch (error) {
            console.error("Error loading dashboard menu data:", error);
            this.notification.add("Failed to load dashboard data. Please try again.", { type: 'danger' });
        } finally {
            this.state.isLoading = false;
        }
    }

    // Management Dashboard Handlers
    async onManagementFilterChange(key, value) {
        this.state[key] = value;
        await this.loadCurrentMenuData();
    }

    onManagementTileClick(status) {
        if (this.state.activeTileStatus === status && status !== 'all') {
            this.state.activeTileStatus = 'all';
        } else {
            this.state.activeTileStatus = status;
        }
    }

    get filteredManagementDetails() {
        const details = this.state.managementData.details || [];
        const status = this.state.activeTileStatus;
        if (!status || status === 'all') {
            return details;
        }
        if (status === 'missing-punch') {
            return details.filter(row => row.is_missing_punch || (row.status || '').toLowerCase().replace(/ /g, '-') === 'missing-punch');
        }
        return details.filter(row => {
            const s = (row.status || '').toLowerCase().replace(/ /g, '-');
            return s === status;
        });
    }

    // Monthly Attendance Handlers
    async onMonthlyFilterChange(key, value) {
        this.state[key] = value;
        await this.loadCurrentMenuData();
    }

    onMonthlyTileClick(filter) {
        if (this.state.activeMonthlyTileFilter === filter && filter !== 'all') {
            this.state.activeMonthlyTileFilter = 'all';
        } else {
            this.state.activeMonthlyTileFilter = filter;
        }
    }

    get filteredMonthlyRows() {
        const rows = this.state.monthlyData.rows || [];
        const filter = this.state.activeMonthlyTileFilter;
        if (!filter || filter === 'all') {
            return rows;
        }
        if (filter === 'absent') {
            return rows.filter(r => r.absent > 0);
        }
        if (filter === 'leave') {
            return rows.filter(r => (r.leave || 0) > 0);
        }
        if (filter === 'late') {
            return rows.filter(r => r.late_days > 0);
        }
        if (filter === 'ot') {
            return rows.filter(r => r.ot_hours && r.ot_hours !== '0' && r.ot_hours !== '-');
        }
        return rows;
    }

    async downloadMonthlyPdf() {
        try {
            const action = await this.orm.call(
                'dsl.hr.dashboard',
                'print_monthly_attendance_pdf',
                [
                    this.state.monthlyFilterMonth,
                    this.state.monthlyFilterYear,
                    this.state.monthlyFilterDepartment || false
                ]
            );
            if (action) {
                await this.action.doAction(action);
            }
        } catch (error) {
            console.error("Error generating monthly attendance PDF:", error);
            this.notification.add("Could not generate Monthly Attendance PDF.", { type: 'danger' });
        }
    }

    async drilldownIndividual(empId, empName) {
        if (!empId) {
            return;
        }
        this.state.individualEmployeeId = empId;
        this.state.individualSearchTerm = empName || '';

        const m = parseInt(this.state.monthlyFilterMonth) || (new Date().getMonth() + 1);
        const y = parseInt(this.state.monthlyFilterYear) || new Date().getFullYear();
        const monthStr = String(m).padStart(2, '0');
        const lastDay = new Date(y, m, 0).getDate();

        this.state.individualFromDate = `${y}-${monthStr}-01`;
        this.state.individualToDate = `${y}-${monthStr}-${String(lastDay).padStart(2, '0')}`;
        this.state.activeIndividualTileFilter = 'all';

        this.state.currentMenu = 'individual_attendance';
        await this.loadCurrentMenuData();
    }

    // Individual Attendance Handlers
    async onIndividualDateChange(key, value) {
        this.state[key] = value;
        await this.loadCurrentMenuData();
    }

    onIndividualSearchInput(ev) {
        const term = ev.target.value;
        this.state.individualSearchTerm = term;
        clearTimeout(this._individualSearchTimer);

        if (!term || term.trim().length < 2) {
            this.state.showIndividualAutocomplete = false;
            this.state.individualAutocompleteResults = [];
            return;
        }

        this._individualSearchTimer = setTimeout(async () => {
            try {
                const results = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_employee_typeahead',
                    [term.trim()]
                );
                this.state.individualAutocompleteResults = results || [];
                this.state.showIndividualAutocomplete = true;
            } catch (err) {
                console.error("Error fetching individual employee typeahead:", err);
            }
        }, 300);
    }

    onIndividualSearchKeydown(ev) {
        if (ev.key === 'Enter') {
            this.state.showIndividualAutocomplete = false;
            this.state.individualEmployeeId = null;
            this.loadCurrentMenuData();
        }
    }

    async selectIndividualAutocomplete(emp) {
        this.state.individualEmployeeId = emp.id;
        this.state.individualSearchTerm = emp.name;
        this.state.showIndividualAutocomplete = false;
        await this.loadCurrentMenuData();
    }

    onIndividualTileClick(filter) {
        if (this.state.activeIndividualTileFilter === filter && filter !== 'all') {
            this.state.activeIndividualTileFilter = 'all';
        } else {
            this.state.activeIndividualTileFilter = filter;
        }
    }

    get filteredIndividualRows() {
        const rows = this.state.individualData.rows || [];
        const filter = this.state.activeIndividualTileFilter;
        if (!filter || filter === 'all') {
            return rows;
        }
        if (filter === 'present') {
            return rows.filter(r => r.has_attendance);
        }
        if (filter === 'late') {
            return rows.filter(r => r.late_minutes > 0);
        }
        if (filter === 'early') {
            return rows.filter(r => r.early_exit_minutes > 0);
        }
        if (filter === 'absent') {
            return rows.filter(r => r.status === 'Absent');
        }
        if (filter === 'leave') {
            return rows.filter(r => r.leave_name);
        }
        if (filter === 'ot') {
            return rows.filter(r => r.overtime_hours && r.overtime_hours !== '0' && r.overtime_hours !== '-');
        }
        return rows;
    }

    async downloadIndividualPdf() {
        try {
            const empId = this.state.individualEmployeeId || (this.state.individualData.emp_info ? this.state.individualData.emp_info.id : null);
            if (!empId) {
                this.notification.add("Please select an employee first.", { type: 'warning' });
                return;
            }
            const action = await this.orm.call(
                'dsl.hr.dashboard',
                'print_individual_attendance_pdf',
                [
                    empId,
                    this.state.individualFromDate,
                    this.state.individualToDate
                ]
            );
            if (action) {
                await this.action.doAction(action);
            }
        } catch (error) {
            console.error("Error generating individual attendance PDF:", error);
            this.notification.add("Could not generate Individual Attendance PDF.", { type: 'danger' });
        }
    }

    // Central Leave Dashboard Handlers
    async onLeaveDepartmentChange(deptId) {
        this.state.leaveFilterDepartment = deptId;
        await this.loadCurrentMenuData();
    }

    async drilldownLeaveLookup(empName) {
        if (!empName) {
            return;
        }
        this.state.searchTerm = empName;
        this.state.currentMenu = 'leave_lookup';
        await this.loadCurrentMenuData();
    }

    // Leave Lookup Handlers
    onLookupSearchInput(ev) {
        const term = ev.target.value;
        this.state.searchTerm = term;
        clearTimeout(this._lookupSearchTimer);

        if (!term || term.trim().length < 2) {
            this.state.showLookupAutocomplete = false;
            this.state.lookupAutocompleteResults = [];
            return;
        }

        this._lookupSearchTimer = setTimeout(async () => {
            try {
                const results = await this.orm.call(
                    'dsl.hr.dashboard',
                    'get_employee_typeahead',
                    [term.trim()]
                );
                this.state.lookupAutocompleteResults = results || [];
                this.state.showLookupAutocomplete = true;
            } catch (err) {
                console.error("Error fetching leave lookup typeahead:", err);
            }
        }, 300);
    }

    onLookupSearchKeydown(ev) {
        if (ev.key === 'Enter') {
            this.state.showLookupAutocomplete = false;
            this.loadCurrentMenuData();
        }
    }

    async selectLookupAutocomplete(emp) {
        this.state.searchTerm = emp.name;
        this.state.showLookupAutocomplete = false;
        await this.loadCurrentMenuData();
    }

    getStatusClass(status) {
        if (!status) return '';
        return String(status).toLowerCase().replace(/\s+/g, '-');
    }

    getInitials(name) {
        if (!name) return 'EMP';
        const parts = name.trim().split(/\s+/);
        if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }

    String(val) {
        return String(val);
    }
}

actionRegistry.add("dsl_hr_dashboard_action", DslHrDashboard);
