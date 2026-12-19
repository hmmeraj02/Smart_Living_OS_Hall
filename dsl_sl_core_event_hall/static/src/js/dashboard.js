/** @odoo-module **/

/**
 * Extend SlDashboard (dsl_sl_dashboard) to add Hall Events data
 * to the backend dashboard — filtered by sl_type_id search_code='SH'.
 *
 * Patches SlDashboard prototype to add shEvents state,
 * fetch upcoming SH events, and provide navigation handlers.
 */

import { SlDashboard } from "@dsl_sl_dashboard/js/dashboard";
import { patch } from "@web/core/utils/patch";

patch(SlDashboard.prototype, {

    // ── Extend setup() to initialise shEvents state ─────────────
    setup() {
        super.setup(...arguments);
        this.state.shEvents = [];
    },

    // ── Extend fetchData() to also load SH events ───────────────
    async fetchData() {
        await super.fetchData(...arguments);
        await this._fetchShEvents();
    },

    // ── Fetch upcoming Hall events (sl_type_id.search_code = SH) ─
    async _fetchShEvents() {
        try {
            const today = new Date().toISOString().slice(0, 10) + ' 00:00:00';
            const events = await this.orm.searchRead(
                "event.event",
                [
                    ["sl_type_id.search_code", "=", "SH"],
                    ["date_end", ">=", today],
                ],
                ["id", "name", "date_begin", "date_end", "sl_venue_id",
                 "seats_reserved", "seats_max", "stage_id"],
                { limit: 6, order: "date_begin asc" }
            );
            this.state.shEvents = events;
        } catch (e) {
            console.warn("[dsl_sl_core_event_hall] Could not fetch Hall events:", e);
            this.state.shEvents = [];
        }
    },

    // ── Open Hall Events list view ───────────────────────────────
    openShEvents() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Hall Events",
            res_model: "event.event",
            domain: [["sl_type_id.search_code", "=", "SH"]],
            views: [[false, "kanban"], [false, "list"], [false, "form"]],
            target: "current",
            context: { default_sl_type_search_code: "SH" },
        });
    },

    // ── Open single Hall Event form ──────────────────────────────
    openShEvent(ev) {
        const eventId = parseInt(ev.currentTarget.dataset.id);
        if (eventId) {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "event.event",
                res_id: eventId,
                views: [[false, "form"]],
                target: "current",
                context: { default_sl_type_search_code: "SH" },
            });
        }
    },
});
