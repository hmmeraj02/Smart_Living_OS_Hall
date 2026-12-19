/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class DiningDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            totalSession: 0,
            activeSession: 0,
            pendingSession: 0,
            totalCapacity: 0,
            allocatedCapacity: 0,
            availableCapacity: 0,
            totalRegistration: 0,
            activeRegistration: 0,
            pendingRegistration: 0,
            cancelRequest: 0,
            totalMealOff: 0,
            totalGuestMeal: 0,
            todayDiningOrder: 0,
            todayPurchaseOrder: 0,
            todayKitchenOrder: 0,
            sessions: [],
            users: [],
            startDate: '',
            endDate: '',
            selectedUser: 'all',
            selectedSession: 'all',
        });

        onWillStart(async () => {
            await this.fetchData();
        });
    }

    async fetchData() {
        const data = await this.orm.call(
            "dsl.sl.dining.session",
            "get_dining_dashboard_data",
            [],
            {
                start_date: this.state.startDate || false,
                end_date: this.state.endDate || false,
                user_id: this.state.selectedUser !== 'all'
                    ? parseInt(this.state.selectedUser) : false,
                session_id: this.state.selectedSession !== 'all'
                    ? parseInt(this.state.selectedSession) : false,
            }
        );

        this.state.totalSession       = data.total_session;
        this.state.activeSession      = data.active_session;
        this.state.pendingSession     = data.pending_session;
        this.state.totalCapacity      = data.total_capacity;
        this.state.allocatedCapacity  = data.allocated_capacity;
        this.state.availableCapacity  = data.available_capacity;
        this.state.totalRegistration  = data.total_registration;
        this.state.activeRegistration = data.active_registration;
        this.state.pendingRegistration= data.pending_registration;
        this.state.cancelRequest      = data.cancel_request;
        this.state.totalMealOff       = data.total_meal_off;
        this.state.totalGuestMeal     = data.total_guest_meal;
        this.state.todayDiningOrder   = data.today_dining_order;
        this.state.todayPurchaseOrder = data.today_purchase_order;
        this.state.todayKitchenOrder  = data.today_kitchen_order;
        if (data.sessions && data.sessions.length > 0) this.state.sessions = data.sessions;
        if (data.users   && data.users.length   > 0) this.state.users    = data.users;
    }

    async applyFilter() { await this.fetchData(); }

    _sessionBaseDomain(extra) {
        const d = [...(extra || [])];
        if (this.state.startDate) d.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate)   d.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedSession !== 'all') d.push(['id', '=', parseInt(this.state.selectedSession)]);
        if (this.state.selectedUser    !== 'all') d.push(['allow_user_ids', 'in', [parseInt(this.state.selectedUser)]]);
        return d;
    }

    _regBaseDomain(extra) {
        const d = [...(extra || [])];
        if (this.state.startDate) d.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate)   d.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedUser    !== 'all') d.push(['user_id', '=', parseInt(this.state.selectedUser)]);
        if (this.state.selectedSession !== 'all') d.push(['line_ids.session_id', '=', parseInt(this.state.selectedSession)]);
        return d;
    }

    _mealBaseDomain(extra) {
        const d = [...(extra || [])];
        if (this.state.startDate) d.push(['create_date', '>=', this.state.startDate]);
        if (this.state.endDate)   d.push(['create_date', '<=', this.state.endDate]);
        if (this.state.selectedUser    !== 'all') d.push(['user_id',    '=', parseInt(this.state.selectedUser)]);
        if (this.state.selectedSession !== 'all') d.push(['session_id', '=', parseInt(this.state.selectedSession)]);
        return d;
    }

    openTotalSessions() {
        this.action.doAction({ type:"ir.actions.act_window", name:"All Sessions",
            res_model:"dsl.sl.dining.session", domain: this._sessionBaseDomain(),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openActiveSessions() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Active Sessions",
            res_model:"dsl.sl.dining.session", domain: this._sessionBaseDomain([['state','=','active']]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openPendingSessions() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Pending Sessions",
            res_model:"dsl.sl.dining.session",
            domain: this._sessionBaseDomain([['state','in',['draft','submit','recommend','approve']]]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openAllocatedCapacity() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Registered (Allocated)",
            res_model:"dsl.sl.dining.registration",
            domain: this._regBaseDomain([['state','=','register']]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openAvailableCapacity() {
        this.action.doAction({ type:"ir.actions.act_window", name:"New Registration",
            res_model:"dsl.sl.dining.registration",
            views:[[false,"form"]], target:"current" });
    }
    openTotalRegistrations() {
        this.action.doAction({ type:"ir.actions.act_window", name:"All Registrations",
            res_model:"dsl.sl.dining.registration", domain: this._regBaseDomain(),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openActiveRegistrations() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Active Registrations",
            res_model:"dsl.sl.dining.registration",
            domain: this._regBaseDomain([['state','=','register']]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openPendingRegistrations() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Pending Registrations",
            res_model:"dsl.sl.dining.registration",
            domain: this._regBaseDomain([['state','in',['draft','submit','recommend','approve']]]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openCancelRequest() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Cancellation Requests",
            res_model:"dsl.sl.dining.registration",
            domain: this._regBaseDomain([['state','=','cancel_request']]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openMealOff() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Meal Off Requests",
            res_model:"dsl.sl.dining.meal.off",
            domain: this._mealBaseDomain([['state','in',['draft','submit']]]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openGuestMeal() {
        this.action.doAction({ type:"ir.actions.act_window", name:"Guest Meal Requests",
            res_model:"dsl.sl.dining.guest.meal",
            domain: this._mealBaseDomain([['state','in',['draft','submit']]]),
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openTodayDiningOrder() {
        const today = new Date().toISOString().slice(0,10);
        this.action.doAction({ type:"ir.actions.act_window", name:"Today's Dining Orders",
            res_model:"dsl.sl.dining.order",
            domain:[['date','>=',today+' 00:00:00'],['date','<=',today+' 23:59:59']],
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openTodayPurchaseOrder() {
        const today = new Date().toISOString().slice(0,10);
        this.action.doAction({ type:"ir.actions.act_window", name:"Today's Purchase Orders",
            res_model:"purchase.order",
            domain:[['date_order','>=',today+' 00:00:00'],['date_order','<=',today+' 23:59:59']],
            views:[[false,"list"],[false,"form"]], target:"current" });
    }
    openTodayKitchenOrder() {
        const today = new Date().toISOString().slice(0,10);
        this.action.doAction({ type:"ir.actions.act_window", name:"Today's Kitchen Orders",
            res_model:"mrp.production",
            domain:[['date_start','>=',today+' 00:00:00'],['date_start','<=',today+' 23:59:59'],['is_dining','=',true]],
            views:[[false,"list"],[false,"form"]], target:"current" });
    }

    get allocatedPct() {
        if (!this.state.totalCapacity) return 0;
        return Math.min(Math.round(this.state.allocatedCapacity / this.state.totalCapacity * 100), 100);
    }
}

DiningDashboard.template = "dsl_sl_dining_dashboard.Dashboard";
registry.category("actions").add("dsl_sl_dining_dashboard.dashboard_action", DiningDashboard);