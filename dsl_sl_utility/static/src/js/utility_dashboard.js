/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, useEffect, useRef, onWillUnmount } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

export class UtilityDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = useState({
            isLoading: false,
            showLevelDetails: true,
            isAccountant: true,
            isHallManager: false,
            pendingFeedbackBills: [],
            // Modal state for Hall Feedback & Action Plan
            showFeedbackModal: false,
            activeFeedbackBill: null,
            feedbackModalReason: "",
            feedbackModalActionPlan: "",
            feedbackModalError: null,
            isSubmittingFeedback: false,
            selectedBuilding: "all",
            selectedYear: new Date().getFullYear(),
            availableYears: [new Date().getFullYear()],
            buildings: [],
            compareBillA: null,
            compareBillB: null,
            comparisonOptions: [],
            kpi: {
                total_spend: 0.0,
                paid_spend: 0.0,
                paid_count: 0,
                monthly_avg: 0.0,
                total_savings: 0.0,
                avg_saving_pct: 0.0,
                bill_count: 0,
                bonus_qualified_count: 0,
                total_bonus_benefit: 0.0,
                latest_bill: null,
            },
            charts: {
                month_labels: [],
                monthly_bills: [],
                monthly_previous: [],
                monthly_savings: [],
                monthly_bonus_flags: [],
                building_labels: [],
                building_amounts: [],
                bonus_counts: [0, 0, 0],
            },
            comparison: null,
            recentBills: [],
            champions: [],
        });

        this.trendChartRef = useRef("trendChart");
        this.buildingChartRef = useRef("buildingChart");
        this.bonusChartRef = useRef("bonusChart");

        this.trendChartInstance = null;
        this.buildingChartInstance = null;
        this.bonusChartInstance = null;

        onWillStart(async () => {
            await Promise.all([
                this.fetchData(),
                loadBundle("web.chartjs_lib"),
            ]);
        });

        useEffect(() => {
            this.renderCharts();
        });

        onWillUnmount(() => {
            this.destroyCharts();
        });
    }

    async fetchData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call("dsl.sl.utility.bill", "get_utility_dashboard_data", [], {
                building_id: this.state.selectedBuilding !== "all" ? parseInt(this.state.selectedBuilding) : false,
                year: this.state.selectedYear === "all" ? "all" : parseInt(this.state.selectedYear),
                compare_bill_id_a: this.state.compareBillA ? parseInt(this.state.compareBillA) : false,
                compare_bill_id_b: this.state.compareBillB ? parseInt(this.state.compareBillB) : false,
            });

            this.state.isAccountant = data.is_accountant !== false;
            this.state.isHallManager = Boolean(data.is_hall_manager);
            this.state.pendingFeedbackBills = data.pending_feedback_bills || [];
            this.state.buildings = data.buildings || [];
            this.state.availableYears = data.available_years || [new Date().getFullYear()];
            this.state.selectedYear = data.selected_year;
            if (data.selected_building_id) {
                this.state.selectedBuilding = data.selected_building_id.toString();
            }
            this.state.kpi = data.kpi || {};
            this.state.charts = data.charts || {};
            this.state.comparisonOptions = data.comparison_bill_options || [];
            this.state.comparison = data.comparison || null;
            this.state.recentBills = data.recent_bills || [];
            this.state.champions = data.champions || [];

            // Set comparator selections matching backend authorized comparison data
            if (this.state.comparison && data.comparison.bill_a) {
                this.state.compareBillA = data.comparison.bill_a.id;
            }
            if (this.state.comparison && data.comparison.bill_b) {
                this.state.compareBillB = data.comparison.bill_b.id;
            }
        } catch (error) {
            console.error("Error loading utility dashboard data:", error);
        } finally {
            this.state.isLoading = false;
        }
    }

    destroyCharts() {
        if (this.trendChartInstance) {
            this.trendChartInstance.destroy();
            this.trendChartInstance = null;
        }
        if (this.buildingChartInstance) {
            this.buildingChartInstance.destroy();
            this.buildingChartInstance = null;
        }
        if (this.bonusChartInstance) {
            this.bonusChartInstance.destroy();
            this.bonusChartInstance = null;
        }
    }

    renderCharts() {
        if (typeof Chart === "undefined") {
            return;
        }

        // ── 1. Trend Combo Chart (Monthly Spend vs Previous vs Savings) ──
        if (this.trendChartRef.el) {
            if (this.trendChartInstance) {
                this.trendChartInstance.destroy();
            }
            const ctxTrend = this.trendChartRef.el.getContext("2d");
            this.trendChartInstance = new Chart(ctxTrend, {
                type: "bar",
                data: {
                    labels: this.state.charts.month_labels || [],
                    datasets: [
                        {
                            type: "bar",
                            label: "Bill This Month (৳)",
                            data: this.state.charts.monthly_bills || [],
                            backgroundColor: "rgba(99, 102, 241, 0.85)",
                            hoverBackgroundColor: "#4f46e5",
                            borderRadius: 6,
                            order: 2,
                        },
                        {
                            type: "bar",
                            label: "Cost Savings (৳)",
                            data: this.state.charts.monthly_savings || [],
                            backgroundColor: "rgba(16, 185, 129, 0.7)",
                            hoverBackgroundColor: "#059669",
                            borderRadius: 6,
                            order: 3,
                        },
                        {
                            type: "line",
                            label: "Previous Bill / Benchmark (৳)",
                            data: this.state.charts.monthly_previous || [],
                            borderColor: "#f59e0b",
                            borderWidth: 2.5,
                            borderDash: [5, 5],
                            pointBackgroundColor: "#f59e0b",
                            pointRadius: 4,
                            fill: false,
                            tension: 0.3,
                            order: 1,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: {
                        mode: "index",
                        intersect: false,
                    },
                    plugins: {
                        legend: {
                            position: "top",
                            labels: {
                                boxWidth: 14,
                                font: { weight: "bold", size: 12 },
                            },
                        },
                        tooltip: {
                            callbacks: {
                                label: (context) => {
                                    const val = context.parsed.y || 0;
                                    return ` ${context.dataset.label}: ৳ ${val.toLocaleString("en-US", { minimumFractionDigits: 2 })}`;
                                },
                            },
                        },
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: {
                                callback: (value) => `৳ ${Number(value).toLocaleString()}`,
                            },
                            grid: {
                                color: "rgba(226, 232, 240, 0.8)",
                            },
                        },
                        x: {
                            grid: { display: false },
                        },
                    },
                },
            });
        }

        // ── 2. Building Cost Share Chart (Doughnut) ──
        if (this.buildingChartRef.el) {
            if (this.buildingChartInstance) {
                this.buildingChartInstance.destroy();
            }
            const ctxBuilding = this.buildingChartRef.el.getContext("2d");
            const buildingLabels = this.state.charts.building_labels || [];
            const buildingData = this.state.charts.building_amounts || [];
            const hasData = buildingData.some((v) => v > 0);

            this.buildingChartInstance = new Chart(ctxBuilding, {
                type: "doughnut",
                data: {
                    labels: hasData ? buildingLabels : ["No Data"],
                    datasets: [
                        {
                            data: hasData ? buildingData : [1],
                            backgroundColor: hasData
                                ? ["#4f46e5", "#06b6d4", "#10b981", "#f59e0b", "#ec4899", "#8b5cf6"]
                                : ["#e2e8f0"],
                            borderWidth: 2,
                            borderColor: "#ffffff",
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "65%",
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: { boxWidth: 12, font: { size: 11 } },
                        },
                    },
                },
            });
        }

        // ── 3. Bonus Qualification Chart (Pie) ──
        if (this.bonusChartRef.el) {
            if (this.bonusChartInstance) {
                this.bonusChartInstance.destroy();
            }
            const ctxBonus = this.bonusChartRef.el.getContext("2d");
            const counts = this.state.charts.bonus_counts || [0, 0, 0];
            const hasCounts = counts.some((v) => v > 0);

            this.bonusChartInstance = new Chart(ctxBonus, {
                type: "pie",
                data: {
                    labels: ["5% Bonus Qualified (≥20% Saved)", "Standard Usage", "Bill Increased"],
                    datasets: [
                        {
                            data: hasCounts ? counts : [0, 0, 1],
                            backgroundColor: hasCounts
                                ? ["#10b981", "#3b82f6", "#ef4444"]
                                : ["#e2e8f0", "#e2e8f0", "#e2e8f0"],
                            borderWidth: 2,
                            borderColor: "#ffffff",
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: { boxWidth: 12, font: { size: 11 } },
                        },
                    },
                },
            });
        }
    }

    // ── User Event Handlers ──

    async onFilterChange() {
        this.state.compareBillA = null;
        this.state.compareBillB = null;
        await this.fetchData();
        this.renderCharts();
    }

    async onComparisonChange() {
        await this.fetchData();
    }

    async onRefresh() {
        await this.fetchData();
        this.renderCharts();
    }

    toggleLevelDetails() {
        this.state.showLevelDetails = !this.state.showLevelDetails;
    }

    formatNumber(val) {
        if (val === null || val === undefined || isNaN(val)) {
            return "0.00";
        }
        return Number(val).toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    // ── Navigation & Actions ──

    onCreateBill() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Record Monthly Utility Bill",
            res_model: "dsl.sl.utility.bill",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAllBills() {
        let domain = [];
        if (this.state.selectedBuilding !== "all") {
            domain.push(["sl_id", "=", parseInt(this.state.selectedBuilding)]);
        }
        if (this.state.selectedYear && this.state.selectedYear !== "all") {
            domain.push(["year", "=", parseInt(this.state.selectedYear)]);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Monthly Utility Bills",
            res_model: "dsl.sl.utility.bill",
            domain: domain,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            target: "current",
        });
    }

    openBonusBills() {
        let domain = [["is_bonus_eligible", "=", true]];
        if (this.state.selectedBuilding !== "all") {
            domain.push(["sl_id", "=", parseInt(this.state.selectedBuilding)]);
        }
        if (this.state.selectedYear && this.state.selectedYear !== "all") {
            domain.push(["year", "=", parseInt(this.state.selectedYear)]);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Bonus Qualified Monthly Bills (Saving ≥ 20%)",
            res_model: "dsl.sl.utility.bill",
            domain: domain,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            target: "current",
        });
    }

    openLatestBill() {
        if (this.state.kpi.latest_bill && this.state.kpi.latest_bill.id) {
            this.openBillRecord(this.state.kpi.latest_bill.id);
        } else {
            this.openAllBills();
        }
    }

    openBillRecord(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Monthly Utility Bill",
            res_model: "dsl.sl.utility.bill",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFeedbackModal(bill) {
        this.state.activeFeedbackBill = bill;
        this.state.feedbackModalReason = bill.feedback_reason || "";
        this.state.feedbackModalActionPlan = bill.action_plan || "";
        this.state.feedbackModalError = null;
        this.state.isSubmittingFeedback = false;
        this.state.showFeedbackModal = true;
    }

    closeFeedbackModal() {
        this.state.showFeedbackModal = false;
        this.state.activeFeedbackBill = null;
        this.state.feedbackModalError = null;
    }

    isPdfFile(filename) {
        if (!filename) return false;
        return filename.toLowerCase().endsWith(".pdf");
    }

    async submitFeedbackFromModal() {
        if (!this.state.activeFeedbackBill) return;
        const reason = (this.state.feedbackModalReason || "").trim();
        const actionPlan = (this.state.feedbackModalActionPlan || "").trim();

        if (!reason) {
            this.state.feedbackModalError = "Please enter the Reason / Consumption Factors before submitting.";
            return;
        }
        if (!actionPlan) {
            this.state.feedbackModalError = "Please enter the Energy Conservation Action Plan before submitting.";
            return;
        }

        this.state.isSubmittingFeedback = true;
        this.state.feedbackModalError = null;

        try {
            const res = await this.orm.call(
                "dsl.sl.utility.bill",
                "submit_feedback_modal",
                [],
                {
                    bill_id: this.state.activeFeedbackBill.id,
                    reason: reason,
                    action_plan: actionPlan,
                }
            );

            if (res && res.success) {
                if (this.notification) {
                    this.notification.add("Hall Feedback submitted successfully!", {
                        type: "success",
                    });
                }
                this.closeFeedbackModal();
                await this.fetchData();
            } else {
                this.state.feedbackModalError = (res && res.error) || "Failed to submit feedback.";
            }
        } catch (err) {
            this.state.feedbackModalError = (err && (err.message || err.data?.message)) || "An unexpected error occurred.";
        } finally {
            this.state.isSubmittingFeedback = false;
        }
    }

    openFeedbackBill(id) {
        const bill = this.state.pendingFeedbackBills.find(b => b.id === id);
        if (bill) {
            this.openFeedbackModal(bill);
        } else {
            this.openBillRecord(id);
        }
    }
}

UtilityDashboard.template = "dsl_sl_utility.UtilityDashboard";
registry.category("actions").add("dsl_sl_utility.dashboard_action", UtilityDashboard);

