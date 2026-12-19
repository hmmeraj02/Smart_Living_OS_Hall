/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class ProvostDashboard extends Component {
    static template = "dsl_provost_dashboard.ProvostDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = useState({
            sidebarCollapsed: false,
            mobileSidebarOpen: false,
            activeNav: 'dashboard',
            loading: false,
            user: null,
            halls: [],
            selectedHallId: null,
            selectedPeriod: 'all',
            activeHallName: 'Loading...',
            kpis: {
                total_rooms: 0,
                total_seats: 0,
                booked_seats: 0,
                available_seats: 0,
                occupancy_rate: 0,
            },
            allocations: {
                pending_provost: 0,
                pending_total: 0,
                accepted: 0,
                rejected: 0,
                cancelled: 0,
            },
            transfers: {
                pending: 0,
                approved: 0,
                rejected: 0,
                draft: 0,
            },
            renewals: {
                pending: 0,
                accepted: 0,
                rejected: 0,
                cancelled: 0,
            },
            cancellations: {
                pending_provost: 0,
                pending_total: 0,
                accepted: 0,
                rejected: 0,
                cancelled: 0,
            },
            requisitions: {
                pending: 0,
                in_progress: 0,
                responded: 0,
            },
            complaints: {
                pending: 0,
                in_progress: 0,
                responded: 0,
            },
            leave_status: {
                pending: 0,
                away: 0,
                returned: 0,
            },
            quickAllocations: [],
            quickTransfers: [],
            pendingLeaveCount: 0,
            pendingSalaryCount: 0,
            pendingLeaves: [],
            salaryRecommendations: [],
            teamOfficersCount: 0,
            teamOfficers: [],
            teamTasks: [],
            teamKpis: {
                total_officers: 0,
                total_tasks: 0,
                pending_tasks: 0,
                in_progress_tasks: 0,
                completed_tasks: 0,
                assigned_by_me_count: 0,
            },
            selectedOfficerFilterId: null,
            taskStatusFilter: 'all',
            taskModal: {
                open: false,
                submitting: false,
                officerId: null,
                officerName: '',
                officerRole: '',
                officerAvatar: '',
                hallId: '',
                title: '',
                taskType: 'general',
                priority: '0',
                deadline: '',
                allocatedHours: '',
                description: '',
            },
            taskDetailModal: {
                open: false,
                task: null,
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
                "dsl.provost.dashboard",
                "get_provost_dashboard_data",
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
            this.state.kpis = data.kpis;
            this.state.allocations = data.allocations;
            this.state.transfers = data.transfers;
            this.state.renewals = data.renewals;
            this.state.cancellations = data.cancellations;
            this.state.requisitions = data.requisitions;
            this.state.complaints = data.complaints;
            this.state.leave_status = data.leave_status;
            this.state.quickAllocations = data.quick_pending_allocations || [];
            this.state.quickTransfers = data.quick_pending_transfers || [];
            this.state.pendingLeaveCount = data.pending_leave_count || 0;
            this.state.pendingLeaves = data.pending_leaves || [];
            this.state.pendingSalaryCount = data.pending_salary_count || 0;
            this.state.salaryRecommendations = data.salary_recommendations || [];
            this.state.teamOfficersCount = data.team_officers_count || 0;
            this.state.teamOfficers = data.team_officers || [];
            this.state.teamTasks = data.team_tasks || [];
            this.state.teamKpis = data.team_kpis || {
                total_officers: 0,
                total_tasks: 0,
                pending_tasks: 0,
                in_progress_tasks: 0,
                completed_tasks: 0,
                assigned_by_me_count: 0,
            };
            if (
                this.state.selectedOfficerFilterId &&
                !this.state.teamOfficers.some((o) => o.id === this.state.selectedOfficerFilterId)
            ) {
                this.state.selectedOfficerFilterId = null;
            }
        } catch (error) {
            console.error("Error fetching provost dashboard data:", error);
            if (this.notification) {
                this.notification.add("Could not load dashboard data.", { type: "danger" });
            }
        } finally {
            this.state.loading = false;
        }
    }

    // ── Sidebar Controls ───────────────────────────────────────────────────
    toggleSidebar() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    }

    toggleMobileSidebar() {
        this.state.mobileSidebarOpen = !this.state.mobileSidebarOpen;
    }

    closeMobileSidebar() {
        this.state.mobileSidebarOpen = false;
    }

    switchNav(navKey) {
        this.state.activeNav = navKey;
        this.state.mobileSidebarOpen = false;
    }

    // ── Leave Approval Handlers ───────────────────────────────────────────
    async onApproveLeave(leaveId) {
        this.state.actionLoadingId = 'leave_approve_' + leaveId;
        try {
            const res = await this.orm.call(
                "dsl.provost.dashboard",
                "approve_leave_request",
                [],
                { leave_id: leaveId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to approve leave.", { type: "danger" });
            } else {
                this.notification.add("Leave request approved successfully.", { type: "success" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    async onRefuseLeave(leaveId) {
        if (!confirm("Are you sure you want to refuse this leave request?")) return;
        this.state.actionLoadingId = 'leave_refuse_' + leaveId;
        try {
            const res = await this.orm.call(
                "dsl.provost.dashboard",
                "refuse_leave_request",
                [],
                { leave_id: leaveId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to refuse leave.", { type: "danger" });
            } else {
                this.notification.add("Leave request refused.", { type: "warning" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    onViewLeave(leaveId) {
        this.action.doAction({
            name: "Time Off Details",
            type: "ir.actions.act_window",
            res_model: "hr.leave",
            res_id: leaveId,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                this.refreshData();
            }
        });
    }

    // ── Salary Recommendation Handlers ─────────────────────────────────────
    async onApproveSalary(recordId) {
        this.state.actionLoadingId = 'salary_approve_' + recordId;
        try {
            const res = await this.orm.call(
                "dsl.provost.dashboard",
                "approve_salary_recommendation",
                [],
                { record_id: recordId }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to approve salary recommendation.", { type: "danger" });
            } else {
                this.notification.add("Salary recommendation approved successfully.", { type: "success" });
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            this.state.actionLoadingId = null;
        }
    }

    onViewSalary(recordId) {
        this.action.doAction({
            name: "Salary Recommendation Details",
            type: "ir.actions.act_window",
            res_model: "diu_payroll.salary_apply_approve",
            res_id: recordId,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                this.refreshData();
            }
        });
    }

    // ── My Team & Task Assignment Handlers ─────────────────────────────────
    get filteredTeamTasks() {
        let tasks = this.state.teamTasks || [];
        if (this.state.selectedOfficerFilterId) {
            tasks = tasks.filter(
                (t) => t.officer_ids && t.officer_ids.includes(this.state.selectedOfficerFilterId)
            );
        }
        const sf = this.state.taskStatusFilter;
        if (sf === 'assigned_by_me') {
            tasks = tasks.filter((t) => t.is_assigned_by_me);
        } else if (sf === 'todo' || sf === 'in_progress' || sf === 'completed') {
            tasks = tasks.filter((t) => t.status_category === sf);
        }
        return tasks;
    }

    get selectedFilterOfficerName() {
        if (!this.state.selectedOfficerFilterId) return '';
        const found = (this.state.teamOfficers || []).find(
            (o) => o.id === this.state.selectedOfficerFilterId
        );
        return found ? found.name : '';
    }

    get modalAvailableHalls() {
        const officerId = this.state.taskModal.officerId;
        if (officerId) {
            const found = (this.state.teamOfficers || []).find((o) => o.id === officerId);
            if (found && found.halls && found.halls.length > 0) {
                return found.halls;
            }
        }
        return this.state.halls || [];
    }

    filterTasksByOfficer(officerId) {
        if (this.state.selectedOfficerFilterId === officerId) {
            this.state.selectedOfficerFilterId = null;
        } else {
            this.state.selectedOfficerFilterId = officerId;
        }
    }

    clearOfficerTaskFilter() {
        this.state.selectedOfficerFilterId = null;
    }

    setTaskStatusFilter(filterKey) {
        this.state.taskStatusFilter = filterKey;
    }

    openAssignTaskModal(officer = null) {
        const targetOfficer = officer || (this.state.teamOfficers && this.state.teamOfficers.length > 0 ? this.state.teamOfficers[0] : null);
        let defaultHallId = null;
        if (targetOfficer && targetOfficer.halls && targetOfficer.halls.length > 0) {
            if (
                this.state.selectedHallId &&
                targetOfficer.halls.some((h) => h.id === this.state.selectedHallId)
            ) {
                defaultHallId = this.state.selectedHallId;
            } else {
                defaultHallId = targetOfficer.halls[0].id;
            }
        } else if (this.state.selectedHallId) {
            defaultHallId = this.state.selectedHallId;
        }

        this.state.taskModal.open = true;
        this.state.taskModal.submitting = false;
        this.state.taskModal.officerId = targetOfficer ? targetOfficer.id : null;
        this.state.taskModal.officerName = targetOfficer ? targetOfficer.name : '';
        this.state.taskModal.officerRole = targetOfficer ? targetOfficer.designation : 'Hall Officer';
        this.state.taskModal.officerAvatar = targetOfficer ? targetOfficer.avatar_url : '';
        this.state.taskModal.hallId = defaultHallId;
        this.state.taskModal.title = '';
        this.state.taskModal.taskType = 'general';
        this.state.taskModal.priority = '0';
        this.state.taskModal.deadline = '';
        this.state.taskModal.allocatedHours = '';
        this.state.taskModal.description = '';
    }

    closeAssignTaskModal() {
        this.state.taskModal.open = false;
        this.state.taskModal.submitting = false;
    }

    onModalOfficerChange(ev) {
        const val = parseInt(ev.target.value, 10) || null;
        this.state.taskModal.officerId = val;
        const found = (this.state.teamOfficers || []).find((o) => o.id === val);
        if (found) {
            this.state.taskModal.officerName = found.name;
            this.state.taskModal.officerRole = found.designation;
            this.state.taskModal.officerAvatar = found.avatar_url;
            if (found.halls && found.halls.length > 0) {
                this.state.taskModal.hallId = found.halls[0].id;
            } else {
                this.state.taskModal.hallId = null;
            }
        }
    }

    onModalFieldChange(field, ev) {
        if (field === 'hallId') {
            this.state.taskModal.hallId = parseInt(ev.target.value, 10) || null;
        } else {
            this.state.taskModal[field] = ev.target.value;
        }
    }

    setModalPriority(prio) {
        this.state.taskModal.priority = prio;
    }

    async submitAssignTask() {
        const modal = this.state.taskModal;
        if (!modal.officerId) {
            this.notification.add("Please select a Responsible Hall Officer.", { type: "warning" });
            return;
        }
        const cleanTitle = (modal.title || '').trim();
        if (!cleanTitle) {
            this.notification.add("Please enter a Task Title.", { type: "warning" });
            return;
        }

        modal.submitting = true;
        try {
            const res = await this.orm.call(
                "dsl.provost.dashboard",
                "assign_task_to_officer",
                [],
                {
                    officer_user_id: modal.officerId,
                    title: cleanTitle,
                    hall_id: modal.hallId || false,
                    task_type: modal.taskType || 'general',
                    priority: modal.priority || '0',
                    deadline: modal.deadline || false,
                    allocated_hours: parseFloat(modal.allocatedHours) || 0.0,
                    description: modal.description || '',
                }
            );
            if (res && res.status === "error") {
                this.notification.add(res.message || "Failed to assign task.", { type: "danger" });
            } else {
                this.notification.add(
                    (res && res.message) || "Task assigned successfully!",
                    { type: "success" }
                );
                this.closeAssignTaskModal();
                await this.refreshData();
            }
        } catch (err) {
            this.notification.add(err.message || String(err), { type: "danger" });
        } finally {
            modal.submitting = false;
        }
    }

    onViewTask(task) {
        if (task && task.can_open_form) {
            this.action.doAction(
                {
                    name: "Task Details",
                    type: "ir.actions.act_window",
                    res_model: "project.task",
                    res_id: task.id,
                    views: [[false, "form"]],
                    target: "new",
                },
                {
                    onClose: () => {
                        this.refreshData();
                    },
                }
            );
        } else if (task) {
            this.state.taskDetailModal.open = true;
            this.state.taskDetailModal.task = task;
        }
    }

    closeTaskDetailModal() {
        this.state.taskDetailModal.open = false;
        this.state.taskDetailModal.task = null;
    }

    // ── Hall & Period Filter Controls ──────────────────────────────────────
    onHallChange(ev) {
        const val = ev.target.value;
        const newHallId = (val && val !== 'all' && val !== 'none') ? parseInt(val) : false;
        this.state.selectedHallId = newHallId;
        this.fetchData(newHallId, this.state.selectedPeriod);
    }

    onPeriodChange(ev) {
        const val = ev.target.value;
        this.state.selectedPeriod = val;
        this.fetchData(this.state.selectedHallId, val);
    }

    refreshData() {
        this.fetchData(this.state.selectedHallId, this.state.selectedPeriod);
    }

    // ── Domain Helpers ─────────────────────────────────────────────────────
    _getHallDomain(fieldName = 'sl_id') {
        const domain = [];
        if (this.state.selectedHallId) {
            domain.push([fieldName, '=', this.state.selectedHallId]);
        } else if (this.state.halls && this.state.halls.length > 0 && this.state.user && !this.state.user.is_admin) {
            domain.push([fieldName, 'in', this.state.halls.map(h => h.id)]);
        }
        return domain;
    }

    // ── KPI Click Handlers ─────────────────────────────────────────────────
    openRooms() {
        const domain = [
            ['sl_id.sl_type_id.search_code', '=', 'SH'],
            ...this._getHallDomain('sl_id'),
        ];
        this.action.doAction({
            name: "Hall Rooms",
            type: "ir.actions.act_window",
            res_model: "dsl.room",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openAvailableRooms() {
        const domain = [
            ['sl_id.sl_type_id.search_code', '=', 'SH'],
            ['available_count', '>', 0],
            ...this._getHallDomain('sl_id'),
        ];
        this.action.doAction({
            name: "Available Rooms & Beds",
            type: "ir.actions.act_window",
            res_model: "dsl.room",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    // ── Core Approvals Click Handlers ──────────────────────────────────────
    openAllocations(status) {
        const domain = [
            ['sl_id.sl_type_id.search_code', '=', 'SH'],
            ...this._getHallDomain('sl_id'),
        ];
        let title = "Allocation Requests";

        if (status === 'accounts_recommended') {
            title = "Awaiting Provost Final Approval";
            domain.push(['state', '=', 'accounts_recommended']);
        } else if (status === 'provost_approved') {
            title = "Approved Allocations";
            domain.push(['state', '=', 'provost_approved']);
        } else if (status === 'rejected') {
            title = "Rejected Allocations";
            domain.push('|', ['provost_approve_status', '=', 'rejected'], '&', ['state', '=', 'cancelled'], ['sl_recommend_status', '=', 'rejected']);
        } else if (status === 'cancelled') {
            title = "Cancelled Allocations";
            domain.push(['state', 'in', ['cancelled', 'deallocated']]);
        }

        this.action.doAction({
            name: title,
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.request",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openTransfers(status) {
        const domain = [...this._getHallDomain('old_sl_id')];
        let title = "Room Transfers";

        if (status === 'submitted') {
            title = "Transfers Awaiting Provost Approval";
            domain.push(['state', '=', 'submitted']);
        } else if (status === 'approved') {
            title = "Approved Transfers";
            domain.push(['state', 'in', ['approved', 'done']]);
        } else if (status === 'rejected') {
            title = "Rejected Transfers";
            domain.push(['state', '=', 'rejected']);
        } else if (status === 'draft') {
            title = "Draft Transfers";
            domain.push(['state', '=', 'draft']);
        }

        this.action.doAction({
            name: title,
            type: "ir.actions.act_window",
            res_model: "dsl.sl.room.transfer",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openRenewals(status) {
        const domain = [...this._getHallDomain('sl_id')];
        let title = "Renew Requests";

        if (status === 'pending') {
            title = "Pending Renew Requests";
            domain.push(['state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended']]);
        } else if (status === 'accepted') {
            title = "Approved Renewals";
            domain.push(['state', 'in', ['provost_approved', 'accounts_recommended']]);
        } else if (status === 'rejected') {
            title = "Rejected Renewals";
            domain.push('|', ['sl_recommend_status', '=', 'rejected'], ['accounts_recommend_status', '=', 'rejected']);
        } else if (status === 'cancelled') {
            title = "Cancelled Renewals";
            domain.push(['state', '=', 'cancelled']);
        }

        this.action.doAction({
            name: title,
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.renew",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openCancellations(status) {
        const domain = [...this._getHallDomain('sl_id')];
        let title = "Cancel / Clearance Requests";

        if (status === 'accounts_recommended') {
            title = "Awaiting Provost Final Clearance Approval";
            domain.push(['state', '=', 'accounts_recommended']);
        } else if (status === 'provost_approved') {
            title = "Approved Clearances";
            domain.push(['state', '=', 'provost_approved']);
        } else if (status === 'rejected') {
            title = "Rejected Clearances";
            domain.push(['provost_approve_status', '=', 'rejected']);
        } else if (status === 'cancelled') {
            title = "Cancelled Requests";
            domain.push(['state', '=', 'cancelled']);
        }

        this.action.doAction({
            name: title,
            type: "ir.actions.act_window",
            res_model: "dsl.sl.allocation.cancel",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    // ── Welfare & Support Click Handlers ───────────────────────────────────
    openRequisitions(status) {
        const domain = [
            ['sl_type_id.search_code', '=', 'SH'],
            ...this._getHallDomain('sl_id'),
        ];
        if (status === 'pending') {
            domain.push(['state', 'in', ['new', 'submit']]);
        } else if (status === 'completed') {
            domain.push(['state', '=', 'completed']);
        }

        this.action.doAction({
            name: "Hall Requisitions",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.requisition",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openComplaints(status) {
        const domain = [
            ['sl_type_id.search_code', '=', 'SH'],
            ...this._getHallDomain('sl_id'),
        ];
        if (status === 'pending') {
            domain.push(['state', '=', 'new']);
        } else if (status === 'completed') {
            domain.push(['state', '=', 'completed']);
        }

        this.action.doAction({
            name: "Hall Complaints & Suggestions",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.complain",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openLeaves(status) {
        const domain = [...this._getHallDomain('sl_id')];
        if (status === 'departed') {
            domain.push(['state', '=', 'departed']);
        } else if (status === 'returned') {
            domain.push(['state', '=', 'returned']);
        }

        this.action.doAction({
            name: "Student Leave Status",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.leave.status",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    // ── Quick Links ────────────────────────────────────────────────────────
    openNotices() {
        this.action.doAction({
            name: "Hall Notices",
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.notice",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: [['sl_type_code', '=', 'SH']],
            target: "current",
        });
    }

    openHallSettings() {
        this.action.doAction({
            name: "Hall Settings",
            type: "ir.actions.act_window",
            res_model: "res.config.settings",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openRecord(model, resId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("dsl_provost_dashboard.dashboard_action", ProvostDashboard);
