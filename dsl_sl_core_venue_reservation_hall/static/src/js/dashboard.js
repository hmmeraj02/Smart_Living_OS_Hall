/** @odoo-module **/

import { SlDashboard } from "@dsl_sl_dashboard/js/dashboard";
import { patch } from "@web/core/utils/patch";
import { useState } from "@odoo/owl";

/**
 * Patch SlDashboard to add Hall Venue Booking data fetched via
 * dsl.sl.core.venue.get_hall_venue_dashboard_data() API method.
 */
patch(SlDashboard.prototype, {
    setup() {
        super.setup(...arguments);
        this.hallVenueState = useState({
            pendingVerify:  [],
            pendingApprove: [],
            allocated:      [],
            loading:        false,
        });
    },

    async fetchData() {
        await super.fetchData(...arguments);
        await this._fetchHallVenueData();
    },

    async _fetchHallVenueData() {
        this.hallVenueState.loading = true;
        try {
            const data = await this.orm.call(
                "dsl.sl.core.venue",
                "get_hall_venue_dashboard_data",
                [],
                {}
            );
            this.hallVenueState.pendingVerify  = data.pending_verify  || [];
            this.hallVenueState.pendingApprove = data.pending_approve || [];
            this.hallVenueState.allocated      = data.allocated       || [];
        } catch (e) {
            console.warn("[HallVenueDashboard] fetch error:", e);
        } finally {
            this.hallVenueState.loading = false;
        }
    },

    /** Open a Hall venue record in the backend */
    openHallVenueRecord(ev) {
        const id = parseInt(ev.currentTarget.dataset.id);
        if (!id) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.venue",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    },
});
