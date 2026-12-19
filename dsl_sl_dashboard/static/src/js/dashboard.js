/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, useEffect, useRef, onWillUnmount, markup } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { rpc } from "@web/core/network/rpc";

export class SlDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            slCount: 0,
            levelCount: 0,
            roomCount: 0,
            totalCapacity: 0,
            totalAllocated: 0,
            totalAvailable: 0,
            allocSlRec: 0,
            allocAccRec: 0,
            allocProvRec: 0,
            renewDraft: 0,
            renewSlRec: 0,
            renewAccRec: 0,
            cancelSlRec: 0,
            cancelAccRec: 0,
            cancelProvRec: 0,
            transferPendingSubmit: 0,
            transferPendingApprove: 0,
            transferPendingDone: 0,
            reqNew: 0,
            reqInProgress: 0,
            reqCompleted: 0,
            cmpNew: 0,
            cmpInProgress: 0,
            cmpCompleted: 0,
            notices: [],
            maleTotal: 0,
            maleAllocated: 0,
            maleInProgress: 0,
            maleAvailable: 0,
            femaleTotal: 0,
            femaleAllocated: 0,
            femaleInProgress: 0,
            femaleAvailable: 0,
            isSlAdmin: false,
            isUnrestricted: false,
            currentUserId: null,
            users: [],
            selectedUser: 'all',
            sls: [],
            selectedSl: 'all',
            startDate: '',
            endDate: '',
            chartAlloc: [0,0,0,0],
            chartRenew: [0,0,0,0],
            chartCancel: [0,0,0,0],
            // AI assistant chat panel
            aiOpen: false,
            aiMaximized: false,
            aiMessages: [],
            aiInput: '',
            aiLoading: false,
            aiFile: null,
            aiListening: false,
        });

        this.chartRef = useRef("requestChart");
        this.chartInstance = null;

        this.reqChartRef = useRef("reqChart");
        this.reqChartInstance = null;

        this.cmpChartRef = useRef("cmpChart");
        this.cmpChartInstance = null;

        this.aiBodyRef = useRef("aiBody");
        this.aiFileInputRef = useRef("aiFileInput");
        this._recognition = null;

        onWillStart(async () => {
            await Promise.all([
                this.fetchData(),
                loadBundle("web.chartjs_lib")
            ]);
        });

        useEffect(() => {
            this.renderChart();
            this.renderPieCharts();
        });

        onWillUnmount(() => {
            if (this.chartInstance) this.chartInstance.destroy();
            if (this.reqChartInstance) this.reqChartInstance.destroy();
            if (this.cmpChartInstance) this.cmpChartInstance.destroy();
            if (this._recognition) {
                try { this._recognition.stop(); } catch (e) { /* ignore */ }
            }
        });
    }

    async fetchData() {
        const data = await this.orm.call("dsl.sl", "get_dashboard_data", [], {
            start_date: this.state.startDate || false,
            end_date: this.state.endDate || false,
            user_id: this.state.selectedUser !== 'all' ? parseInt(this.state.selectedUser) : false,
            sl_id: this.state.selectedSl !== 'all' ? parseInt(this.state.selectedSl) : false,
        });

        this.state.slCount = data.sl_count;
        this.state.levelCount = data.level_count;
        this.state.roomCount = data.room_count;
        this.state.totalCapacity = data.total_capacity;
        this.state.totalAllocated = data.total_allocated;
        this.state.totalAvailable = data.total_available;

        this.state.allocSlRec = data.alloc_sl_rec;
        this.state.allocAccRec = data.alloc_acc_rec;
        this.state.allocProvRec = data.alloc_prov_rec;

        this.state.renewDraft = data.renew_draft;
        this.state.renewSlRec = data.renew_sl_rec;
        this.state.renewAccRec = data.renew_acc_rec;

        this.state.cancelSlRec = data.cancel_sl_rec;
        this.state.cancelAccRec = data.cancel_acc_rec;
        this.state.cancelProvRec = data.cancel_prov_rec;

        this.state.transferPendingSubmit = data.transfer_pending_submit || 0;
        this.state.transferPendingApprove = data.transfer_pending_approve || 0;
        this.state.transferPendingDone = data.transfer_pending_done || 0;

        this.state.reqNew = data.req_new;
        this.state.reqInProgress = data.req_in_progress;
        this.state.reqCompleted = data.req_completed;

        this.state.cmpNew = data.cmp_new;
        this.state.cmpInProgress = data.cmp_in_progress;
        this.state.cmpCompleted = data.cmp_completed;

        this.state.notices = data.notices || [];
        this.state.maleTotal = data.male_total;
        this.state.maleAllocated = data.male_allocated;
        this.state.maleInProgress = data.male_in_progress;
        this.state.maleAvailable = data.male_available;
        this.state.femaleTotal = data.female_total;
        this.state.femaleAllocated = data.female_allocated;
        this.state.femaleInProgress = data.female_in_progress;
        this.state.femaleAvailable = data.female_available;

        this.state.isSlAdmin = data.is_sl_admin;
        this.state.isUnrestricted = Boolean(data.is_unrestricted);
        this.state.currentUserId = data.current_user_id;

        this.state.chartAlloc = data.chart_alloc || [0,0,0,0];
        this.state.chartRenew = data.chart_renew || [0,0,0,0];
        this.state.chartCancel = data.chart_cancel || [0,0,0,0];

        if (data.users && data.users.length > 0) {
            this.state.users = data.users;
        }

        if (data.sls && data.sls.length > 0) {
            this.state.sls = data.sls;
        }

        if (!this.state.isUnrestricted) {
            this.state.selectedUser = this.state.currentUserId;
        }
    }

    async applyFilter() {
        await this.fetchData();
    }

    renderChart() {
        if (!this.chartRef.el) return;

        if (this.chartInstance) {
            this.chartInstance.destroy();
        }

        const ctx = this.chartRef.el.getContext('2d');
        const data = {
            labels: ['Requested', 'In Progress', 'Allocated', 'Cancelled'],
            datasets: [
                {
                    label: 'Allocation',
                    backgroundColor: '#0d6efd',
                    data: this.state.chartAlloc
                },
                {
                    label: 'Renew',
                    backgroundColor: '#198754',
                    data: this.state.chartRenew
                },
                {
                    label: 'Cancel',
                    backgroundColor: '#dc3545',
                    data: this.state.chartCancel
                }
            ]
        };

        this.chartInstance = new Chart(ctx, {
            type: 'bar',
            data: data,
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            precision: 0
                        }
                    }
                },
                plugins: {
                    legend: {
                        position: 'top',
                    }
                }
            }
        });
    }

    renderPieCharts() {
        if (this.reqChartRef.el) {
            if (this.reqChartInstance) this.reqChartInstance.destroy();
            const ctxReq = this.reqChartRef.el.getContext('2d');
            this.reqChartInstance = new Chart(ctxReq, {
                type: 'pie',
                data: {
                    labels: ['New', 'In Progress', 'Completed'],
                    datasets: [{
                        data: [this.state.reqNew, this.state.reqInProgress, this.state.reqCompleted],
                        backgroundColor: ['#17a2b8', '#ffc107', '#28a745']
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false }
            });
        }

        if (this.cmpChartRef.el) {
            if (this.cmpChartInstance) this.cmpChartInstance.destroy();
            const ctxCmp = this.cmpChartRef.el.getContext('2d');
            this.cmpChartInstance = new Chart(ctxCmp, {
                type: 'pie',
                data: {
                    labels: ['New', 'In Progress', 'Completed'],
                    datasets: [{
                        data: [this.state.cmpNew, this.state.cmpInProgress, this.state.cmpCompleted],
                        backgroundColor: ['#17a2b8', '#ffc107', '#28a745']
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false }
            });
        }
    }

    getSlDomain() {
        let domain = [];
        if (this.state.selectedSl !== 'all') {
            domain.push(['id', '=', parseInt(this.state.selectedSl)]);
        }
        if (this.state.selectedUser !== 'all') {
            const userId = parseInt(this.state.selectedUser);
            domain.push('|');
            domain.push(['responsible_sl_officer_ids', 'in', userId]);
            domain.push(['responsible_provost_ids', 'in', userId]);
        }
        return domain;
    }

    getRoomDomain() {
        let domain = [];
        if (this.state.selectedSl !== 'all') {
            domain.push(['sl_id', '=', parseInt(this.state.selectedSl)]);
        }
        if (this.state.selectedUser !== 'all') {
            const userId = parseInt(this.state.selectedUser);
            domain.push('|');
            domain.push(['sl_id.responsible_sl_officer_ids', 'in', userId]);
            domain.push(['sl_id.responsible_provost_ids', 'in', userId]);
        }
        return domain;
    }

    getAllocationDomain(state) {
        let domain = [['state', '=', state]];
        if (this.state.startDate) {
            domain.push(['create_date', '>=', this.state.startDate]);
        }
        if (this.state.endDate) {
            domain.push(['create_date', '<=', this.state.endDate]);
        }
        if (this.state.selectedSl !== 'all') {
            domain.push(['sl_id', '=', parseInt(this.state.selectedSl)]);
        }
        if (this.state.selectedUser !== 'all') {
            const userId = parseInt(this.state.selectedUser);
            domain.push('|');
            domain.push(['sl_id.responsible_sl_officer_ids', 'in', userId]);
            domain.push(['sl_id.responsible_provost_ids', 'in', userId]);
        }
        return domain;
    }

    getRequisitionDomain(state) {
        let domain = [['sl_type_id.search_code', '=', 'SH']];
        if (Array.isArray(state)) {
            domain.push(['state', 'in', state]);
        } else {
            domain.push(['state', '=', state]);
        }
        if (this.state.startDate) domain.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate) domain.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedSl !== 'all') domain.push(['sl_id', '=', parseInt(this.state.selectedSl)]);
        domain.push(['sl_id.core_requisition_responsible_user_ids', 'in', this.state.currentUserId]);
        return domain;
    }

    getComplainDomain(state) {
        let domain = [['sl_type_id.search_code', '=', 'SH']];
        if (Array.isArray(state)) {
            domain.push(['state', 'in', state]);
        } else {
            domain.push(['state', '=', state]);
        }
        if (this.state.startDate) domain.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate) domain.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedSl !== 'all') domain.push(['sl_id', '=', parseInt(this.state.selectedSl)]);
        domain.push(['level_id.complain_responsible_user_ids', 'in', this.state.currentUserId]);
        return domain;
    }

    getNoticeDomain() {
        let domain = [['is_published', '=', true], ['sl_type_id.search_code', '=', 'SH']];
        if (this.state.startDate) domain.push(['from_date', '>=', this.state.startDate]);
        if (this.state.endDate) domain.push(['to_date', '<=', this.state.endDate]);
        return domain;
    }

    openSls() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Smart Livings",
            res_model: "dsl.sl",
            domain: this.getSlDomain(),
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openLevels() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Levels",
            res_model: "dsl.level",
            domain: this.getRoomDomain(),
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openRooms() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Rooms",
            res_model: "dsl.room",
            domain: this.getRoomDomain(),
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openCapacityRooms() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Rooms by Capacity",
            res_model: "dsl.room",
            domain: this.getRoomDomain(),
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openAllocatedRooms() {
        let domain = this.getRoomDomain();
        domain.push(["total_allocated", ">", 0]);
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Allocated Rooms",
            res_model: "dsl.room",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openAvailableRooms() {
        let domain = this.getRoomDomain();
        domain.push(["available_count", ">", 0]);
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Available Rooms",
            res_model: "dsl.room",
            domain: domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openAllocSlRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending SL Recommend (Allocation)", res_model: "dsl.sl.allocation.request", domain: this.getAllocationDomain('submitted'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openAllocAccRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Accounts Recommend (Allocation)", res_model: "dsl.sl.allocation.request", domain: this.getAllocationDomain('sl_recommended'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openAllocProvRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Provost Approve (Allocation)", res_model: "dsl.sl.allocation.request", domain: this.getAllocationDomain('accounts_recommended'), views: [[false, "list"], [false, "form"]], target: "current" });
    }

    openRenewDraft() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Submit (Renew)", res_model: "dsl.sl.allocation.renew", domain: this.getAllocationDomain('draft'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openRenewSlRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending SL Recommend (Renew)", res_model: "dsl.sl.allocation.renew", domain: this.getAllocationDomain('submitted'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openRenewAccRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Accounts Recommend (Renew)", res_model: "dsl.sl.allocation.renew", domain: this.getAllocationDomain('sl_recommended'), views: [[false, "list"], [false, "form"]], target: "current" });
    }

    openCancelSlRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending SL Recommend (Cancel)", res_model: "dsl.sl.allocation.cancel", domain: this.getAllocationDomain('submitted'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openCancelAccRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Accounts Recommend (Cancel)", res_model: "dsl.sl.allocation.cancel", domain: this.getAllocationDomain('sl_recommended'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openCancelProvRec() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Pending Provost Approved (Cancel)", res_model: "dsl.sl.allocation.cancel", domain: this.getAllocationDomain('accounts_recommended'), views: [[false, "list"], [false, "form"]], target: "current" });
    }

    getTransferDomain(state) {
        let domain = [['state', '=', state]];
        if (this.state.startDate) domain.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate) domain.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedSl !== 'all') {
            const slId = parseInt(this.state.selectedSl);
            domain.push('|');
            domain.push(['old_sl_id', '=', slId]);
            domain.push(['new_sl_id', '=', slId]);
        }
        if (this.state.selectedUser !== 'all') {
            const userId = parseInt(this.state.selectedUser);
            domain.push('|', '|', '|');
            domain.push(['old_sl_id.responsible_sl_officer_ids', 'in', userId]);
            domain.push(['old_sl_id.responsible_provost_ids', 'in', userId]);
            domain.push(['new_sl_id.responsible_sl_officer_ids', 'in', userId]);
            domain.push(['new_sl_id.responsible_provost_ids', 'in', userId]);
        }
        return domain;
    }
    openTransferPendingSubmit() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Room Transfers - Pending Submit", res_model: "dsl.sl.room.transfer", domain: this.getTransferDomain('draft'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openTransferPendingApprove() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Room Transfers - Pending Approve", res_model: "dsl.sl.room.transfer", domain: this.getTransferDomain('submitted'), views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openTransferPendingDone() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Room Transfers - Pending Done", res_model: "dsl.sl.room.transfer", domain: this.getTransferDomain('approved'), views: [[false, "list"], [false, "form"]], target: "current" });
    }

    openReqNew() { this.action.doAction({ type: "ir.actions.act_window", name: "New Requisition", res_model: "dsl.sl.core.requisition", domain: this.getRequisitionDomain('new'), views: [[false, "list"], [false, "form"]], target: "current" }); }
    openReqInProgress() { this.action.doAction({ type: "ir.actions.act_window", name: "In Progress Requisition", res_model: "dsl.sl.core.requisition", domain: this.getRequisitionDomain(['in_progress', 'pending']), views: [[false, "list"], [false, "form"]], target: "current" }); }
    openReqCompleted() { this.action.doAction({ type: "ir.actions.act_window", name: "Completed Requisition", res_model: "dsl.sl.core.requisition", domain: this.getRequisitionDomain('completed'), views: [[false, "list"], [false, "form"]], target: "current" }); }

    openCmpNew() { this.action.doAction({ type: "ir.actions.act_window", name: "New Complaint", res_model: "dsl.sl.core.complain", domain: this.getComplainDomain('new'), views: [[false, "list"], [false, "form"]], target: "current" }); }
    openCmpInProgress() { this.action.doAction({ type: "ir.actions.act_window", name: "In Progress Complaint", res_model: "dsl.sl.core.complain", domain: this.getComplainDomain(['in_progress', 'pending']), views: [[false, "list"], [false, "form"]], target: "current" }); }
    openCmpCompleted() { this.action.doAction({ type: "ir.actions.act_window", name: "Completed Complaint", res_model: "dsl.sl.core.complain", domain: this.getComplainDomain('completed'), views: [[false, "list"], [false, "form"]], target: "current" }); }

    openNotices() { this.action.doAction({ type: "ir.actions.act_window", name: "Published Notices", res_model: "dsl.sl.core.notice", domain: this.getNoticeDomain(), views: [[false, "list"], [false, "form"]], target: "current" }); }
    openNotice(ev) {
        const noticeId = parseInt(ev.currentTarget.dataset.id);
        if (noticeId) {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "dsl.sl.core.notice",
                res_id: noticeId,
                views: [[false, "form"]],
                target: "current"
            });
        }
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
            if (res && res.success && res.response) {
                answer = res.response;
            } else if (res && res.error) {
                answer = "Error: " + res.error;
            } else {
                answer = "Sorry, I couldn't get a response.";
            }
            this.state.aiMessages.push({ role: "assistant", text: answer });
        } catch (e) {
            this.state.aiMessages.push({
                role: "assistant",
                text: "The AI service is unavailable right now. Please make sure the AI Assistant is installed and configured.",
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
        const inline = (s) =>
            escapeHtml(s)
                .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
                .replace(/__(.+?)__/g, "<strong>$1</strong>")
                .replace(/`([^`]+?)`/g, "<code>$1</code>");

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

SlDashboard.template = "dsl_sl_dashboard.Dashboard";
registry.category("actions").add("dsl_sl_dashboard.dashboard_action", SlDashboard);
