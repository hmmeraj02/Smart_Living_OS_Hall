/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class HallOfficerDashboard extends Component {
    static template = "dsl_hall_officer_dashboard.OfficerDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = useState({
            sidebarCollapsed: false,
            mobileSidebarOpen: false,
            activeTab: 'all', // 'all', 'summary', 'leave', 'helpdesk', 'maintenance', 'notice'
            loading: false,
            user: null,
            halls: [],
            selectedHallId: null,
            selectedPeriod: 'all',
            activeHallName: 'Loading...',
            hallSummary: {
                total_rooms: 0,
                total_seats: 0,
                booked_seats: 0,
                available_seats: 0,
                occupancy_rate: 0,
                active_residents: 0,
                alloc_pending_officer: 0,
                alloc_recommended: 0,
                alloc_approved: 0,
                alloc_rejected: 0,
                transfer_pending: 0,
                transfer_approved: 0,
                renew_pending: 0,
                cancel_pending: 0,
            },
            studentLeave: {
                kpis: {
                    pending_leaves_count: 0,
                    currently_away_count: 0,
                    expected_today_count: 0,
                    overdue_returns_count: 0,
                },
                pending_leaves: [],
                today_expected_arrivals: [],
            },
            helpdesk: {
                kpis: {
                    open_tickets_count: 0,
                    urgent_tickets_count: 0,
                    in_progress_count: 0,
                    resolved_today_count: 0,
                },
                recent_tickets: [],
            },
            maintenance: {
                kpis: {
                    total_requests: 0,
                    pending_requests: 0,
                    in_progress_requests: 0,
                    completed_requests: 0,
                },
                recent_maintenance: [],
            },
            hallNotice: {
                kpis: {
                    active_notices_count: 0,
                },
                recent_notices: [],
            },
            actionLoadingId: null,
        });

        onWillStart(async () => {
            await this.fetchData();
        });
    }

    async fetchData(hallId = null, period = null) {
        this.state.loading = true;
        try {
            const hId = hallId !== null ? hallId : (this.state.selectedHallId || false);
            const prd = period !== null ? period : (this.state.selectedPeriod || 'all');
            const data = await this.orm.call(
                "dsl.hall.officer.dashboard",
                "get_officer_dashboard_data",
                [],
                {
                    hall_id: hId,
                    period: prd,
                }
            );

            this.state.user = data.user;
            this.state.halls = data.halls || [];
            this.state.selectedHallId = data.selected_hall_id;
            this.state.selectedPeriod = data.selected_period || 'all';
            this.state.activeHallName = data.active_hall_name;
            this.state.hallSummary = data.hall_summary || {};
            this.state.studentLeave = data.student_leave || {};
            this.state.helpdesk = data.helpdesk || {};
            this.state.maintenance = data.maintenance || {};
            this.state.hallNotice = data.hall_notice || {};
        } catch (error) {
            console.error("Error fetching hall officer dashboard data:", error);
            if (this.notification) {
                this.notification.add("Could not load Hall Officer Desk data.", { type: "danger" });
            }
        } finally {
            this.state.loading = false;
        }
    }

    async refreshData() {
        await this.fetchData(this.state.selectedHallId, this.state.selectedPeriod);
    }

    // ── Controls & Filter Handlers ──────────────────────────────────────────
    toggleSidebar() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    }

    toggleMobileSidebar() {
        this.state.mobileSidebarOpen = !this.state.mobileSidebarOpen;
    }

    closeMobileSidebar() {
        this.state.mobileSidebarOpen = false;
    }

    switchTab(tabKey) {
        this.state.activeTab = tabKey;
        this.closeMobileSidebar();
    }

    async onHallChange(ev) {
        const val = ev.target.value;
        const hallId = val === 'all' ? 'all' : parseInt(val, 10);
        this.state.selectedHallId = hallId;
        await this.fetchData(hallId, this.state.selectedPeriod);
    }

    async onPeriodChange(period) {
        this.state.selectedPeriod = period;
        await this.fetchData(this.state.selectedHallId, period);
    }

    // ── Direct 1-Click Operations (Student Leave) ───────────────────────────
    async onApproveStudentLeave(leaveId) {
        this.state.actionLoadingId = 'leave_approve_' + leaveId;
        try {
            const res = await this.orm.call(
                "dsl.hall.officer.dashboard",
                "approve_student_leave",
                [],
                { leave_id: leaveId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to approve leave.", { type: "danger" });
            } else {
                this.notification.add("Student leave approved successfully.", { type: "success" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    async onMarkStudentDeparted(leaveId) {
        this.state.actionLoadingId = 'leave_depart_' + leaveId;
        try {
            const res = await this.orm.call(
                "dsl.hall.officer.dashboard",
                "mark_student_departed",
                [],
                { leave_id: leaveId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to mark departure.", { type: "danger" });
            } else {
                this.notification.add("Student marked as Away / Departed.", { type: "info" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    async onMarkStudentReturned(leaveId) {
        this.state.actionLoadingId = 'leave_return_' + leaveId;
        try {
            const res = await this.orm.call(
                "dsl.hall.officer.dashboard",
                "mark_student_returned",
                [],
                { leave_id: leaveId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to mark returned.", { type: "danger" });
            } else {
                this.notification.add("Student marked as Returned to hall.", { type: "success" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    // ── Navigation & Shortcut Openers ──────────────────────────────────────
    openAllApps() {
        const appsBtn = document.querySelector(".o_grid_apps_menu__button") ||
                        document.querySelector(".o_navbar_apps_menu button") ||
                        document.querySelector(".o_menu_toggle");
        if (appsBtn) {
            appsBtn.click();
        } else {
            this.env.bus.trigger("APPS_MENU:STATE_CHANGED", true);
        }
    }

    openNewMaintenanceRequest() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Maintenance Request",
            res_model: "maintenance.request",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openNewNotice() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Hall Notice",
            res_model: "dsl.sl.core.notice",
            views: [[false, "form"]],
            context: { default_sl_type_search_code: 'SH' },
            target: "current",
        });
    }

    openNewSupportTicket() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Support Ticket",
            res_model: "support.ticket",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openRecord(model, id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openListView(model, name, domain = []) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: name,
            res_model: model,
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    get occupancyWidth() {
        const rate = this.state.hallSummary ? (this.state.hallSummary.occupancy_rate || 0) : 0;
        return Math.min(Math.max(rate, 0), 100);
    }

    // ── Formatting Helpers ─────────────────────────────────────────────────
    formatCurrency(amount) {
        return Number(amount || 0).toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    formatNumber(num) {
        return Number(num || 0).toLocaleString('en-US');
    }
}

registry.category("actions").add("dsl_hall_officer_dashboard.dashboard_action", HallOfficerDashboard);

