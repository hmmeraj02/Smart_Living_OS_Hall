/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, useEffect, useRef, onWillUnmount } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

export class SupplyChainDashboard extends Component {
    static template = "dsl_sl_supply_chain_dashboard.MainDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        // Fixed 4 rows per page pagination as requested
        this.PAGE_SIZE = 4;

        this.state = useState({
            isLoading: true,
            isMobileMenuOpen: false,
            activeTab: "overview", // 'overview' | 'stock' | 'requisitions' | 'dispatches' | 'custody' | 'assets'
            selectedHall: "all",
            selectedStore: "all",
            selectedPeriod: "this_month",
            searchQueries: {
                stock: "",
                requisitions: "",
                dispatches: "",
                custody: "",
                assets: "",
            },
            statusFilters: {
                stock: "all",
                requisitions: "all",
                dispatches: "all",
                custody: "all",
                assets: "all",
            },
            tablePages: {
                overview_pending: 1,
                stock: 1,
                requisitions: 1,
                dispatches: 1,
                custody: 1,
                assets: 1,
            },

            // Modals State
            showRequisitionModal: false,
            showDispatchModal: false,
            showCustodyModal: false,
            showAssetModal: false,
            showProcurementModal: false,

            // Active modal payload
            modalForm: {
                hall_id: "",
                room_id: "",
                product_id: "",
                product_name: "",
                vendor_id: "",
                quantity: 1,
                urgency: "normal",
                note: "",
                requisition_id: false,
                requisition_code: "",
                driver_info: "",
                challan_no: "",
                dispatched_qty: 1,
                receiver_name: "",
                receiver_id_card: "",
                receiver_designation: "Hall Supervisor",
                receiver_phone: "",
                received_qty: 1,
                goods_condition: "intact",
                verification_method: "signature",
                asset_tag: "",
                student_id: "",
            },

            // Aggregated Data Bundles
            halls: [],
            stores: [],
            products: [],
            rooms: [],
            vendors: [],
            kpis: {
                total_demand_qty: 0,
                total_demand_value: 0,
                central_on_hand_qty: 0,
                central_on_hand_value: 0,
                in_transit_qty: 0,
                in_transit_count: 0,
                pending_fulfillments_qty: 0,
                fulfillment_efficiency: 100,
                critical_stockouts_count: 0,
                total_custody_receipts: 0,
                active_room_assets_count: 0,
                currency_symbol: "৳",
            },
            charts: {
                supply_demand: { labels: [], demand: [], stock: [] },
                location_distribution: { labels: [], data: [] },
                pipeline_status: { labels: [], data: [] },
            },
            stock_matrix: [],
            requisition_pipeline: [],
            dispatch_tracking: [],
            custody_ledger: [],
            room_assets: [],
            filter_metadata: {},
        });

        this.chartInstances = {};
        this.renderChartsTimeout = null;

        onWillStart(async () => {
            await Promise.all([
                loadBundle("web.chartjs_lib"),
                this.fetchData(),
            ]);
        });

        useEffect(
            () => {
                if (this.state.activeTab === "overview" && !this.state.isLoading) {
                    if (this.renderChartsTimeout) clearTimeout(this.renderChartsTimeout);
                    this.renderChartsTimeout = setTimeout(() => {
                        this.renderOverviewCharts();
                    }, 50);
                }
            },
            () => [this.state.activeTab, this.state.isLoading, this.state.charts]
        );

        onWillUnmount(() => {
            if (this.renderChartsTimeout) clearTimeout(this.renderChartsTimeout);
            this.destroyCharts();
        });
    }

    // ── RPC Data Fetching ───────────────────────────────────────────────────

    async fetchData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "get_supply_chain_dashboard_data",
                [],
                {
                    hall_id: this.state.selectedHall,
                    store_id: this.state.selectedStore,
                    period: this.state.selectedPeriod,
                }
            );

            this.state.halls = data.halls || [];
            this.state.stores = data.stores || [];
            this.state.products = data.products || [];
            this.state.rooms = data.rooms || [];
            this.state.vendors = data.vendors || [];
            this.state.kpis = data.kpis || this.state.kpis;
            this.state.charts = data.charts || this.state.charts;
            this.state.stock_matrix = data.stock_matrix || [];
            this.state.requisition_pipeline = data.requisition_pipeline || [];
            this.state.dispatch_tracking = data.dispatch_tracking || [];
            this.state.custody_ledger = data.custody_ledger || [];
            this.state.room_assets = data.room_assets || [];
            this.state.filter_metadata = data.filter_metadata || {};

            // Default modal hall if not set
            if (this.state.halls.length && !this.state.modalForm.hall_id) {
                this.state.modalForm.hall_id = this.state.halls[0].id;
            }
            if (this.state.products.length && !this.state.modalForm.product_id) {
                this.state.modalForm.product_id = this.state.products[0].id;
            }
            if (this.state.vendors.length && !this.state.modalForm.vendor_id) {
                this.state.modalForm.vendor_id = this.state.vendors[0].id;
            }
        } catch (err) {
            console.error("Failed to fetch supply chain dashboard data:", err);
            this.notification.add("Could not load supply chain metrics.", { type: "danger" });
        } finally {
            this.state.isLoading = false;
        }
    }

    // ── Filter Triggers ─────────────────────────────────────────────────────

    async onFilterChange() {
        this.resetAllPages();
        await this.fetchData();
    }

    setTab(tabName) {
        this.state.activeTab = tabName;
        this.state.isMobileMenuOpen = false;
    }

    toggleMobileMenu() {
        this.state.isMobileMenuOpen = !this.state.isMobileMenuOpen;
    }

    closeMobileMenu() {
        this.state.isMobileMenuOpen = false;
    }

    getActiveTabTitle() {
        const titles = {
            overview: "Cockpit Overview",
            stock: "Store Inventory Matrix",
            requisitions: "Hall Requisitions",
            dispatches: "Dispatch & Transit",
            custody: "Custody Handover",
            assets: "Room Asset Registry",
        };
        return titles[this.state.activeTab] || "Supply Chain Hub";
    }

    onSearchInput(key, ev) {
        this.state.searchQueries[key] = ev.target.value;
        this.setPage(key, 1);
    }

    onStatusFilterChange(key, ev) {
        this.state.statusFilters[key] = ev.target.value;
        this.setPage(key, 1);
    }

    // ── Strict 4-Rows Pagination Engine ──────────────────────────────────────

    getPage(tableKey) {
        return (this.state.tablePages && this.state.tablePages[tableKey]) || 1;
    }

    setPage(tableKey, pageNum) {
        if (!this.state.tablePages) this.state.tablePages = {};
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
            this.state.tablePages[tableKey] = cur;
        }
        if (cur < 1) {
            cur = 1;
            this.state.tablePages[tableKey] = 1;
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
        const pages = [];
        let start = Math.max(1, current - 2);
        let end = Math.min(total, current + 2);
        if (start > 1) {
            pages.push(1);
            if (start > 2) pages.push("...");
        }
        for (let i = start; i <= end; i++) {
            pages.push(i);
        }
        if (end < total) {
            if (end < total - 1) pages.push("...");
            pages.push(total);
        }
        return pages;
    }

    resetAllPages() {
        this.state.tablePages = {
            overview_pending: 1,
            stock: 1,
            requisitions: 1,
            dispatches: 1,
            custody: 1,
            assets: 1,
        };
    }

    // ── Table Filters Helper Methods ────────────────────────────────────────

    getFilteredStock() {
        const q = (this.state.searchQueries.stock || "").toLowerCase().trim();
        const st = this.state.statusFilters.stock;
        let list = this.state.stock_matrix || [];

        if (q) {
            list = list.filter(s =>
                (s.product_name && s.product_name.toLowerCase().includes(q)) ||
                (s.sku && s.sku.toLowerCase().includes(q)) ||
                (s.category && s.category.toLowerCase().includes(q)) ||
                (s.location_name && s.location_name.toLowerCase().includes(q))
            );
        }
        if (st && st !== "all") {
            list = list.filter(s => s.reorder_status === st);
        }
        return list;
    }

    getFilteredRequisitions() {
        const q = (this.state.searchQueries.requisitions || "").toLowerCase().trim();
        const st = this.state.statusFilters.requisitions;
        let list = this.state.requisition_pipeline || [];

        if (q) {
            list = list.filter(r =>
                (r.code && r.code.toLowerCase().includes(q)) ||
                (r.name && r.name.toLowerCase().includes(q)) ||
                (r.hall_name && r.hall_name.toLowerCase().includes(q)) ||
                (r.room_name && r.room_name.toLowerCase().includes(q)) ||
                (r.products_summary && r.products_summary.toLowerCase().includes(q))
            );
        }
        if (st && st !== "all") {
            list = list.filter(r => r.supply_status === st);
        }
        return list;
    }

    getFilteredDispatches() {
        const q = (this.state.searchQueries.dispatches || "").toLowerCase().trim();
        const st = this.state.statusFilters.dispatches;
        let list = this.state.dispatch_tracking || [];

        if (q) {
            list = list.filter(d =>
                (d.challan_no && d.challan_no.toLowerCase().includes(q)) ||
                (d.requisition_code && d.requisition_code.toLowerCase().includes(q)) ||
                (d.hall_name && d.hall_name.toLowerCase().includes(q)) ||
                (d.driver_info && d.driver_info.toLowerCase().includes(q))
            );
        }
        if (st && st !== "all") {
            list = list.filter(d => d.status === st);
        }
        return list;
    }

    getFilteredCustody() {
        const q = (this.state.searchQueries.custody || "").toLowerCase().trim();
        const st = this.state.statusFilters.custody;
        let list = this.state.custody_ledger || [];

        if (q) {
            list = list.filter(c =>
                (c.name && c.name.toLowerCase().includes(q)) ||
                (c.receiver_name && c.receiver_name.toLowerCase().includes(q)) ||
                (c.receiver_id_card && c.receiver_id_card.toLowerCase().includes(q)) ||
                (c.hall_name && c.hall_name.toLowerCase().includes(q)) ||
                (c.requisition_code && c.requisition_code.toLowerCase().includes(q))
            );
        }
        if (st && st !== "all") {
            list = list.filter(c => c.goods_condition === st);
        }
        return list;
    }

    getFilteredAssets() {
        const q = (this.state.searchQueries.assets || "").toLowerCase().trim();
        const st = this.state.statusFilters.assets;
        let list = this.state.room_assets || [];

        if (q) {
            list = list.filter(a =>
                (a.name && a.name.toLowerCase().includes(q)) ||
                (a.room_name && a.room_name.toLowerCase().includes(q)) ||
                (a.product_name && a.product_name.toLowerCase().includes(q)) ||
                (a.student_name && a.student_name.toLowerCase().includes(q)) ||
                (a.hall_name && a.hall_name.toLowerCase().includes(q))
            );
        }
        if (st && st !== "all") {
            list = list.filter(a => a.status === st);
        }
        return list;
    }

    getAvailableRooms() {
        const selectedHall = this.state.modalForm.hall_id;
        if (!selectedHall) return this.state.rooms || [];
        return (this.state.rooms || []).filter(r => String(r.hall_id) === String(selectedHall));
    }

    // ── Chart.js Visualizations ─────────────────────────────────────────────

    destroyCharts() {
        Object.keys(this.chartInstances).forEach(key => {
            if (this.chartInstances[key]) {
                try {
                    this.chartInstances[key].destroy();
                } catch (e) {
                    console.warn("Chart destroy warning:", e);
                }
                this.chartInstances[key] = null;
            }
        });
    }

    renderOverviewCharts() {
        this.destroyCharts();
        const ChartLib = window.Chart;
        if (!ChartLib) return;

        // Chart 1: Supply vs Demand by Category
        const elSupplyDemand = document.getElementById("chart_supply_demand");
        if (elSupplyDemand && this.state.charts.supply_demand) {
            const sdData = this.state.charts.supply_demand;
            this.chartInstances.supply_demand = new ChartLib(elSupplyDemand.getContext("2d"), {
                type: "bar",
                data: {
                    labels: sdData.labels || ["Furniture", "Electrical", "Plumbing", "Sanitation", "General"],
                    datasets: [
                        {
                            label: "Hall Demand (Qty)",
                            data: sdData.demand || [0, 0, 0, 0, 0],
                            backgroundColor: "rgba(244, 63, 94, 0.8)",
                            borderRadius: 6,
                        },
                        {
                            label: "Central Stock Available",
                            data: sdData.stock || [0, 0, 0, 0, 0],
                            backgroundColor: "rgba(16, 185, 129, 0.8)",
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11, weight: "600" } } },
                        tooltip: {
                            callbacks: {
                                label: (c) => ` ${c.dataset.label}: ${c.raw} units`,
                            },
                        },
                    },
                    scales: {
                        y: { beginAtZero: true, grid: { color: "rgba(226, 232, 240, 0.6)" } },
                        x: { grid: { display: false } },
                    },
                },
            });
        }

        // Chart 2: Multi-Location Stock Distribution
        const elLocation = document.getElementById("chart_location_dist");
        if (elLocation && this.state.charts.location_distribution) {
            const locData = this.state.charts.location_distribution;
            this.chartInstances.location_dist = new ChartLib(elLocation.getContext("2d"), {
                type: "doughnut",
                data: {
                    labels: locData.labels || ["Central Store", "Hall Stores", "In-Transit"],
                    datasets: [{
                        data: locData.data || [70, 20, 10],
                        backgroundColor: ["#2563eb", "#06b6d4", "#f59e0b", "#8b5cf6", "#10b981"],
                        borderWidth: 2,
                        hoverOffset: 4,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } },
                    },
                    cutout: "68%",
                },
            });
        }

        // Chart 3: Requisition Pipeline Stage Breakdown
        const elPipeline = document.getElementById("chart_pipeline_status");
        if (elPipeline && this.state.charts.pipeline_status) {
            const pipeData = this.state.charts.pipeline_status;
            this.chartInstances.pipeline_status = new ChartLib(elPipeline.getContext("2d"), {
                type: "doughnut",
                data: {
                    labels: pipeData.labels || ["Demand Raised", "In-Transit", "Handed Over", "Partial"],
                    datasets: [{
                        data: pipeData.data || [1, 1, 1, 0],
                        backgroundColor: ["#f59e0b", "#3b82f6", "#10b981", "#ec4899"],
                        borderWidth: 2,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } },
                    },
                    cutout: "68%",
                },
            });
        }
    }

    // ── Fast Action Modals Triggers & Submissions ───────────────────────────

    openRequisitionModal() {
        this.state.modalForm.hall_id = this.state.halls.length ? this.state.halls[0].id : "";
        this.state.modalForm.room_id = "";
        this.state.modalForm.product_id = this.state.products.length ? this.state.products[0].id : "";
        this.state.modalForm.quantity = 1;
        this.state.modalForm.urgency = "normal";
        this.state.modalForm.note = "";
        this.state.showRequisitionModal = true;
    }

    closeRequisitionModal() {
        this.state.showRequisitionModal = false;
    }

    async submitQuickRequisition() {
        if (!this.state.modalForm.hall_id || !this.state.modalForm.product_id) {
            this.notification.add("Please select a Hall and an Item.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_create_quick_requisition",
                [],
                {
                    hall_id: this.state.modalForm.hall_id,
                    room_id: this.state.modalForm.room_id,
                    product_id: this.state.modalForm.product_id,
                    quantity: this.state.modalForm.quantity,
                    urgency: this.state.modalForm.urgency,
                    note: this.state.modalForm.note,
                }
            );
            this.notification.add(res.message || "Requisition created.", { type: "success" });
            this.closeRequisitionModal();
            await this.fetchData();
        } catch (err) {
            console.error("Error creating requisition:", err);
            this.notification.add("Failed to create requisition.", { type: "danger" });
        }
    }

    openDispatchModal(req) {
        this.state.modalForm.requisition_id = req.id;
        this.state.modalForm.requisition_code = req.code;
        this.state.modalForm.dispatched_qty = req.total_pending || req.total_requested;
        this.state.modalForm.driver_info = "Logistics Van #01 (Campus Delivery)";
        this.state.modalForm.challan_no = `CHL-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${req.id}`;
        this.state.showDispatchModal = true;
    }

    closeDispatchModal() {
        this.state.showDispatchModal = false;
    }

    async submitQuickDispatch() {
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_quick_dispatch",
                [],
                {
                    requisition_id: this.state.modalForm.requisition_id,
                    dispatched_qty: this.state.modalForm.dispatched_qty,
                    driver_info: this.state.modalForm.driver_info,
                    challan_no: this.state.modalForm.challan_no,
                }
            );
            this.notification.add(res.message || "Outbound Dispatch recorded.", { type: "success" });
            this.closeDispatchModal();
            await this.fetchData();
        } catch (err) {
            console.error("Error creating dispatch:", err);
            this.notification.add("Failed to record dispatch.", { type: "danger" });
        }
    }

    openCustodyModal(req) {
        this.state.modalForm.requisition_id = req ? req.id : false;
        this.state.modalForm.requisition_code = req ? req.code : "Direct Transfer";
        this.state.modalForm.received_qty = req ? (req.total_dispatched || req.total_requested) : 1;
        this.state.modalForm.receiver_name = "";
        this.state.modalForm.receiver_id_card = "";
        this.state.modalForm.receiver_designation = "Hall Supervisor";
        this.state.modalForm.receiver_phone = "";
        this.state.modalForm.goods_condition = "intact";
        this.state.modalForm.verification_method = "signature";
        this.state.showCustodyModal = true;
    }

    closeCustodyModal() {
        this.state.showCustodyModal = false;
    }

    async submitCustodyReceipt() {
        if (!this.state.modalForm.receiver_name.trim() || !this.state.modalForm.receiver_id_card.trim()) {
            this.notification.add("Recipient Full Name and Staff/Student ID Card are mandatory for custody sign-off.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_quick_confirm_receipt",
                [],
                {
                    requisition_id: this.state.modalForm.requisition_id,
                    receiver_name: this.state.modalForm.receiver_name,
                    receiver_id_card: this.state.modalForm.receiver_id_card,
                    receiver_designation: this.state.modalForm.receiver_designation,
                    receiver_phone: this.state.modalForm.receiver_phone,
                    received_qty: this.state.modalForm.received_qty,
                    goods_condition: this.state.modalForm.goods_condition,
                    verification_method: this.state.modalForm.verification_method,
                }
            );
            this.notification.add(res.message || "Custody Handover confirmed.", { type: "success" });
            this.closeCustodyModal();
            await this.fetchData();
        } catch (err) {
            console.error("Error recording receipt:", err);
            this.notification.add("Failed to confirm custody receipt.", { type: "danger" });
        }
    }

    openAssetModal(custodyItem) {
        this.state.modalForm.hall_id = custodyItem ? custodyItem.hall_id : (this.state.halls.length ? this.state.halls[0].id : "");
        this.state.modalForm.room_id = "";
        this.state.modalForm.product_id = this.state.products.length ? this.state.products[0].id : "";
        this.state.modalForm.quantity = 1;
        this.state.modalForm.asset_tag = "";
        this.state.showAssetModal = true;
    }

    closeAssetModal() {
        this.state.showAssetModal = false;
    }

    async submitAssetAllocation() {
        if (!this.state.modalForm.hall_id || !this.state.modalForm.room_id || !this.state.modalForm.product_id) {
            this.notification.add("Please select Hall, Room, and Item.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_quick_allocate_asset",
                [],
                {
                    hall_id: this.state.modalForm.hall_id,
                    room_id: this.state.modalForm.room_id,
                    product_id: this.state.modalForm.product_id,
                    quantity: this.state.modalForm.quantity,
                    asset_tag: this.state.modalForm.asset_tag,
                }
            );
            this.notification.add(res.message || "Room asset deployed.", { type: "success" });
            this.closeAssetModal();
            await this.fetchData();
        } catch (err) {
            console.error("Error deploying asset:", err);
            this.notification.add("Failed to deploy asset.", { type: "danger" });
        }
    }

    async retireAsset(asset) {
        if (!confirm(`Are you sure you want to mark ${asset.name} as Damaged / Scrap?`)) return;
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_quick_retire_asset",
                [],
                { asset_id: asset.id, reason: "Damaged during hall usage" }
            );
            this.notification.add(res.message || "Asset marked as scrap.", { type: "info" });
            await this.fetchData();
        } catch (err) {
            console.error("Error retiring asset:", err);
            this.notification.add("Failed to retire asset.", { type: "danger" });
        }
    }

    openProcurementModal(itemOrReq) {
        if (itemOrReq.product_id) {
            // Opened from Store Inventory Matrix
            this.state.modalForm.product_id = itemOrReq.product_id;
            this.state.modalForm.product_name = itemOrReq.product_name || "Material";
            this.state.modalForm.quantity = itemOrReq.recommended_reorder_qty || 20;
            this.state.modalForm.note = `Restocking RFQ for ${itemOrReq.product_name}. Current On-Hand: ${itemOrReq.qty_on_hand}, Demanded: ${itemOrReq.demand_qty}`;
        } else {
            // Opened from Requisition Pipeline shortfall
            this.state.modalForm.requisition_id = itemOrReq.id;
            this.state.modalForm.requisition_code = itemOrReq.code;
            this.state.modalForm.product_id = this.state.products.length ? this.state.products[0].id : "";
            this.state.modalForm.product_name = itemOrReq.products_summary || "Requisition Items";
            this.state.modalForm.quantity = itemOrReq.total_pending || itemOrReq.total_requested;
            this.state.modalForm.note = `Replenishment for ${itemOrReq.code} (${itemOrReq.hall_name} - ${itemOrReq.room_name})`;
        }
        this.state.modalForm.vendor_id = this.state.vendors.length ? this.state.vendors[0].id : "";
        this.state.showProcurementModal = true;
    }

    closeProcurementModal() {
        this.state.showProcurementModal = false;
    }

    async submitProcurement() {
        if (!this.state.modalForm.product_id || this.state.modalForm.quantity <= 0) {
            this.notification.add("Please choose an item and positive quantity.", { type: "warning" });
            return;
        }
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_trigger_procurement",
                [],
                {
                    product_id: this.state.modalForm.product_id,
                    quantity: this.state.modalForm.quantity,
                    vendor_id: this.state.modalForm.vendor_id,
                    notes: this.state.modalForm.note,
                }
            );
            this.notification.add(res.message || "Draft Purchase Order created.", { type: "success" });
            this.closeProcurementModal();
            await this.fetchData();
        } catch (err) {
            console.error("Procurement error:", err);
            this.notification.add("Failed to create replenishment PO.", { type: "danger" });
        }
    }

    async printCustodyGRN(custodyId) {
        try {
            this.notification.add("Generating signed GRN Custody Handover Document...", { type: "info" });
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_print_custody_grn_pdf",
                [],
                { custody_id: custodyId }
            );
            if (!res || !res.file_content) {
                this.notification.add("Failed to generate GRN PDF.", { type: "danger" });
                return;
            }
            const byteCharacters = atob(res.file_content);
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }
            const byteArray = new Uint8Array(byteNumbers);
            const blob = new Blob([byteArray], { type: "application/pdf" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = res.file_name || `Handover_GRN_${custodyId}.pdf`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            this.notification.add("Handover GRN downloaded successfully.", { type: "success" });
        } catch (err) {
            console.error("Print GRN Error:", err);
            this.notification.add("Could not generate Handover GRN PDF.", { type: "danger" });
        }
    }

    async returnAssetToStore(asset) {
        const reason = prompt(`Enter reason for returning ${asset.name} to Central Store for repair:`, "Damaged / Maintenance Required");
        if (!reason) return;
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_return_asset_to_store",
                [],
                { asset_id: asset.id, return_reason: reason }
            );
            this.notification.add(res.message || "Asset marked for repair/return.", { type: "info" });
            await this.fetchData();
        } catch (err) {
            console.error("Return Asset error:", err);
            this.notification.add("Failed to record return to store.", { type: "danger" });
        }
    }

    async generateBatchGatePass() {
        const pendingReqs = (this.state.requisition_pipeline || []).filter(r => r.supply_status === 'demand');
        if (!pendingReqs.length) {
            this.notification.add("No open requisitions available to consolidate into a Gate Pass.", { type: "warning" });
            return;
        }
        const driver = prompt("Enter Driver Name & Delivery Van details for consolidated gate pass:", "Campus Logistics Van #01 (Kawsar Ahmed)");
        if (!driver) return;
        try {
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_generate_batch_gate_pass",
                [],
                {
                    requisition_ids: pendingReqs.map(r => r.id),
                    driver_info: driver,
                }
            );
            this.notification.add(res.message || "Consolidated Gate Pass generated.", { type: "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Batch Gate Pass error:", err);
            this.notification.add("Failed to generate batch gate pass.", { type: "danger" });
        }
    }

    async seedSampleData() {
        try {
            this.state.isLoading = true;
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_seed_sample_supply_chain_data",
                []
            );
            this.notification.add(res.message || "Sample supply chain data populated.", { type: "success" });
            await this.fetchData();
        } catch (err) {
            console.error("Error seeding sample data:", err);
            this.notification.add("Failed to seed sample data.", { type: "danger" });
        } finally {
            this.state.isLoading = false;
        }
    }

    // ── Export Services: XLSX & PDF ──────────────────────────────────────────

    async exportXLSX() {
        try {
            this.notification.add("Generating Supply Chain Excel workbook...", { type: "info" });
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_export_supply_chain_xlsx",
                [],
                {
                    hall_id: this.state.selectedHall,
                    store_id: this.state.selectedStore,
                    period: this.state.selectedPeriod,
                }
            );
            if (!res || !res.file_content) {
                this.notification.add("No data available to export.", { type: "warning" });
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
            a.download = res.file_name || `Supply_Chain_Operations_${new Date().toISOString().slice(0, 10)}.xlsx`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            this.notification.add("Supply Chain Matrix exported to XLSX.", { type: "success" });
        } catch (err) {
            console.error("XLSX Export Error:", err);
            this.notification.add("Failed to generate Excel report.", { type: "danger" });
        }
    }

    async exportPDF() {
        try {
            this.notification.add("Generating Executive Supply Chain PDF Brief...", { type: "info" });
            const res = await this.orm.call(
                "dsl.sl.supply.chain.dashboard",
                "action_export_supply_chain_pdf",
                [],
                {
                    hall_id: this.state.selectedHall,
                    store_id: this.state.selectedStore,
                    period: this.state.selectedPeriod,
                }
            );
            if (!res || !res.file_content) {
                this.notification.add("Could not generate PDF brief.", { type: "warning" });
                return;
            }

            const byteCharacters = atob(res.file_content);
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }
            const byteArray = new Uint8Array(byteNumbers);
            const blob = new Blob([byteArray], { type: "application/pdf" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = res.file_name || `Supply_Chain_Brief_${new Date().toISOString().slice(0, 10)}.pdf`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            this.notification.add("Executive PDF brief downloaded.", { type: "success" });
        } catch (err) {
            console.error("PDF Export Error:", err);
            this.notification.add("Failed to generate PDF.", { type: "danger" });
        }
    }

    // ── Navigation Link Openers ─────────────────────────────────────────────

    openRequisitionRecord(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dsl.sl.core.requisition",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openCustodyRecord(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dsl.sl.supply.chain.custody",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("dsl_sl_supply_chain_dashboard.main_action", SupplyChainDashboard);
