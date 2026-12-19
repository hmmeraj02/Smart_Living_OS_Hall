/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { Component, useState, onWillStart, onMounted, onWillUnmount, useRef } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

/*
 * v13 -> v18 PORT NOTES (read me before touching this file)
 * ------------------------------------------------------------------
 * The original file was a legacy `odoo.define` / `AbstractAction.extend`
 * widget using jQuery, the legacy `rpc`/`ajax` modules and a Backbone-style
 * `events: {selector: handler}` map. All of that is gone from Odoo >=17.
 *
 * This port is a genuine OWL 2 Component (ES6 module, registry
 * registration, useService hooks) with ONE deliberate, documented
 * architectural choice: instead of rewriting every table/list in this
 * ~2000-line widget as fully reactive t-foreach markup (a UI redesign,
 * not a version port), most sections keep their original imperative
 * "fetch -> build HTML string -> patch the DOM" approach, translated
 * from jQuery to plain DOM APIs. Click/change/submit handling uses ONE
 * delegated listener per event type on the component root (see
 * onRootClick/onRootChange/onRootSubmit below) with a selector->method
 * dispatch table that mirrors the original `events` map 1:1 - this is
 * functionally identical to how the legacy Widget's delegated events
 * worked, just implemented with native addEventListener instead of
 * jQuery's `.on(event, selector, handler)`.
 *
 * DEAD CODE REMOVED (confirmed orphaned - no matching element anywhere
 * in the original XML template, verified by grep before deleting, not
 * assumed):
 *   - employee_broad_factor, leaves_to_approve, leave_allocations_to_approve,
 *     hr_timesheets, job_applications_to_approve, hr_payslip, hr_contract,
 *     hr_employee, leaves_request_month, leaves_request_today,
 *     update_attendance (+ its o_hr_attendance_sign_in_out_icon trigger)
 *   - generate_broad_factor_report and hr_employee: bound in the old
 *     `events` map but had NO function body anywhere in the v13 file -
 *     already broken/dead before this migration, not something this
 *     port broke.
 *   - update_join_resign_trends / update_monthly_attrition: D3.js v3
 *     (ancient, unmaintained - `d3.scale.ordinal()` etc. is pre-2016 API)
 *     charts with NO container element in the current template
 *     (`.join_resign_trend` / `.attrition_rate` do not exist in the XML).
 *     The bundled static/src/js/lib/d3.min.js is dropped entirely.
 *   - render_graphs, render_department_employee, update_leave_trend,
 *     render_leave_graph, update_cp: already explicitly marked
 *     "// Obsolete" no-ops in the v13 source.
 *   - get_emp_image_url: defined but never called anywhere.
 *   - Chart.js was loaded by the old manifest but `new Chart(...)` is
 *     never called anywhere in the v13 file - also dead weight, not
 *     carried into the v18 assets.
 *
 * PRE-EXISTING BUG PRESERVED AS-IS (not silently fixed): the "Manual
 * Attendance Approvals" table's pagination buttons
 * (.manual-attendance-approve-page-btn, handler
 * _onManualAttendanceApprovePageClick) were never wired into the v13
 * `events` map even though the handler function existed - i.e. that
 * table's pagination has never worked. Kept unwired here to match
 * original behavior exactly; flagging it explicitly rather than
 * quietly "fixing" behavior that wasn't asked for.
 *
 * FIXED AFTER LIVE INSTALL/RUNTIME ERRORS (this environment has no live
 * Odoo 18 instance to test against, so these were only caught once you
 * ran the module and reported the actual browser errors):
 *   - `hr_holidays.hr_leave_view_tree` in views/dashboard_views.xml: v18
 *     renamed the <tree> arch TAG to <list> but NOT the view's record id -
 *     first pass wrongly renamed the id too, breaking install. Reverted
 *     the id, kept the //list xpath.
 *   - Every `t-foreach` in the XML template now requires an explicit
 *     `t-key` (OWL 2 hard requirement, not just a warning) - added to
 *     the country_list and job_list dropdowns.
 *   - `user` is NOT a useService()-based service in modern Odoo - it's a
 *     plain object imported directly from "@web/core/user" (see the
 *     import at the top of this file). `useService("user")` throws
 *     "Service user is not available".
 *   - `this.effect.add({..., type: "rainbow_man"})` - confirmed via
 *     Odoo's own frontend services docs; corrected from an earlier
 *     "rainbow" placeholder.
 *   - `this.orm.call('ir.model.data', 'xmlid_to_res_id', [...])` for
 *     resolving the hr.leave form view id - still unverified against a
 *     live run; flag if it errors.
 */

const DATE_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DATE_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

export class HrDashboard extends Component {
    static template = "hrms_dashboard.HrDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        // NOTE (fix after live install error "Service user is not
        // available"): `user` is NOT a useService()-based service in
        // modern Odoo - it's a plain singleton object imported directly
        // from "@web/core/user" (see the import at the top of this file).
        // Registering it via useService("user") throws because nothing
        // is registered under that name in the services registry.
        // "effect" powers the rainbow-man style success toast used by the
        // original trigger_up('show_effect', {type: 'rainbow_man'}) calls.
        this.effect = useService("effect");

        this.rootRef = useRef("root");
        this.state = useState({
            employee: null,
        });

        // Plain (non-reactive) instance properties for the imperative,
        // jQuery-free ported sections - see file header note above.
        this._attendanceTimer = null;
        this._resizeHandler = null;
        this.attendanceTrackingData = [];
        this.attendanceTrackingCurrentPage = 1;
        this.attendanceTrackingPerPage = 10;
        this.teamAttendanceEmployees = [];
        this.teamAttendanceEmployeeCurrentPage = 1;
        this.teamAttendanceEmployeePerPage = 10;
        this.teamAttendanceDetailRows = [];
        this.teamAttendanceDetailCurrentPage = 1;
        this.teamAttendanceDetailPerPage = 10;
        this.teamAttendanceSelectedEmployeeId = false;
        this.leaveHistoryData = [];
        this.currentLeaveHistoryPage = 1;
        this.manualAttendanceData = [];
        this.manualAttendanceCurrentPage = 1;
        this.manualAttendancePerPage = 10;
        this.manualAttendanceApprovalsData = [];
        this.manualAttendanceApprovalsCurrentPage = 1;
        this.manualAttendanceApprovalsPerPage = 10;
        this.timesheetData = [];
        this.timesheetCurrentPage = 1;
        this.timesheetPerPage = 10;
        this.timesheetFilterType = "today";
        this.timesheetCachedProjects = [];
        this.timesheetCachedTasks = [];
        this.timesheetFilteredTasks = [];
        this.timesheetFilteredSubtasks = [];
        this.defaultGeneralProjectId = false;
        this.defaultValueAdditionProjectId = false;
        this.timesheetFormViewId = false;
        this.selfLearningFilterType = "self";
        this.selfLearningSelectedCategoryId = "all";
        this.selfLearningCourses = [];
        this.selfLearningCategories = [];
        this.currentCourseId = null;
        this.currentCourseData = null;
        this.currentLessonId = null;

        onWillStart(async () => {
            await this.fetchEmployeeData();
        });

        onMounted(() => {
            if (this.state.employee) {
                this.initSidebar();
                this.showSection("dashboard");
            }
        });

        onWillUnmount(() => {
            if (this._attendanceTimer) {
                clearInterval(this._attendanceTimer);
                this._attendanceTimer = null;
            }
            if (this._resizeHandler) {
                window.removeEventListener("resize", this._resizeHandler);
                this._resizeHandler = null;
            }
        });
    }

    // ===== small date/time helpers (replace moment.js - removed from
    // Odoo core assets as of v17) =====
    _pad(n) {
        return n < 10 ? "0" + n : "" + n;
    }
    _fmtClock(d) {
        let h = d.getHours();
        const ampm = h >= 12 ? "PM" : "AM";
        h = h % 12;
        if (h === 0) h = 12;
        return this._pad(h) + ":" + this._pad(d.getMinutes()) + ":" + this._pad(d.getSeconds()) + " " + ampm;
    }
    nowDisplay() {
        const d = new Date();
        return this._fmtClock(d) + ", " + this._pad(d.getDate()) + " " + DATE_MONTHS[d.getMonth()] + " " + d.getFullYear();
    }
    // Parses an Odoo UTC "YYYY-MM-DD HH:MM:SS" datetime string and
    // returns a local-time Date object (mirrors moment.utc(x).local()).
    parseOdooUtc(value) {
        if (!value) return null;
        const iso = value.includes("T") ? value : value.replace(" ", "T") + "Z";
        const d = new Date(iso);
        return isNaN(d.getTime()) ? null : d;
    }
    fmtLocalTimeAMPM(value) {
        const d = this.parseOdooUtc(value);
        if (!d) return "";
        let h = d.getHours();
        const ampm = h >= 12 ? "PM" : "AM";
        h = h % 12;
        if (h === 0) h = 12;
        return this._pad(h) + ":" + this._pad(d.getMinutes()) + " " + ampm;
    }
    fmtLocalDateTime(value) {
        const d = this.parseOdooUtc(value);
        if (!d) return "-";
        let h = d.getHours();
        const ampm = h >= 12 ? "PM" : "AM";
        h = h % 12;
        if (h === 0) h = 12;
        return (
            this._pad(d.getMonth() + 1) + "/" + this._pad(d.getDate()) + "/" + d.getFullYear() +
            " " + this._pad(h) + ":" + this._pad(d.getMinutes()) + ":" + this._pad(d.getSeconds())
        );
    }
    fmtYmd(value) {
        if (!value) return "-";
        return String(value).slice(0, 10);
    }

    _getTypePaletteIndex(str, colorNum) {
        if (colorNum && colorNum > 0) {
            return (colorNum - 1) % 8;
        }
        if (!str) return 0;
        let hash = 0;
        for (let i = 0; i < str.length; i++) {
            hash = (hash << 5) - hash + str.charCodeAt(i);
            hash |= 0;
        }
        return Math.abs(hash) % 8;
    }

    _getTypeIcon(str) {
        const s = (str || "").toLowerCase();
        if (s.includes("sick") || s.includes("medical") || s.includes("hospital") || s.includes("doctor")) return "fa-medkit";
        if (s.includes("compensat") || s.includes("extra") || s.includes("overtime")) return "fa-calendar-plus-o";
        if (s.includes("matern") || s.includes("patern") || s.includes("child") || s.includes("baby")) return "fa-child";
        if (s.includes("home") || s.includes("remote") || s.includes("wfh")) return "fa-laptop";
        if (s.includes("annual") || s.includes("vacation") || s.includes("holiday") || s.includes("trip")) return "fa-plane";
        if (s.includes("study") || s.includes("exam") || s.includes("train")) return "fa-graduation-cap";
        if (s.includes("attendance") || s.includes("regulariz")) return "fa-clock-o";
        return "fa-calendar-check-o";
    }

    // ===== DOM helpers (jQuery replacements) =====
    $1(selector) {
        return this.rootRef.el ? this.rootRef.el.querySelector(selector) : null;
    }
    $all(selector) {
        return this.rootRef.el ? Array.from(this.rootRef.el.querySelectorAll(selector)) : [];
    }
    escapeHtml(value) {
        const div = document.createElement("div");
        div.textContent = value || "";
        return div.innerHTML;
    }
    cleanDescriptionHtml(rawHtml) {
        if (!rawHtml || typeof rawHtml !== "string") return "";
        const trimmed = rawHtml.trim();
        if (!trimmed) return "";

        const hasHtmlTags = /<[a-z][\s\S]*>/i.test(trimmed);
        if (!hasHtmlTags) {
            return `<p>${this.escapeHtml(trimmed).replace(/\n/g, "<br/>")}</p>`;
        }

        try {
            const parser = new DOMParser();
            const doc = parser.parseFromString(trimmed, "text/html");
            const disallowed = ["script", "iframe", "object", "embed", "link", "style", "form", "input", "button"];
            disallowed.forEach((tag) => {
                doc.querySelectorAll(tag).forEach((el) => el.remove());
            });
            doc.body.querySelectorAll("*").forEach((el) => {
                Array.from(el.attributes).forEach((attr) => {
                    const name = attr.name.toLowerCase();
                    const val = attr.value.toLowerCase().trim();
                    if (name.startsWith("on") || val.startsWith("javascript:") || val.startsWith("data:")) {
                        el.removeAttribute(attr.name);
                    }
                });
            });
            if (!doc.body.textContent.trim() && !doc.body.querySelector("img")) {
                return "";
            }
            return doc.body.innerHTML;
        } catch (e) {
            return `<p>${this.escapeHtml(trimmed).replace(/\n/g, "<br/>")}</p>`;
        }
    }

    getLeaveStateBadge(state) {
        const stateMap = {
            draft: { label: "To Submit", bg: "#f1f5f9", color: "#475569" },
            confirm: { label: "To Approve", bg: "#fef3c7", color: "#92400e" },
            validate1: { label: "Second Approval", bg: "#dbeafe", color: "#1e40af" },
            validate: { label: "Approved", bg: "#d1fae5", color: "#065f46" },
            refuse: { label: "Refused", bg: "#fee2e2", color: "#991b1b" },
            cancel: { label: "Cancelled", bg: "#f1f5f9", color: "#64748b" },
        };
        const cfg = stateMap[state] || {
            label: state ? state.charAt(0).toUpperCase() + state.slice(1) : "-",
            bg: "#f1f5f9",
            color: "#475569"
        };
        return `<span style="background: ${cfg.bg}; color: ${cfg.color}; padding: 4px 10px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; display: inline-block;">${this.escapeHtml(cfg.label)}</span>`;
    }

    getResignationStateBadge(state) {
        const stateMap = {
            draft: { label: "Draft", bg: "#f1f5f9", color: "#475569" },
            confirm: { label: "Pending Approval", bg: "#fef3c7", color: "#92400e" },
            approved: { label: "Approved", bg: "#d1fae5", color: "#065f46" },
            rejected: { label: "Rejected", bg: "#fee2e2", color: "#991b1b" },
            cancel: { label: "Cancelled", bg: "#f1f5f9", color: "#64748b" },
        };
        const cfg = stateMap[state] || {
            label: state ? state.charAt(0).toUpperCase() + state.slice(1) : "-",
            bg: "#f1f5f9",
            color: "#475569"
        };
        return `<span style="background: ${cfg.bg}; color: ${cfg.color}; padding: 4px 10px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; display: inline-block;">${this.escapeHtml(cfg.label)}</span>`;
    }

    getPayslipStateBadge(state) {
        const stateMap = {
            draft: { label: "Draft", bg: "#fef3c7", color: "#92400e" },
            applied: { label: "Applied", bg: "#dbeafe", color: "#1e40af" },
            approved: { label: "Approved", bg: "#d1fae5", color: "#065f46" },
            done: { label: "Done", bg: "#d1fae5", color: "#065f46" },
            cancel: { label: "Cancelled", bg: "#fee2e2", color: "#991b1b" },
        };
        const cfg = stateMap[state] || {
            label: state ? state.charAt(0).toUpperCase() + state.slice(1) : "-",
            bg: "#f1f5f9",
            color: "#475569"
        };
        return `<span style="background: ${cfg.bg}; color: ${cfg.color}; padding: 4px 10px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; display: inline-block;">${this.escapeHtml(cfg.label)}</span>`;
    }

    getRequisitionStateBadge(state, reason = "") {
        const stateMap = {
            draft: { label: "Draft", bg: "#f1f5f9", color: "#475569" },
            confirmed: { label: "Pending Approval", bg: "#fef3c7", color: "#92400e" },
            dept_approved: { label: "Dept Approved", bg: "#dbeafe", color: "#1e40af" },
            received: { label: "Received", bg: "#e0e7ff", color: "#3730a3" },
            done: { label: "Done", bg: "#d1fae5", color: "#065f46" },
            rejected: { label: "Rejected", bg: "#fee2e2", color: "#991b1b" },
        };
        const cfg = stateMap[state] || {
            label: state ? state.charAt(0).toUpperCase() + state.slice(1) : "-",
            bg: "#f1f5f9",
            color: "#475569"
        };
        const titleAttr = (state === "rejected" && reason) ? ` title="Reason: ${this.escapeHtml(reason)}"` : "";
        return `<span${titleAttr} style="background: ${cfg.bg}; color: ${cfg.color}; padding: 4px 10px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; display: inline-block;">${this.escapeHtml(cfg.label)}</span>`;
    }

    // ===== data fetch =====
    async fetchEmployeeData() {
        const result = await this.orm.call("hr.employee", "get_user_employee_details", []);
        this.state.employee = (result && result[0]) || null;
    }

    async onReverseBreadcrumb() {
        await this.fetchEmployeeData();
        this.initSidebar();
        this.showSection("dashboard");
    }

    // ===== section switching =====
    showSection(sectionName) {
        const root = this.rootRef.el;
        if (!root) return;

        root.querySelectorAll(
            ".section-dashboard, .section-my-profile, .section-leaves, .section-attendance, " +
            ".section-team-attendance, .section-custom-view, .section-manual-attendance, " +
            ".section-manual-attendance-approve, .section-holidays, .section-my-resignation, .section-timesheet, " +
            ".section-pending-leaves, .section-my-payslips, .section-payslip-recommendation, .section-resignation-approval, " +
            ".section-requisition-request, .section-requisition-approval, .section-self-learning, .section-course-detail"
        ).forEach((el) => { el.style.display = "none"; });

        const contentEl = this.$1(".dashboard_content");
        if (contentEl) contentEl.scrollTop = 0;

        const breadcrumbMap = {
            dashboard: "Dashboard",
            my_profile: "Dashboard > My Profile",
            leaves: "Dashboard > Leave",
            attendance: "Dashboard > Attendance",
            timesheet: "Dashboard > My Timesheet",
            manual_attendance: "Dashboard > Manual Attendance",
            manual_attendance_approve: "Dashboard > Manual Attendance Approvals",
            team_attendance: "Dashboard > Team Attendance",
            holidays: "Dashboard > Holidays",
            my_resignation: "Dashboard > My Resignation",
            pending_approval: "Dashboard > Leaves Pending Approval",
            my_payslips: "Dashboard > My Payslips",
            payslip_recommendation: "Dashboard > Payslip Recommendation",
            resignation_approval: "Dashboard > Resignation Approval",
            requisition_request: "Dashboard > Requisition Request",
            requisition_department_approval: "Dashboard > Requisition Department Approval",
            self_training: "Dashboard > Self Training",
            all_training: "Dashboard > All Training",
            course_detail: "Dashboard > Course Details",
        };
        const breadcrumbEl = this.$1("#current_breadcrumb");
        if (breadcrumbEl) breadcrumbEl.textContent = breadcrumbMap[sectionName] || "Dashboard";
        const breadcrumbWrap = this.$1(".ess-breadcrumb");

        const showFade = (el) => {
            if (!el) return;
            el.style.display = "";
            el.classList.remove("ess-fade-in");
            // eslint-disable-next-line no-unused-expressions
            void el.offsetWidth; // restart the CSS animation
            el.classList.add("ess-fade-in");
        };

        if (sectionName === "dashboard") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "none";
            showFade(this.$1(".section-dashboard"));
            this.renderMainDashboard();
        } else if (sectionName === "my_profile") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-my-profile"));
            this.renderMyProfile();
        } else if (sectionName === "leaves") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-leaves"));
            this.renderLeaveDashboard();
        } else if (sectionName === "holidays") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-holidays"));
            this.renderHolidays();
        } else if (sectionName === "attendance") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-attendance"));
            this.renderMyAttendances();
        } else if (sectionName === "manual_attendance") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-manual-attendance"));
            this.renderManualAttendance();
        } else if (sectionName === "manual_attendance_approve") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-manual-attendance-approve"));
            this.renderManualAttendanceApprove();
        } else if (sectionName === "team_attendance") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-team-attendance"));
            this.renderTeamAttendance();
        } else if (sectionName === "my_resignation") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-my-resignation"));
            this.renderMyResignation();
        } else if (sectionName === "timesheet") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-timesheet"));
            this.renderMyTimesheets();
        } else if (sectionName === "pending_approval") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-pending-leaves"));
            this.renderPendingLeaves();
        } else if (sectionName === "my_payslips") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-my-payslips"));
            this.renderMyPayslips();
        } else if (sectionName === "payslip_recommendation") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-payslip-recommendation"));
            this.renderPayslipRecommendation();
        } else if (sectionName === "resignation_approval") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-resignation-approval"));
            this.renderResignationApproval();
        } else if (sectionName === "requisition_request") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-requisition-request"));
            this.renderMyRequisitions();
        } else if (sectionName === "requisition_department_approval") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-requisition-approval"));
            this.renderDepartmentRequisitions();
        } else if (sectionName === "self_training") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-self-learning"));
            const heading = this.$1("#self_learning_heading");
            if (heading) heading.innerHTML = '<i class="fa fa-graduation-cap text-primary"/> My Tutorials';
            this.selfLearningFilterType = "self";
            this.renderSelfLearning("self", this.selfLearningSelectedCategoryId || "all");
        } else if (sectionName === "all_training") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-self-learning"));
            const heading = this.$1("#self_learning_heading");
            if (heading) heading.innerHTML = '<i class="fa fa-globe text-primary"/> All Tutorials';
            this.selfLearningFilterType = "all";
            this.renderSelfLearning("all", this.selfLearningSelectedCategoryId || "all");
        } else if (sectionName === "course_detail") {
            if (breadcrumbWrap) breadcrumbWrap.style.display = "";
            showFade(this.$1(".section-course-detail"));
        }
    }

    // ===== My Profile =====
    renderMyProfile() {
        const employee = this.state.employee || {};
        const resumeLines = employee.resume_lines || [];
        const eduEl = this.$1("#profile_education_timeline");
        const expEl = this.$1("#profile_experience_timeline");
        if (!eduEl || !expEl) return;
        eduEl.innerHTML = "";
        expEl.innerHTML = "";

        let eduCount = 0;
        let expCount = 0;
        resumeLines.forEach((line) => {
            const typeName = (line.line_type_id && line.line_type_id[1]) ? line.line_type_id[1].toLowerCase() : "";
            const start = line.date_start || "";
            const end = line.date_end || "Present";
            const descHtml = line.description ? `<div class="ess-timeline-desc">${this.cleanDescriptionHtml(line.description)}</div>` : "";
            const itemHtml = `
                <div class="ess-timeline-item">
                    <div class="ess-timeline-date">${this.escapeHtml(start)} - ${this.escapeHtml(end)}</div>
                    <div class="ess-timeline-content">
                        <h4>${this.escapeHtml(line.name)}</h4>
                        ${descHtml}
                    </div>
                </div>
            `;
            if (typeName.includes("education") || typeName.includes("degree")) {
                eduEl.insertAdjacentHTML("beforeend", itemHtml);
                eduCount++;
            } else {
                expEl.insertAdjacentHTML("beforeend", itemHtml);
                expCount++;
            }
        });
        if (eduCount === 0) eduEl.insertAdjacentHTML("beforeend", '<div class="no-data">No education details available.</div>');
        if (expCount === 0) expEl.insertAdjacentHTML("beforeend", '<div class="no-data">No working details available.</div>');
    }

    onEditProfile(ev, matchEl) {
        const section = matchEl.dataset.section;
        const form = this.$1("#form_" + section);
        if (form) {
            form.querySelectorAll(".view-mode").forEach((el) => el.classList.add("d-none"));
            form.querySelectorAll(".edit-mode").forEach((el) => el.classList.remove("d-none"));
        }
        this.$all('.edit-profile-btn[data-section="' + section + '"]').forEach((el) => el.classList.add("d-none"));
        this.$all('.save-profile-btn[data-section="' + section + '"]').forEach((el) => el.classList.remove("d-none"));
    }

    async onSaveProfile(ev, matchEl) {
        const section = matchEl.dataset.section;
        const payload = {};
        const form = this.$1("#form_" + section);
        if (form) {
            form.querySelectorAll(".edit-mode").forEach((el) => {
                payload[el.getAttribute("name")] = el.value;
            });
        }
        const result = await this.orm.call("hr.employee", "update_profile_section", [section, payload]);
        if (result && result.status === "success") {
            this.effect.add({ message: "Profile updated successfully", type: "rainbow_man" });
            await this.onReverseBreadcrumb();
        }
    }

    onAvatarOverlayClick() {
        const input = this.$1("#mp_avatar_upload");
        if (input) input.click();
    }

    onAvatarFileChange(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (e) => {
            const base64Data = e.target.result.split(",")[1];
            this._uploadProfilePicture(base64Data);
        };
        reader.readAsDataURL(file);
    }

    async _uploadProfilePicture(base64Data) {
        const result = await this.orm.call("hr.employee", "update_profile_image", [base64Data]);
        if (result && result.status === "success") {
            const heroAvatar = this.$1(".mp-hero-avatar");
            if (heroAvatar) heroAvatar.setAttribute("src", "data:image/png;base64," + base64Data);
            const miniAvatar = this.$1(".ess-mini-avatar");
            if (miniAvatar) miniAvatar.setAttribute("src", "data:image/png;base64," + base64Data);
            if (this.state.employee) this.state.employee.image_1920 = base64Data;
            this.notification.add("Profile picture updated successfully!", { title: "Success", type: "success" });
        } else {
            this.notification.add((result && result.message) || "Failed to update image", { title: "Error", type: "danger" });
        }
    }

    // ===== My Attendances (with date/status filter + pagination) =====
    async renderMyAttendances() {
        const dateFrom = this.$1("#attendance_filter_from") ? this.$1("#attendance_filter_from").value : false;
        const dateTo = this.$1("#attendance_filter_to") ? this.$1("#attendance_filter_to").value : false;
        const status = (this.$1("#attendance_filter_status") ? this.$1("#attendance_filter_status").value : "") || "all";

        const tbody = this.$1("#attendance_history_tbody");
        if (tbody) tbody.innerHTML = '<tr><td colspan="8" class="text-center">Loading...</td></tr>';

        const attendances = await this.orm.call("hr.employee", "get_my_attendances", [], {
            date_from: dateFrom,
            date_to: dateTo,
            status_filter: status,
        });
        this.attendanceTrackingData = attendances || [];
        this.attendanceTrackingCurrentPage = 1;
        this.attendanceTrackingPerPage = 10;
        this._renderAttendanceTrackingPage();
    }

    _renderAttendanceTrackingPage() {
        const tbody = this.$1("#attendance_history_tbody");
        if (!tbody) return;
        tbody.innerHTML = "";

        const total = this.attendanceTrackingData.length;
        const infoEl = this.$1("#attendance_tracking_pagination_info");
        if (total > 0) {
            const startIdx = (this.attendanceTrackingCurrentPage - 1) * this.attendanceTrackingPerPage;
            const endIdx = Math.min(startIdx + this.attendanceTrackingPerPage, total);
            const pageData = this.attendanceTrackingData.slice(startIdx, endIdx);

            pageData.forEach((att) => {
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px;">${att.sl}</td>
                        <td style="padding: 10px;">${att.date}</td>
                        <td style="padding: 10px;">${att.schedule}</td>
                        <td style="padding: 10px;">${att.check_in_out}</td>
                        <td style="padding: 10px;"><strong>${att.total_hour}</strong></td>
                        <td style="padding: 10px;">${att.status}</td>
                        <td style="padding: 10px;">${att.check_in_type}</td>
                        <td style="padding: 10px;">${att.check_out_type}</td>
                    </tr>
                `);
            });

            if (infoEl) infoEl.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${total}`;
            const totalPages = Math.ceil(total / this.attendanceTrackingPerPage);
            this._renderSimplePagination(
                "#attendance_tracking_pagination_controls",
                "attendance-tracking-page-btn",
                this.attendanceTrackingCurrentPage,
                totalPages
            );
            const infoParent = infoEl ? infoEl.parentElement : null;
            if (infoParent) infoParent.style.display = "";
        } else {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 20px;">No attendance records found.</td></tr>';
            const infoParent = infoEl ? infoEl.parentElement : null;
            if (infoParent) infoParent.style.display = "none";
        }
    }

    // Generic "Previous 1 2 3 Next" pagination control renderer, with
    // responsive windowing (ellipses) for large page counts.
    _renderSimplePagination(containerSelector, buttonClass, currentPage, totalPages) {
        const controls = this.$1(containerSelector);
        if (!controls) return;
        controls.innerHTML = "";
        if (totalPages <= 1) return;

        const prevDisabled = currentPage === 1 ? "disabled" : "";
        controls.insertAdjacentHTML("beforeend",
            `<button class="btn btn-sm ${buttonClass}" style="background: white; color: #334155; border: 1px solid #cbd5e1; font-weight: 500; margin-right: 2px;" data-page="prev" ${prevDisabled}>Previous</button>`);

        const pages = [];
        if (totalPages <= 7) {
            for (let i = 1; i <= totalPages; i++) pages.push(i);
        } else {
            if (currentPage <= 4) {
                for (let i = 1; i <= 5; i++) pages.push(i);
                pages.push("...");
                pages.push(totalPages);
            } else if (currentPage >= totalPages - 3) {
                pages.push(1);
                pages.push("...");
                for (let i = totalPages - 4; i <= totalPages; i++) pages.push(i);
            } else {
                pages.push(1);
                pages.push("...");
                pages.push(currentPage - 1);
                pages.push(currentPage);
                pages.push(currentPage + 1);
                pages.push("...");
                pages.push(totalPages);
            }
        }

        for (const p of pages) {
            if (p === "...") {
                controls.insertAdjacentHTML("beforeend",
                    `<span class="btn btn-sm disabled" style="background: transparent; color: #64748b; border: none; font-weight: bold; pointer-events: none; padding: 4px 6px;">…</span>`);
            } else {
                const isActive = p === currentPage;
                const btnStyle = isActive
                    ? "background: #2e3192; color: white; border: 1px solid #2e3192; font-weight: 600;"
                    : "background: white; color: #334155; border: 1px solid #cbd5e1; font-weight: 500;";
                controls.insertAdjacentHTML("beforeend",
                    `<button class="btn btn-sm ${buttonClass}" style="${btnStyle} margin-right: 2px;" data-page="${p}">${p}</button>`);
            }
        }

        const nextDisabled = currentPage === totalPages ? "disabled" : "";
        controls.insertAdjacentHTML("beforeend",
            `<button class="btn btn-sm ${buttonClass}" style="background: white; color: #334155; border: 1px solid #cbd5e1; font-weight: 500;" data-page="next" ${nextDisabled}>Next</button>`);
    }

    onFilterAttendanceClick() {
        this.renderMyAttendances();
    }

    async onToggleAttendance(ev, matchEl) {
        if (!matchEl) matchEl = this.$1("#btn_attendance_toggle");
        if (!matchEl || matchEl.disabled) return;

        const isCheckedIn = (this.state.employee && this.state.employee.attendance_state === "checked_in");

        // Set loading state on button
        matchEl.disabled = true;
        const iconEl = matchEl.querySelector("#att_btn_icon");
        const textEl = matchEl.querySelector("#att_btn_text");
        const origIconClass = iconEl ? iconEl.className : "";
        const origText = textEl ? textEl.textContent : "";

        if (iconEl) iconEl.className = "fa fa-spinner fa-spin mr-2";
        if (textEl) textEl.textContent = isCheckedIn ? "Checking out..." : "Checking in...";

        const executePunch = async (coords) => {
            try {
                const params = coords ? { latitude: coords.latitude, longitude: coords.longitude } : {};
                await rpc("/hr_attendance/systray_check_in_out", params);

                await this.fetchEmployeeData();
                await this.renderMainDashboard();
                if (this.$1("#attendance_history_tbody")) {
                    await this.renderMyAttendances();
                }

                const newCheckedIn = (this.state.employee && this.state.employee.attendance_state === "checked_in");
                const timeNow = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

                if (newCheckedIn) {
                    this.notification.add(`Checked in successfully at ${timeNow}! Have a great workday.`, {
                        title: "Attendance Recorded",
                        type: "success",
                    });
                } else {
                    this.notification.add(`Checked out successfully at ${timeNow}. See you next time!`, {
                        title: "Attendance Recorded",
                        type: "info",
                    });
                }
            } catch (err) {
                console.error("Attendance toggle error:", err);
                this.notification.add("Failed to record attendance: " + (err.message || String(err)), {
                    title: "Attendance Error",
                    type: "danger",
                });
                if (iconEl) iconEl.className = origIconClass;
                if (textEl) textEl.textContent = origText;
                matchEl.disabled = false;
            }
        };

        if (navigator.geolocation) {
            navigator.geolocation.getCurrentPosition(
                (pos) => executePunch(pos.coords),
                (err) => executePunch(null),
                { timeout: 4000, enableHighAccuracy: true }
            );
        } else {
            await executePunch(null);
        }
    }

    onAttendanceTrackingPageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil(this.attendanceTrackingData.length / this.attendanceTrackingPerPage);
        if (page === "prev" && this.attendanceTrackingCurrentPage > 1) {
            this.attendanceTrackingCurrentPage--;
        } else if (page === "next" && this.attendanceTrackingCurrentPage < totalPages) {
            this.attendanceTrackingCurrentPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum)) this.attendanceTrackingCurrentPage = pageNum;
        }
        this._renderAttendanceTrackingPage();
    }

    // ===== Team Attendance =====
    _ensureTeamAttendanceDefaultDates() {
        const fromEl = this.$1("#team_attendance_filter_from");
        const toEl = this.$1("#team_attendance_filter_to");
        if (fromEl && toEl && (!fromEl.value || !toEl.value)) {
            const now = new Date();
            const yyyy = now.getFullYear();
            const mm = this._pad(now.getMonth() + 1);
            const dd = this._pad(now.getDate());
            fromEl.value = `${yyyy}-${mm}-01`;
            toEl.value = `${yyyy}-${mm}-${dd}`;
        }
    }

    async renderTeamAttendance() {
        this._ensureTeamAttendanceDefaultDates();
        this.teamAttendanceSelectedEmployeeId = false;
        const detailPanel = this.$1("#team_attendance_detail_panel");
        const listPanel = this.$1("#team_attendance_list_panel");
        if (detailPanel) detailPanel.style.display = "none";
        if (listPanel) listPanel.style.display = "";
        const subtitle = this.$1("#team_attendance_subtitle");
        if (subtitle) subtitle.textContent = "Direct reports attendance overview";
        const tbody = this.$1("#team_attendance_employee_tbody");
        if (tbody) tbody.innerHTML = '<tr><td colspan="8" class="text-center" style="padding:20px;">Loading...</td></tr>';

        const result = await this.orm.call("hr.employee", "get_team_attendance_employees", [], {
            date_from: this.$1("#team_attendance_filter_from") ? this.$1("#team_attendance_filter_from").value : false,
            date_to: this.$1("#team_attendance_filter_to") ? this.$1("#team_attendance_filter_to").value : false,
            status_filter: (this.$1("#team_attendance_filter_status") ? this.$1("#team_attendance_filter_status").value : "") || "all",
        });
        const summary = (result && result.summary) || {};
        this.teamAttendanceEmployees = (result && result.employees) || [];
        this.teamAttendanceEmployeeCurrentPage = 1;
        this.teamAttendanceEmployeePerPage = 10;
        this._renderTeamAttendanceSummary(summary);
        this._renderTeamAttendanceEmployeePage();
    }

    _renderTeamAttendanceSummary(summary) {
        const set = (id, val) => { const el = this.$1(id); if (el) el.textContent = val || 0; };
        set("#team_summary_members", summary.team_members);
        set("#team_summary_present", summary.present_days);
        set("#team_summary_absent", summary.absent_days);
        set("#team_summary_late", summary.late_days);
        set("#team_summary_total_hours", summary.total_hours);
        set("#team_summary_avg_hours", summary.avg_hours);
    }

    _renderTeamAttendanceEmployeePage() {
        const data = this.teamAttendanceEmployees || [];
        const tbody = this.$1("#team_attendance_employee_tbody");
        if (!tbody) return;
        tbody.innerHTML = "";

        if (!data.length) {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding:20px;">No team employees found.</td></tr>';
            const info = this.$1("#team_attendance_employee_pagination_info");
            if (info) info.textContent = "Showing 0 to 0 of 0";
            const controls = this.$1("#team_attendance_employee_pagination_controls");
            if (controls) controls.innerHTML = "";
            return;
        }

        const startIdx = (this.teamAttendanceEmployeeCurrentPage - 1) * this.teamAttendanceEmployeePerPage;
        const endIdx = Math.min(startIdx + this.teamAttendanceEmployeePerPage, data.length);
        data.slice(startIdx, endIdx).forEach((emp) => {
            tbody.insertAdjacentHTML("beforeend", `
                <tr>
                    <td style="padding:10px;">${emp.sl}</td>
                    <td style="padding:10px;"><strong>${this.escapeHtml(emp.name)}</strong></td>
                    <td style="padding:10px;">${this.escapeHtml(emp.department)}</td>
                    <td style="padding:10px;">${this.escapeHtml(emp.job)}</td>
                    <td style="padding:10px;">
                        <div>${this.escapeHtml(emp.work_email)}</div>
                        <div style="color:#64748b; font-size:0.8rem;">${this.escapeHtml(emp.work_phone)}</div>
                    </td>
                    <td style="padding:10px;">${emp.present_days || 0}</td>
                    <td style="padding:10px;"><strong>${emp.avg_hours || 0}</strong></td>
                    <td style="padding:10px;" class="text-center">
                        <button class="btn btn-sm btn-team-attendance-details" data-id="${emp.id}" style="background:#2e3192; color:white; border-radius:4px; padding:4px 12px; font-weight:500;">
                            Details
                        </button>
                    </td>
                </tr>
            `);
        });

        const info = this.$1("#team_attendance_employee_pagination_info");
        if (info) info.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${data.length}`;
        this._renderTeamAttendancePagination(
            "#team_attendance_employee_pagination_controls",
            "team-attendance-employee-page-btn",
            this.teamAttendanceEmployeeCurrentPage,
            Math.ceil(data.length / this.teamAttendanceEmployeePerPage)
        );
    }

    _renderTeamAttendancePagination(selector, buttonClass, currentPage, totalPages) {
        const controls = this.$1(selector);
        if (!controls) return;
        controls.innerHTML = "";
        if (totalPages <= 1) return;
        const prevDisabled = currentPage === 1 ? "disabled" : "";
        const nextDisabled = currentPage === totalPages ? "disabled" : "";
        controls.insertAdjacentHTML("beforeend",
            `<button class="btn btn-sm ${buttonClass}" style="background:white; color:#334155; border:1px solid #cbd5e1; font-weight:500;" data-page="prev" ${prevDisabled}>Previous</button>`);
        for (let i = 1; i <= totalPages; i++) {
            const activeStyle = i === currentPage
                ? "background:#2e3192; color:white; border:1px solid #2e3192; font-weight:600;"
                : "background:white; color:#334155; border:1px solid #cbd5e1; font-weight:500;";
            controls.insertAdjacentHTML("beforeend",
                `<button class="btn btn-sm ${buttonClass}" style="${activeStyle}" data-page="${i}">${i}</button>`);
        }
        controls.insertAdjacentHTML("beforeend",
            `<button class="btn btn-sm ${buttonClass}" style="background:white; color:#334155; border:1px solid #cbd5e1; font-weight:500;" data-page="next" ${nextDisabled}>Next</button>`);
        this._renderSimplePagination(selector, buttonClass, currentPage, totalPages);
    }

    onTeamAttendanceEmployeePageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil((this.teamAttendanceEmployees || []).length / this.teamAttendanceEmployeePerPage);
        if (page === "prev" && this.teamAttendanceEmployeeCurrentPage > 1) {
            this.teamAttendanceEmployeeCurrentPage--;
        } else if (page === "next" && this.teamAttendanceEmployeeCurrentPage < totalPages) {
            this.teamAttendanceEmployeeCurrentPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum)) this.teamAttendanceEmployeeCurrentPage = pageNum;
        }
        this._renderTeamAttendanceEmployeePage();
    }

    onFilterTeamAttendanceClick() {
        if (this.teamAttendanceSelectedEmployeeId) {
            this.renderTeamEmployeeAttendance(this.teamAttendanceSelectedEmployeeId);
        } else {
            this.renderTeamAttendance();
        }
    }

    onTeamAttendanceDetailsClick(ev, matchEl) {
        const employeeId = matchEl.dataset.id;
        this.renderTeamEmployeeAttendance(employeeId);
    }

    async renderTeamEmployeeAttendance(employeeId) {
        this.teamAttendanceSelectedEmployeeId = employeeId;
        const listPanel = this.$1("#team_attendance_list_panel");
        const detailPanel = this.$1("#team_attendance_detail_panel");
        if (listPanel) listPanel.style.display = "none";
        if (detailPanel) detailPanel.style.display = "";
        const detailTbody = this.$1("#team_attendance_detail_tbody");
        if (detailTbody) detailTbody.innerHTML = '<tr><td colspan="8" class="text-center" style="padding:20px;">Loading...</td></tr>';

        const result = await this.orm.call("hr.employee", "get_team_employee_attendance", [employeeId], {
            date_from: this.$1("#team_attendance_filter_from") ? this.$1("#team_attendance_filter_from").value : false,
            date_to: this.$1("#team_attendance_filter_to") ? this.$1("#team_attendance_filter_to").value : false,
            status_filter: (this.$1("#team_attendance_filter_status") ? this.$1("#team_attendance_filter_status").value : "") || "all",
        });
        if (!result || result.status !== "success") {
            if (detailTbody) detailTbody.innerHTML = '<tr><td colspan="8" class="text-center text-danger" style="padding:20px;">Record not found or not authorized.</td></tr>';
            return;
        }
        this.teamAttendanceDetailRows = result.rows || [];
        this.teamAttendanceDetailCurrentPage = 1;
        this.teamAttendanceDetailPerPage = 10;
        this._renderTeamAttendanceDetailHeader(result.employee || {}, result.summary || {});
        this._renderTeamAttendanceDetailPage();
    }

    _renderTeamAttendanceDetailHeader(employee, summary) {
        const set = (id, val) => { const el = this.$1(id); if (el) el.textContent = val || 0; };
        const subtitle = this.$1("#team_attendance_subtitle");
        if (subtitle) subtitle.textContent = employee.name || "Employee Attendance";
        const nameEl = this.$1("#team_detail_employee_name");
        if (nameEl) nameEl.textContent = employee.name || "Employee Attendance";
        const metaEl = this.$1("#team_detail_employee_meta");
        if (metaEl) metaEl.textContent = [employee.department, employee.job, employee.work_email].filter(Boolean).join(" | ");
        set("#team_detail_total_days", summary.total_days);
        set("#team_detail_present_days", summary.present_days);
        set("#team_detail_absent_days", summary.absent_days);
        set("#team_detail_late_days", summary.late_days);
        set("#team_detail_early_days", summary.early_days);
        set("#team_detail_leave_days", summary.leave_days);
        set("#team_detail_total_hours", summary.total_hours);
        set("#team_detail_avg_hours", summary.avg_hours);
    }

    _renderTeamAttendanceDetailPage() {
        const rows = this.teamAttendanceDetailRows || [];
        const tbody = this.$1("#team_attendance_detail_tbody");
        if (!tbody) return;
        tbody.innerHTML = "";

        if (!rows.length) {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding:20px;">No attendance records found.</td></tr>';
            const info = this.$1("#team_attendance_detail_pagination_info");
            if (info) info.textContent = "Showing 0 to 0 of 0";
            const controls = this.$1("#team_attendance_detail_pagination_controls");
            if (controls) controls.innerHTML = "";
            return;
        }

        const startIdx = (this.teamAttendanceDetailCurrentPage - 1) * this.teamAttendanceDetailPerPage;
        const endIdx = Math.min(startIdx + this.teamAttendanceDetailPerPage, rows.length);
        rows.slice(startIdx, endIdx).forEach((att) => {
            tbody.insertAdjacentHTML("beforeend", `
                <tr>
                    <td style="padding:10px;">${att.sl}</td>
                    <td style="padding:10px;">${att.date}</td>
                    <td style="padding:10px;">${att.schedule}</td>
                    <td style="padding:10px;">${att.check_in_out}</td>
                    <td style="padding:10px;"><strong>${att.total_hour}</strong></td>
                    <td style="padding:10px;">${att.status}</td>
                    <td style="padding:10px;">${att.check_in_type}</td>
                    <td style="padding:10px;">${att.check_out_type}</td>
                </tr>
            `);
        });

        const info = this.$1("#team_attendance_detail_pagination_info");
        if (info) info.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${rows.length}`;
        this._renderTeamAttendancePagination(
            "#team_attendance_detail_pagination_controls",
            "team-attendance-detail-page-btn",
            this.teamAttendanceDetailCurrentPage,
            Math.ceil(rows.length / this.teamAttendanceDetailPerPage)
        );
    }

    onTeamAttendanceDetailPageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil((this.teamAttendanceDetailRows || []).length / this.teamAttendanceDetailPerPage);
        if (page === "prev" && this.teamAttendanceDetailCurrentPage > 1) {
            this.teamAttendanceDetailCurrentPage--;
        } else if (page === "next" && this.teamAttendanceDetailCurrentPage < totalPages) {
            this.teamAttendanceDetailCurrentPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum)) this.teamAttendanceDetailCurrentPage = pageNum;
        }
        this._renderTeamAttendanceDetailPage();
    }

    onTeamAttendanceBackClick() {
        this.teamAttendanceSelectedEmployeeId = false;
        const detailPanel = this.$1("#team_attendance_detail_panel");
        const listPanel = this.$1("#team_attendance_list_panel");
        if (detailPanel) detailPanel.style.display = "none";
        if (listPanel) listPanel.style.display = "";
        const subtitle = this.$1("#team_attendance_subtitle");
        if (subtitle) subtitle.textContent = "Direct reports attendance overview";
    }

    // ===== Dashboard home (attendance timer + stats) =====
    async renderMainDashboard() {
        const stats = await this.orm.call("hr.employee", "get_dashboard_attendance_stats", []);
        if (!stats) return;

        const formatHours = (decimalHours) => {
            if (!decimalHours) return "00:00";
            const h = Math.floor(decimalHours);
            const m = Math.floor((decimalHours - h) * 60);
            return (h < 10 ? "0" + h : h) + ":" + (m < 10 ? "0" + m : m);
        };

        const setHtml = (id, html) => { const el = this.$1(id); if (el) el.innerHTML = html; };
        setHtml("#att_week_total", formatHours(stats.week_hours) + " <small>/ 48:00</small>");
        setHtml("#att_month_total", formatHours(stats.month_hours) + " <small>/ 208:00</small>");
        setHtml("#att_year_total", formatHours(stats.year_hours) + " <small>/ 2344:00</small>");
        setHtml("#att_week_avg", formatHours(stats.avg_week) + " <small>/ 08:00</small>");
        setHtml("#att_month_avg", formatHours(stats.avg_month) + " <small>/ 08:00</small>");
        setHtml("#att_year_avg", formatHours(stats.avg_year) + " <small>/ 08:00</small>");

        const dateEl = this.$1("#att_current_date");
        if (dateEl) dateEl.textContent = this.nowDisplay();

        const todayHours = stats.today_hours || 0;
        const hoursEl = this.$1("#att_today_hours");
        if (hoursEl) hoursEl.textContent = formatHours(todayHours);

        // Daily Attendance Timeline & Productive Hours metrics
        const totalEl = this.$1("#att_timeline_total");
        if (totalEl) totalEl.textContent = formatHours(stats.today_hours || 0);

        const prodEl = this.$1("#att_timeline_productive");
        if (prodEl) prodEl.textContent = formatHours(stats.today_productive || 0);

        const extraEl = this.$1("#att_timeline_extratime");
        if (extraEl) extraEl.textContent = formatHours(stats.today_extratime || 0);

        // Render timeline bar segments (07:00 AM to 11:00 PM => 16.0 hours span)
        const trackEl = this.$1("#att_timeline_track");
        if (trackEl) {
            trackEl.innerHTML = "";
            const intervals = stats.today_intervals || [];
            intervals.forEach((inv) => {
                const startH = Math.max(7.0, Math.min(23.0, inv.in_hour_float));
                const endH = Math.max(7.0, Math.min(23.0, inv.out_hour_float));
                if (endH >= startH) {
                    const leftPct = ((startH - 7.0) / 16.0) * 100;
                    const widthPct = Math.max(((endH - startH) / 16.0) * 100, 0.8);
                    const activeCls = inv.is_current ? " active-session" : "";
                    const tooltip = `${inv.in_str} - ${inv.out_str} (${inv.duration_str})`;
                    trackEl.insertAdjacentHTML("beforeend",
                        `<div class="att-timeline-segment${activeCls}" style="left: ${leftPct.toFixed(2)}%; width: ${widthPct.toFixed(2)}%;" title="${tooltip}"></div>`
                    );
                }
            });
        }

        const pct = Math.min((todayHours / 8.0) * 100, 100);
        const circle = this.$1(".progress");
        if (circle) {
            const radius = circle.r.baseVal.value;
            const circumference = radius * 2 * Math.PI;
            const offset = circumference - (pct / 100) * circumference;
            circle.style.strokeDashoffset = offset;
        }

        const employee = this.state.employee || {};
        const toggleBtn = this.$1("#btn_attendance_toggle");
        const btnIcon = this.$1("#att_btn_icon");
        const btnText = this.$1("#att_btn_text");
        const punchEl = this.$1("#att_punch_status");

        if (employee.attendance_state === "checked_in") {
            const checkInTime = employee.last_check_in ? this.fmtLocalTimeAMPM(employee.last_check_in) : "";
            const statusHtml = checkInTime
                ? '<span class="status-active"><i class="fa fa-dot-circle-o mr-1"></i> Checked In at ' + checkInTime + "</span>"
                : '<span class="status-active"><i class="fa fa-dot-circle-o mr-1"></i> Checked In</span>';
            if (punchEl) punchEl.innerHTML = statusHtml;

            const noticeEl = this.$1("#att_biotime_notice");
            if (noticeEl) noticeEl.style.display = "none";

            if (toggleBtn) {
                toggleBtn.disabled = false;
                toggleBtn.className = "att-btn-toggle att-btn-checkout";
            }
            if (btnIcon) btnIcon.className = "fa fa-sign-out mr-2";
            if (btnText) btnText.textContent = "Check Out";

            if (this._attendanceTimer) clearInterval(this._attendanceTimer);
            const checkInDate = employee.last_check_in ? this.parseOdooUtc(employee.last_check_in) : new Date();

            const loadTime = new Date();
            const sessionSecsAtLoad = checkInDate ? Math.max(0, Math.floor((loadTime.getTime() - checkInDate.getTime()) / 1000)) : 0;
            const priorCompletedSecs = Math.max(0, Math.round((stats.today_hours || 0) * 3600) - sessionSecsAtLoad);

            this._attendanceTimer = setInterval(() => {
                const now = new Date();
                const dEl = this.$1("#att_current_date");
                if (dEl) dEl.textContent = this.nowDisplay();

                let totalSecs = checkInDate ? Math.floor((now.getTime() - checkInDate.getTime()) / 1000) : 0;
                if (totalSecs < 0) totalSecs = 0;
                const h = Math.floor(totalSecs / 3600);
                const m = Math.floor((totalSecs % 3600) / 60);
                const s = totalSecs % 60;
                const formattedTime = this._pad(h) + ":" + this._pad(m) + ":" + this._pad(s);
                const hEl = this.$1("#att_today_hours");
                if (hEl) hEl.textContent = formattedTime;

                // Live update timeline active session and metrics
                const liveTotalSecs = priorCompletedSecs + totalSecs;
                const liveTotalHours = liveTotalSecs / 3600.0;
                const tEl = this.$1("#att_timeline_total");
                if (tEl) tEl.textContent = formatHours(liveTotalHours);
                const pEl = this.$1("#att_timeline_productive");
                if (pEl) pEl.textContent = formatHours(Math.min(liveTotalHours, 8.0));
                const eEl = this.$1("#att_timeline_extratime");
                if (eEl) eEl.textContent = formatHours(Math.max(0.0, liveTotalHours - 8.0));

                let activeSeg = this.$1(".att-timeline-segment.active-session");
                const currentHourFloat = now.getHours() + now.getMinutes() / 60.0 + now.getSeconds() / 3600.0;
                const checkInHourFloat = checkInDate.getHours() + checkInDate.getMinutes() / 60.0 + checkInDate.getSeconds() / 3600.0;
                const startH = Math.max(7.0, Math.min(23.0, checkInHourFloat));
                const endH = Math.max(7.0, Math.min(23.0, currentHourFloat));
                if (endH >= startH) {
                    const leftPct = ((startH - 7.0) / 16.0) * 100;
                    const widthPct = Math.max(((endH - startH) / 16.0) * 100, 0.8);
                    if (activeSeg) {
                        activeSeg.style.left = leftPct.toFixed(2) + "%";
                        activeSeg.style.width = widthPct.toFixed(2) + "%";
                    } else if (trackEl) {
                        trackEl.insertAdjacentHTML("beforeend",
                            `<div class="att-timeline-segment active-session" style="left: ${leftPct.toFixed(2)}%; width: ${widthPct.toFixed(2)}%;" title="Active Session"></div>`
                        );
                    }
                }

                const c = this.$1(".progress");
                if (c && !c.classList.contains("active-timer")) {
                    c.classList.add("active-timer");
                    c.style.strokeDashoffset = "";
                }
            }, 1000);
        } else {
            if (punchEl) punchEl.innerHTML = '<span class="status-inactive"><i class="fa fa-circle-o mr-1"></i> Not Checked In</span>';

            const noticeEl = this.$1("#att_biotime_notice");
            if (noticeEl) noticeEl.style.display = "block";

            if (toggleBtn) {
                toggleBtn.disabled = false;
                toggleBtn.className = "att-btn-toggle att-btn-checkin";
            }
            if (btnIcon) btnIcon.className = "fa fa-sign-in mr-2";
            if (btnText) btnText.textContent = "Check In";

            if (this._attendanceTimer) clearInterval(this._attendanceTimer);
            const hEl = this.$1("#att_today_hours");
            if (hEl) {
                hEl.textContent = stats.today_hours ? formatHours(stats.today_hours) + ":00" : "00:00:00";
            }

            const c = this.$1(".progress");
            if (c) {
                c.classList.remove("active-timer");
                const pct = Math.min(((stats.today_hours || 0) / 8.0) * 100, 100);
                const radius = c.r.baseVal.value;
                const circumference = radius * 2 * Math.PI;
                const offset = circumference - (pct / 100) * circumference;
                c.style.strokeDashoffset = offset;
            }
            this._attendanceTimer = setInterval(() => {
                const dEl = this.$1("#att_current_date");
                if (dEl) dEl.textContent = this.nowDisplay();
            }, 1000);
        }

        const logTbody = this.$1("#att_last_7_days_tbody");
        if (logTbody) {
            logTbody.innerHTML = "";
            if (stats.attendance_log && stats.attendance_log.length > 0) {
                stats.attendance_log.forEach((log) => {
                    const rStr = (log.remarks || "").trim();
                    const rUpper = rStr.toUpperCase();
                    const rLower = rStr.toLowerCase();

                    let isLate = false;
                    let isEarly = false;
                    let isAbsent = false;

                    if (rUpper.includes("LATE: Y") || (!rUpper.includes("LATE: N") && rLower.includes("late"))) {
                        isLate = true;
                    }

                    if (rUpper.includes("EARLY: Y") || (!rUpper.includes("EARLY: N") && rLower.includes("early"))) {
                        isEarly = true;
                    }

                    if (rLower.includes("absent") || rLower.includes("miss")) {
                        isAbsent = true;
                    }

                    let remarkBadge = "";
                    if (isAbsent) {
                        remarkBadge = `<span class="att-remark-badge remark-absent"><i class="fa fa-times-circle"/>Absent</span>`;
                    } else if (isLate && isEarly) {
                        remarkBadge = `<span class="att-remark-badge remark-late-early"><i class="fa fa-exclamation-triangle"/>Late &amp; Early</span>`;
                    } else if (isLate) {
                        remarkBadge = `<span class="att-remark-badge remark-late"><i class="fa fa-clock-o"/>Late</span>`;
                    } else if (isEarly) {
                        remarkBadge = `<span class="att-remark-badge remark-early"><i class="fa fa-sign-out"/>Early Out</span>`;
                    } else if (rUpper.includes("LATE: N") || rLower.includes("on time") || rLower.includes("present") || rLower.includes("ok") || !rStr) {
                        remarkBadge = `<span class="att-remark-badge remark-ontime"><i class="fa fa-check-circle"/>On Time</span>`;
                    } else {
                        remarkBadge = `<span class="att-remark-badge remark-default">${this.escapeHtml(rStr)}</span>`;
                    }

                    const inTimeDisplay = log.in_time && log.in_time !== "—" && log.in_time !== "-"
                        ? `<span class="att-time-pill in-time"><i class="fa fa-sign-in"/>${this.escapeHtml(log.in_time)}</span>`
                        : `<span class="att-time-empty">—</span>`;

                    const outTimeDisplay = log.out_time && log.out_time !== "—" && log.out_time !== "-"
                        ? `<span class="att-time-pill out-time"><i class="fa fa-sign-out"/>${this.escapeHtml(log.out_time)}</span>`
                        : `<span class="att-time-pill in-progress"><i class="fa fa-clock-o"/>In Progress</span>`;

                    logTbody.insertAdjacentHTML("beforeend", `
                        <tr>
                            <td class="att-cell-date">${this.escapeHtml(log.date_str)}</td>
                            <td><span class="att-day-badge">${this.escapeHtml(log.day_str)}</span></td>
                            <td>${inTimeDisplay}</td>
                            <td>${outTimeDisplay}</td>
                            <td>${remarkBadge}</td>
                        </tr>
                    `);
                });
            } else {
                logTbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted" style="padding:24px; font-size:13.5px;">No recent attendance found.</td></tr>';
            }
        }

        const reqTbody = this.$1("#att_my_requests_tbody");
        if (reqTbody) {
            reqTbody.innerHTML = "";
            if (stats.requests_log && stats.requests_log.length > 0) {
                stats.requests_log.forEach((req) => {
                    const st = (req.status || "").toLowerCase();
                    let stBadge = `<span class="att-status-badge status-draft">${this.escapeHtml(req.status)}</span>`;
                    if (st.includes("approved") || st.includes("validate")) {
                        stBadge = `<span class="att-status-badge status-approved"><i class="fa fa-check-circle"/>Approved</span>`;
                    } else if (st.includes("approve") || st.includes("confirm") || st.includes("pending")) {
                        stBadge = `<span class="att-status-badge status-pending"><i class="fa fa-clock-o"/>To Approve</span>`;
                    } else if (st.includes("refused") || st.includes("reject")) {
                        stBadge = `<span class="att-status-badge status-refused"><i class="fa fa-times-circle"/>Refused</span>`;
                    } else if (st.includes("draft")) {
                        stBadge = `<span class="att-status-badge status-draft">Draft</span>`;
                    }

                    const tName = (req.type || "").trim();
                    const paletteIdx = this._getTypePaletteIndex(tName, req.color || req.type_id);
                    const iconClass = this._getTypeIcon(tName);
                    const typeBadge = `<span class="att-req-type-pill palette-${paletteIdx}"><i class="fa ${iconClass}"/>${this.escapeHtml(tName || 'Request')}</span>`;

                    reqTbody.insertAdjacentHTML("beforeend", `
                        <tr>
                            <td>${typeBadge}</td>
                            <td class="att-cell-date">${this.escapeHtml(req.day)}</td>
                            <td style="color:#475569; max-width:200px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:13.5px;" title="${this.escapeHtml(req.reason)}">${this.escapeHtml(req.reason || '—')}</td>
                            <td>${stBadge}</td>
                        </tr>
                    `);
                });
            } else {
                reqTbody.innerHTML = '<tr><td colspan="4" class="text-center text-muted" style="padding:24px; font-size:13.5px;">No pending requests.</td></tr>';
            }
        }
    }

    // ===== Leaves =====
    // FIX (v18 runtime error): `ir.model.data.xmlid_to_res_id` is not
    // publicly RPC-callable in modern Odoo - the actual implementation is
    // the private `_xmlid_to_res_model_res_id` (underscore-prefixed,
    // blocked from RPC by design; confirmed via the actual server
    // traceback: AttributeError, method does not exist). There is no
    // public RPC replacement for resolving a view id by xmlid, so this
    // now just omits the view id entirely and lets Odoo pick hr.leave's
    // default form view, which is the standard modern pattern for a
    // simple "open this record's form" action.
    // ===== Custom Time Off Request Modal =====
    _fmtFloatHourLabel(val) {
        const totalMins = Math.round(val * 60);
        const h24 = Math.floor(totalMins / 60) % 24;
        const mins = totalMins % 60;
        const ampm = h24 >= 12 ? "PM" : "AM";
        let h12 = h24 % 12;
        if (h12 === 0) h12 = 12;
        return `${this._pad(h12)}:${this._pad(mins)} ${ampm}`;
    }

    _populateLeaveHourSelects(defaultFrom = 9.0, defaultTo = 17.0) {
        const fromSel = this.$1("#lr_modal_hour_from");
        const toSel = this.$1("#lr_modal_hour_to");
        if (!fromSel || !toSel) return;

        let fromHtml = "";
        let toHtml = "";
        for (let h = 0; h <= 23.5; h += 0.5) {
            const label = this._fmtFloatHourLabel(h);
            fromHtml += `<option value="${h}">${label}</option>`;
            toHtml += `<option value="${h}">${label}</option>`;
        }
        toHtml += `<option value="24">12:00 AM (End of Day)</option>`;
        fromSel.innerHTML = fromHtml;
        toSel.innerHTML = toHtml;

        const snapHalf = (v) => Math.round((parseFloat(v) || 0) * 2) / 2;
        fromSel.value = String(snapHalf(defaultFrom));
        toSel.value = String(snapHalf(defaultTo));
    }

    _getLeaveModalUnitMode() {
        const checked = this.$1('input[name="lr_unit_mode"]:checked');
        return checked ? checked.value : "day";
    }

    _syncLeaveModalModeUI() {
        const mode = this._getLeaveModalUnitMode();
        const fromLabel = this.$1("#lr_modal_date_from_label");
        const dateToCol = this.$1("#lr_modal_date_to_col");
        const periodCol = this.$1("#lr_modal_period_col");
        const hoursRow = this.$1("#lr_modal_hours_row");
        const dateFromCol = this.$1("#lr_modal_date_from_col");

        if (mode === "half_day") {
            if (fromLabel) fromLabel.innerHTML = 'Date <span class="text-danger">*</span>';
            if (dateFromCol) dateFromCol.className = "col-md-6 form-group mb-3";
            if (dateToCol) dateToCol.style.display = "none";
            if (periodCol) periodCol.style.display = "";
            if (hoursRow) hoursRow.style.display = "none";
        } else if (mode === "hour") {
            if (fromLabel) fromLabel.innerHTML = 'Date <span class="text-danger">*</span>';
            if (dateFromCol) dateFromCol.className = "col-md-12 form-group mb-3";
            if (dateToCol) dateToCol.style.display = "none";
            if (periodCol) periodCol.style.display = "none";
            if (hoursRow) hoursRow.style.display = "";
        } else {
            if (fromLabel) fromLabel.innerHTML = 'From Date <span class="text-danger">*</span>';
            if (dateFromCol) dateFromCol.className = "col-md-6 form-group mb-3";
            if (dateToCol) dateToCol.style.display = "";
            if (periodCol) periodCol.style.display = "none";
            if (hoursRow) hoursRow.style.display = "none";
        }
    }

    _populateLeaveTypeOptions(leaveTypes, preserveValue = "") {
        const selectEl = this.$1("#lr_modal_leave_type");
        if (!selectEl) return;

        this.leaveModalTypesMap = {};
        let html = '<option value="">-- Select Time Off Type --</option>';
        (leaveTypes || []).forEach((lt) => {
            this.leaveModalTypesMap[String(lt.id)] = lt;
            html += `<option value="${lt.id}">${this.escapeHtml(lt.display_name || lt.name)}</option>`;
        });
        selectEl.innerHTML = html;

        if (preserveValue && this.leaveModalTypesMap[String(preserveValue)]) {
            selectEl.value = String(preserveValue);
        } else {
            selectEl.value = "";
        }
    }

    async onRequestLeave() {
        this.leaveModalAttachments = [];
        this.leaveModalTypesMap = {};
        this.leaveModalDocRequired = false;
        this._leaveModalLoadedYear = null;

        const form = this.$1("#form_request_leave");
        if (form) form.reset();

        const selectEl = this.$1("#lr_modal_leave_type");
        if (selectEl) {
            selectEl.innerHTML = '<option value="">Loading time off types...</option>';
            selectEl.value = "";
        }
        const badgeEl = this.$1("#lr_modal_balance_badge");
        if (badgeEl) badgeEl.style.display = "none";
        const unitWrap = this.$1("#lr_modal_unit_wrap");
        if (unitWrap) unitWrap.style.display = "none";
        const dayRadio = this.$1('input[name="lr_unit_mode"][value="day"]');
        if (dayRadio) dayRadio.checked = true;
        this._syncLeaveModalModeUI();

        const durEl = this.$1("#lr_modal_duration_display");
        if (durEl) durEl.textContent = "--";
        const swAlert = this.$1("#lr_modal_sandwich_alert");
        if (swAlert) swAlert.style.display = "none";
        const swToggleWrap = this.$1("#lr_modal_sandwich_toggle_wrap");
        if (swToggleWrap) swToggleWrap.style.display = "none";
        const swCheckbox = this.$1("#lr_modal_sandwich_rule");
        if (swCheckbox) swCheckbox.checked = true;

        const attWrap = this.$1("#lr_modal_attachment_wrap");
        if (attWrap) attWrap.style.display = "none";
        const attList = this.$1("#lr_modal_attachment_list");
        if (attList) attList.innerHTML = "";
        const reqStar = this.$1("#lr_modal_doc_req_star");
        if (reqStar) reqStar.style.display = "none";

        this._openModal("#requestLeaveModal");

        try {
            const res = await this.orm.call("hr.employee", "get_leave_request_form_data", []);
            if (!res || res.status !== "success") {
                this.notification.add((res && res.message) || "Failed to load leave form data.", { title: "Error", type: "danger" });
                return;
            }

            const dateFromEl = this.$1("#lr_modal_date_from");
            const dateToEl = this.$1("#lr_modal_date_to");
            if (dateFromEl) dateFromEl.value = res.today || "";
            if (dateToEl) dateToEl.value = res.today || "";
            this._leaveModalLoadedYear = (res.today || "").slice(0, 4);

            this._populateLeaveHourSelects(res.default_hour_from, res.default_hour_to);
            if (swToggleWrap && res.is_hr_manager && res.has_sandwich_module) {
                swToggleWrap.style.display = "";
            }
            // Populate dropdown with NO Time Off Type selected by default
            this._populateLeaveTypeOptions(res.leave_types, "");
        } catch (err) {
            this.notification.add("Unable to load Time Off Types.", { title: "Error", type: "danger" });
        }
    }

    onLeaveModalTypeChange() {
        const selectEl = this.$1("#lr_modal_leave_type");
        const val = selectEl ? selectEl.value : "";
        const lt = val ? this.leaveModalTypesMap[val] : null;

        const badgeEl = this.$1("#lr_modal_balance_badge");
        const unitWrap = this.$1("#lr_modal_unit_wrap");
        const optHalf = this.$1("#lr_modal_opt_half_day");
        const optHours = this.$1("#lr_modal_opt_hours");
        const attWrap = this.$1("#lr_modal_attachment_wrap");
        const reqStar = this.$1("#lr_modal_doc_req_star");

        if (!lt) {
            if (badgeEl) badgeEl.style.display = "none";
            if (unitWrap) unitWrap.style.display = "none";
            const dayRadio = this.$1('input[name="lr_unit_mode"][value="day"]');
            if (dayRadio) dayRadio.checked = true;
            this._syncLeaveModalModeUI();
            if (attWrap) attWrap.style.display = "none";
            if (reqStar) reqStar.style.display = "none";
            const durEl = this.$1("#lr_modal_duration_display");
            if (durEl) durEl.textContent = "--";
            const swAlert = this.$1("#lr_modal_sandwich_alert");
            if (swAlert) swAlert.style.display = "none";
            this.leaveModalDocRequired = false;
            return;
        }

        if (badgeEl) {
            if (lt.requires_allocation !== "no") {
                const unitLabel = lt.request_unit === "hour" ? "hrs" : "days";
                badgeEl.textContent = `Balance: ${lt.remaining_leaves} / ${lt.max_leaves} ${unitLabel}`;
            } else {
                badgeEl.textContent = "No allocation limit";
            }
            badgeEl.style.display = "inline-block";
        }

        if (lt.request_unit === "half_day") {
            if (unitWrap) unitWrap.style.display = "";
            if (optHalf) optHalf.style.display = "flex";
            if (optHours) optHours.style.display = "none";
            if (this._getLeaveModalUnitMode() === "hour") {
                const dayRadio = this.$1('input[name="lr_unit_mode"][value="day"]');
                if (dayRadio) dayRadio.checked = true;
            }
        } else if (lt.request_unit === "hour") {
            if (unitWrap) unitWrap.style.display = "";
            if (optHalf) optHalf.style.display = "flex";
            if (optHours) optHours.style.display = "flex";
        } else {
            if (unitWrap) unitWrap.style.display = "none";
            const dayRadio = this.$1('input[name="lr_unit_mode"][value="day"]');
            if (dayRadio) dayRadio.checked = true;
        }

        this._syncLeaveModalModeUI();
        if (attWrap) {
            attWrap.style.display = (lt.support_document || lt.enable_sick_leave_doc) ? "" : "none";
        }
        this._refreshLeaveDurationPreview();
    }

    async onLeaveModalFieldChange(ev) {
        const target = ev.target;
        if (target && target.name === "lr_unit_mode") {
            this._syncLeaveModalModeUI();
        }
        const dateFromEl = this.$1("#lr_modal_date_from");
        const dateToEl = this.$1("#lr_modal_date_to");
        if (target && target.id === "lr_modal_date_from" && dateFromEl && dateToEl) {
            if (dateToEl.value && dateFromEl.value && dateToEl.value < dateFromEl.value) {
                dateToEl.value = dateFromEl.value;
            }
            const newYear = (dateFromEl.value || "").slice(0, 4);
            if (newYear && newYear.length === 4 && newYear !== this._leaveModalLoadedYear) {
                this._leaveModalLoadedYear = newYear;
                const selectEl = this.$1("#lr_modal_leave_type");
                const currentVal = selectEl ? selectEl.value : "";
                const res = await this.orm.call("hr.employee", "get_leave_request_form_data", [
                    dateFromEl.value,
                    (dateToEl && dateToEl.value) || dateFromEl.value,
                ]);
                if (res && res.status === "success") {
                    this._populateLeaveTypeOptions(res.leave_types, currentVal);
                    this.onLeaveModalTypeChange();
                    return;
                }
            }
        }
        this._refreshLeaveDurationPreview();
    }

    _collectLeaveModalPayload() {
        const selectEl = this.$1("#lr_modal_leave_type");
        const dateFromEl = this.$1("#lr_modal_date_from");
        const dateToEl = this.$1("#lr_modal_date_to");
        const periodEl = this.$1("#lr_modal_date_period");
        const hourFromEl = this.$1("#lr_modal_hour_from");
        const hourToEl = this.$1("#lr_modal_hour_to");
        const swEl = this.$1("#lr_modal_sandwich_rule");
        const reasonEl = this.$1("#lr_modal_reason");

        return {
            holiday_status_id: selectEl && selectEl.value ? parseInt(selectEl.value, 10) : false,
            unit_mode: this._getLeaveModalUnitMode(),
            request_date_from: dateFromEl ? dateFromEl.value : false,
            request_date_to: dateToEl ? dateToEl.value : false,
            request_date_from_period: periodEl ? periodEl.value : "am",
            request_hour_from: hourFromEl ? parseFloat(hourFromEl.value) : 9.0,
            request_hour_to: hourToEl ? parseFloat(hourToEl.value) : 17.0,
            hr_consider_sandwich_rule: swEl ? swEl.checked : true,
            reason: reasonEl ? reasonEl.value : "",
            attachments: this.leaveModalAttachments || [],
        };
    }

    async _refreshLeaveDurationPreview() {
        const payload = this._collectLeaveModalPayload();
        const durEl = this.$1("#lr_modal_duration_display");
        const swAlert = this.$1("#lr_modal_sandwich_alert");
        const attWrap = this.$1("#lr_modal_attachment_wrap");
        const reqStar = this.$1("#lr_modal_doc_req_star");

        if (!payload.holiday_status_id || !payload.request_date_from) {
            if (durEl) durEl.textContent = "--";
            if (swAlert) swAlert.style.display = "none";
            return;
        }

        if (durEl) durEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "preview_leave_duration", [payload]);
            if (res && res.status === "success") {
                if (durEl) durEl.textContent = res.duration_display || "--";
                if (swAlert) swAlert.style.display = res.sandwich_applied ? "" : "none";
                if (attWrap && res.show_doc_upload) attWrap.style.display = "";
                this.leaveModalDocRequired = Boolean(res.doc_required);
                if (reqStar) reqStar.style.display = this.leaveModalDocRequired ? "inline" : "none";
            } else {
                if (durEl) durEl.textContent = "--";
                if (swAlert) swAlert.style.display = "none";
            }
        } catch (e) {
            if (durEl) durEl.textContent = "--";
        }
    }

    onLeaveModalFileChange(ev) {
        const files = ev.target.files ? Array.from(ev.target.files) : [];
        if (!files.length) return;

        files.forEach((file) => {
            const reader = new FileReader();
            reader.onload = (e) => {
                const base64Data = (e.target.result || "").split(",")[1];
                if (base64Data) {
                    this.leaveModalAttachments = this.leaveModalAttachments || [];
                    this.leaveModalAttachments.push({
                        name: file.name,
                        mimetype: file.type || "application/octet-stream",
                        datas: base64Data,
                    });
                    this._renderLeaveModalAttachments();
                }
            };
            reader.readAsDataURL(file);
        });
        ev.target.value = "";
    }

    _renderLeaveModalAttachments() {
        const listEl = this.$1("#lr_modal_attachment_list");
        if (!listEl) return;
        const files = this.leaveModalAttachments || [];
        if (!files.length) {
            listEl.innerHTML = "";
            return;
        }
        listEl.innerHTML = files.map((f, idx) => `
            <span class="d-inline-flex align-items-center px-2 py-1" style="background: #eff6ff; border: 1px solid #bfdbfe; color: #1e3a8a; border-radius: 6px; font-size: 0.8rem; gap: 6px;">
                <i class="fa fa-paperclip"></i>
                <span>${this.escapeHtml(f.name)}</span>
                <button type="button" class="btn-remove-lr-file" data-index="${idx}" style="background: transparent; border: none; color: #dc2626; font-weight: 700; padding: 0 2px; cursor: pointer; line-height: 1;">&times;</button>
            </span>
        `).join("");
    }

    onRemoveLeaveAttachmentClick(ev, matchEl) {
        ev.preventDefault();
        const idx = parseInt(matchEl.dataset.index, 10);
        if (!isNaN(idx) && this.leaveModalAttachments) {
            this.leaveModalAttachments.splice(idx, 1);
            this._renderLeaveModalAttachments();
        }
    }

    async onSubmitLeaveRequestClick() {
        const payload = this._collectLeaveModalPayload();

        if (!payload.holiday_status_id) {
            this.notification.add("Please select a Time Off Type.", { title: "Validation", type: "danger" });
            return;
        }
        if (!payload.request_date_from) {
            this.notification.add("Please select a valid Start Date.", { title: "Validation", type: "danger" });
            return;
        }
        if (payload.unit_mode === "day" && (!payload.request_date_to || payload.request_date_to < payload.request_date_from)) {
            this.notification.add("End Date cannot be earlier than Start Date.", { title: "Validation", type: "danger" });
            return;
        }
        if (payload.unit_mode === "hour" && payload.request_hour_to <= payload.request_hour_from) {
            this.notification.add("'To Hour' must be greater than 'From Hour'.", { title: "Validation", type: "danger" });
            return;
        }
        if (this.leaveModalDocRequired && (!payload.attachments || payload.attachments.length === 0)) {
            this.notification.add("Supporting medical document is required for this leave request.", { title: "Validation", type: "danger" });
            return;
        }

        const btn = this.$1("#btn_submit_leave_request");
        if (btn) {
            btn.setAttribute("disabled", "disabled");
            btn.innerHTML = '<i class="fa fa-spinner fa-spin mr-1"></i> Saving...';
        }

        try {
            const result = await this.orm.call("hr.employee", "submit_my_leave_request", [payload]);
            if (result && result.status === "success") {
                if (this.state.employee && Array.isArray(result.leave_balances)) {
                    this.state.employee.leave_balances = result.leave_balances;
                }
                this._closeModal("#requestLeaveModal");
                this.notification.add("Time Off Request submitted successfully!", { title: "Success", type: "success" });
                this.renderLeaveDashboard();
            } else {
                this.notification.add((result && result.message) || "Could not submit Time Off Request.", { title: "Error", type: "danger" });
            }
        } catch (err) {
            this.notification.add("An unexpected error occurred while submitting the leave request.", { title: "Error", type: "danger" });
        } finally {
            if (btn) {
                btn.removeAttribute("disabled");
                btn.innerHTML = '<i class="fa fa-check mr-1"></i> Save Request';
            }
        }
    }

    async onViewLeave(ev, matchEl) {
        const leaveId = parseInt(matchEl.dataset.id, 10);
        if (!leaveId) return;
        this.action.doAction({
            name: "Time Off Details",
            type: "ir.actions.act_window",
            res_model: "hr.leave",
            res_id: leaveId,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                this.renderLeaveDashboard();
            }
        });
    }

    async renderLeaveDashboard() {
        const cardsContainer = this.$1("#leave_balance_cards");
        const historyContainer = this.$1("#leave_history_tbody");
        if (cardsContainer) cardsContainer.innerHTML = "<p>Loading balances...</p>";
        if (historyContainer) historyContainer.innerHTML = '<tr><td colspan="8" class="text-center">Loading history...</td></tr>';

        // Fetch leave types (kept for parity with the original call, which
        // fetched them but only used self.login_employee.leave_balances -
        // ported as-is; the leave types result itself is unused here too).
        await this.orm.searchRead("hr.leave.type", [], ["name", "id"]);

        const balances = (this.state.employee && this.state.employee.leave_balances) || [];
        let gridHtml = '<div class="row">';
        if (balances.length === 0) {
            gridHtml += '<div class="col-12"><div class="no-data">No leave balances found.</div></div>';
        } else {
            const icons = ["fa-calendar-check-o", "fa-briefcase", "fa-medkit", "fa-plane", "fa-user-md", "fa-clock-o"];
            const colors = ["#f39c12", "#34495e", "#2980b9", "#8e44ad", "#e74c3c", "#16a085"];
            balances.forEach((b, idx) => {
                const total = b.max_leaves || 0;
                const used = b.leaves_taken || 0;
                const remaining = b.remaining_leaves || 0;
                const icon = icons[idx % icons.length];
                const color = colors[idx % colors.length];
                const pct = total > 0 ? (used / total) * 100 : 0;
                gridHtml += `
                    <div class="col-12 col-md-6 col-lg-4 mb-4">
                        <div class="leave-stat-card">
                            <div class="leave-stat-header">
                                <div class="leave-stat-icon" style="background-color: ${color}15; color: ${color};">
                                    <i class="fa ${icon}"></i>
                                </div>
                                <div class="leave-stat-title-wrap">
                                    <h4 class="leave-stat-title">${b.name}</h4>
                                    <div class="leave-stat-remaining" style="color: ${color};">
                                        <strong>${remaining}</strong> <span>Days Remaining</span>
                                    </div>
                                </div>
                            </div>
                            <div class="leave-stat-progress">
                                <div class="progress" style="height: 6px; border-radius: 3px; background-color: #f1f5f9;">
                                    <div class="progress-bar" role="progressbar" style="width: ${pct}%; background-color: ${color}; border-radius: 3px;"></div>
                                </div>
                            </div>
                            <div class="leave-stat-details">
                                <div class="detail-item">
                                    <span class="detail-label">Allocated</span>
                                    <span class="detail-value">${total}</span>
                                </div>
                                <div class="detail-divider"></div>
                                <div class="detail-item">
                                    <span class="detail-label">Used</span>
                                    <span class="detail-value">${used}</span>
                                </div>
                            </div>
                        </div>
                    </div>
                `;
            });
        }
        gridHtml += "</div>";
        if (cardsContainer) cardsContainer.innerHTML = gridHtml;

        const leaves = await this.orm.searchRead(
            "hr.leave",
            [["employee_id", "=", this.state.employee.id]],
            ["holiday_status_id", "date_from", "date_to", "number_of_days", "state", "name"]
        );
        this.leaveHistoryData = leaves;
        this.currentLeaveHistoryPage = 1;
        this._renderLeaveHistoryPage();
    }

    _renderLeaveHistoryPage() {
        const historyContainer = this.$1("#leave_history_tbody");
        const paginationContainer = this.$1("#leave_history_pagination");
        const infoEl = this.$1("#leave_history_pagination_info");
        if (!historyContainer) return;

        if (!this.leaveHistoryData || this.leaveHistoryData.length === 0) {
            historyContainer.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 20px;">No leave history found.</td></tr>';
            if (paginationContainer) paginationContainer.innerHTML = "";
            if (infoEl) infoEl.textContent = "";
            return;
        }

        const pageSize = 10;
        const totalRecords = this.leaveHistoryData.length;
        const totalPages = Math.ceil(totalRecords / pageSize);
        const currentPage = this.currentLeaveHistoryPage;
        const startIdx = (currentPage - 1) * pageSize;
        const endIdx = Math.min(startIdx + pageSize, totalRecords);
        const pageData = this.leaveHistoryData.slice(startIdx, endIdx);

        let html = "";
        pageData.forEach((l, i) => {
            html += `<tr>
                <td>${startIdx + i + 1}</td>
                <td>${l.date_from ? this.fmtYmd(l.date_from) : "-"}</td>
                <td>${l.date_from} to ${l.date_to}</td>
                <td>${l.number_of_days} Days</td>
                <td>${l.holiday_status_id ? l.holiday_status_id[1] : "-"}</td>
                <td>${l.name || "-"}</td>
                <td>${this.getLeaveStateBadge(l.state)}</td>
                <td><button class="btn btn-sm btn-success btn-view-leave" data-id="${l.id}">View</button></td>
            </tr>`;
        });
        historyContainer.innerHTML = html;

        if (infoEl) {
            infoEl.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${totalRecords} entries`;
        }

        this._renderSimplePagination(
            "#leave_history_pagination",
            "leave-history-page-btn",
            currentPage,
            totalPages
        );
    }

    onLeaveHistoryPageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil((this.leaveHistoryData || []).length / 10);
        if (page === "prev") {
            if (this.currentLeaveHistoryPage > 1) this.currentLeaveHistoryPage--;
        } else if (page === "next") {
            if (this.currentLeaveHistoryPage < totalPages) this.currentLeaveHistoryPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum) && pageNum >= 1 && pageNum <= totalPages) {
                this.currentLeaveHistoryPage = pageNum;
            }
        }
        this._renderLeaveHistoryPage();
    }

    // ===== Holidays =====
    async renderHolidays() {
        const container = this.$1("#holidays_list_container");
        if (container) container.innerHTML = '<div class="text-center p-5"><i class="fa fa-circle-o-notch fa-spin fa-3x text-primary"></i></div>';

        const leaves = await this.orm.call("hr.employee", "get_employee_holidays", []);
        if (!container) return;
        if (!leaves || leaves.length === 0) {
            container.innerHTML = '<div class="alert alert-info text-center m-4">No holidays found.</div>';
            return;
        }
        let html = '<div class="row">';
        leaves.forEach((l) => {
            const startDate = l.date_from ? this.fmtLocalDateTime(l.date_from) : "-";
            const endDate = l.date_to ? this.fmtLocalDateTime(l.date_to) : "-";
            const dateDisplay = startDate !== endDate ? startDate + " - " + endDate : startDate;
            html += `
                <div class="col-md-4 mb-4">
                    <div class="holiday-card" style="background: #fff; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); padding: 20px; border-top: 4px solid #16a085;">
                        <div class="d-flex justify-content-between align-items-center mb-3">
                            <h4 style="margin: 0; color: #2c3e50; font-weight: 600;">${l.name || "Public Holiday"}</h4>
                            <div style="background: #e8f8f5; color: #16a085; padding: 5px 10px; border-radius: 20px; font-size: 0.8rem; font-weight: bold;">
                                <i class="fa fa-calendar"></i> Holiday
                            </div>
                        </div>
                        <div style="color: #7f8c8d; font-size: 0.95rem;">
                            <i class="fa fa-clock-o mr-2"></i> ${dateDisplay}
                        </div>
                    </div>
                </div>
            `;
        });
        html += "</div>";
        container.innerHTML = html;
    }

    // ===== Manual Attendance (self-service request + history) =====
    async renderManualAttendance() {
        const data = await this.orm.call("hr.employee", "get_manual_attendance_data", []);
        const select = this.$1("#reg_category_select");
        if (select) {
            select.innerHTML = '<option value="">Select Type...</option>';
            if (data.categories) {
                data.categories.forEach((cat) => {
                    const opt = document.createElement("option");
                    opt.value = cat.id;
                    opt.textContent = cat.name;
                    select.appendChild(opt);
                });
            }
        }
        const locSelect = this.$1("#reg_location_select");
        if (locSelect) {
            locSelect.innerHTML = '<option value="">Select Location...</option>';
            if (data.locations) {
                data.locations.forEach((loc) => {
                    const opt = document.createElement("option");
                    opt.value = loc.id;
                    opt.textContent = loc.name;
                    locSelect.appendChild(opt);
                });
            }
        }
        this.manualAttendanceData = data.history || [];
        this.manualAttendanceCurrentPage = 1;
        this.manualAttendancePerPage = 10;
        this._renderManualAttendancePage();
    }

    _renderManualAttendancePage() {
        const tbody = this.$1("#manual_attendance_history_tbody");
        if (!tbody) return;
        tbody.innerHTML = "";

        const total = this.manualAttendanceData.length;
        const infoEl = this.$1("#manual_attendance_pagination_info");
        if (total > 0) {
            const startIdx = (this.manualAttendanceCurrentPage - 1) * this.manualAttendancePerPage;
            const endIdx = Math.min(startIdx + this.manualAttendancePerPage, total);
            const pageData = this.manualAttendanceData.slice(startIdx, endIdx);
            let sl = startIdx + 1;
            pageData.forEach((req) => {
                let badgeBg = "#f1f5f9";
                let badgeColor = "#475569";
                if (req.state === "Approved") { badgeBg = "#d1fae5"; badgeColor = "#065f46"; }
                else if (req.state === "Rejected") { badgeBg = "#fee2e2"; badgeColor = "#991b1b"; }
                else if (req.state === "Requested") { badgeBg = "#fef3c7"; badgeColor = "#92400e"; }
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 15px;">${sl++}</td>
                        <td style="padding: 15px;">${req.category}</td>
                        <td style="padding: 15px;">${req.location || "-"}</td>
                        <td style="padding: 15px;">${req.from_date}</td>
                        <td style="padding: 15px;">${req.to_date}</td>
                        <td style="padding: 15px;"><div style="max-width:200px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="${req.reason}">${req.reason}</div></td>
                        <td style="padding: 15px;"><span style="background: ${badgeBg}; color: ${badgeColor}; padding: 4px 10px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; display: inline-block;">${this.escapeHtml(req.state || "-")}</span></td>
                        <td style="padding: 15px;"><button class="btn btn-sm btn-success btn-view-manual-attendance" data-id="${req.id}">View</button></td>
                    </tr>
                `);
            });
            if (infoEl) infoEl.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${total}`;
            const totalPages = Math.ceil(total / this.manualAttendancePerPage);
            const controls = this.$1("#manual_attendance_pagination_controls");
            if (controls) {
                controls.innerHTML = "";
                const prevDisabled = this.manualAttendanceCurrentPage === 1 ? "disabled" : "";
                controls.insertAdjacentHTML("beforeend", `<button class="btn btn-sm btn-outline-secondary manual-attendance-page-btn" data-page="prev" ${prevDisabled}>Previous</button>`);
                for (let i = 1; i <= totalPages; i++) {
                    const activeClass = i === this.manualAttendanceCurrentPage ? "btn-primary" : "btn-outline-secondary";
                    controls.insertAdjacentHTML("beforeend", `<button class="btn btn-sm ${activeClass} manual-attendance-page-btn" data-page="${i}">${i}</button>`);
                }
                const nextDisabled = this.manualAttendanceCurrentPage === totalPages ? "disabled" : "";
                controls.insertAdjacentHTML("beforeend", `<button class="btn btn-sm btn-outline-secondary manual-attendance-page-btn" data-page="next" ${nextDisabled}>Next</button>`);
            }
            if (infoEl && infoEl.parentElement) infoEl.parentElement.style.display = "";
        } else {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 20px;">No manual attendance records found.</td></tr>';
            if (infoEl && infoEl.parentElement) infoEl.parentElement.style.display = "none";
        }
    }

    async onViewManualAttendance(ev, matchEl) {
        const reqId = parseInt(matchEl.dataset.id, 10);
        if (!reqId) return;
        this.action.doAction({
            name: "Manual Attendance Details",
            type: "ir.actions.act_window",
            res_model: "attendance.regular",
            res_id: reqId,
            views: [[false, "form"]],
            target: "new",
            context: { from_ess_dashboard: true },
        }, {
            onClose: () => {
                this.renderManualAttendance();
                this.renderManualAttendanceApprove();
            }
        });
    }

    onManualAttendancePageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil(this.manualAttendanceData.length / this.manualAttendancePerPage);
        if (page === "prev" && this.manualAttendanceCurrentPage > 1) {
            this.manualAttendanceCurrentPage--;
        } else if (page === "next" && this.manualAttendanceCurrentPage < totalPages) {
            this.manualAttendanceCurrentPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum)) this.manualAttendanceCurrentPage = pageNum;
        }
        this._renderManualAttendancePage();
    }

    async onSubmitManualAttendance(ev, formEl) {
        const form = formEl || (ev && ev.target && ev.target.closest("#manual_attendance_form")) || this.$1("#manual_attendance_form");
        if (!form) return;
        const btn = form.querySelector('button[type="submit"]');
        const originalBtnText = btn ? btn.innerHTML : "";
        if (btn) {
            btn.innerHTML = '<i class="fa fa-spinner fa-spin"/> Submitting...';
            btn.disabled = true;
        }

        const categorySelect = form.querySelector('select[name="reg_category"]');
        const locationSelect = form.querySelector('select[name="location_id"]');
        const fromDateInput = form.querySelector('input[name="from_date"]');
        const toDateInput = form.querySelector('input[name="to_date"]');
        const reasonTextarea = form.querySelector('textarea[name="reg_reason"]');

        const categoryId = categorySelect ? categorySelect.value : "";
        const locationId = locationSelect ? locationSelect.value : "";
        const fromDate = fromDateInput ? fromDateInput.value : "";
        const toDate = toDateInput ? toDateInput.value : "";
        const reason = reasonTextarea ? reasonTextarea.value : "";

        if (!categoryId || !locationId || !fromDate || !toDate || !reason) {
            this.effect.add({ message: "Please fill all required fields.", type: "rainbow_man" });
            if (btn) { btn.innerHTML = originalBtnText; btn.disabled = false; }
            return;
        }

        try {
            const result = await this.orm.call("hr.employee", "submit_manual_attendance", [categoryId, fromDate, toDate, reason, locationId]);
            if (btn) { btn.innerHTML = originalBtnText; btn.disabled = false; }
            if (result && result.status === "success") {
                this.effect.add({ message: "Manual Attendance Request Submitted!", type: "rainbow_man" });
                if (form && typeof form.reset === "function") {
                    form.reset();
                }
                this._closeModal("#addManualEntryModal");
                this.renderManualAttendance();
            } else {
                this.notification.add((result && result.message) || "Something went wrong", { title: "Error", type: "danger" });
            }
        } catch (err) {
            if (btn) { btn.innerHTML = originalBtnText; btn.disabled = false; }
            throw err;
        }
    }

    // ===== Manual Attendance Approvals (managers) =====
    async renderManualAttendanceApprove() {
        const tbody = this.$1("#manual_attendance_approve_tbody");
        if (tbody) tbody.innerHTML = '<tr><td colspan="8" class="text-center" style="padding: 20px;">Loading...</td></tr>';

        const approvals = await this.orm.call("hr.employee", "get_manual_attendance_approvals", []);
        this.manualAttendanceApprovalsData = approvals || [];
        this.manualAttendanceApprovalsCurrentPage = 1;
        this.manualAttendanceApprovalsPerPage = 10;
        this._renderManualAttendanceApprovePage();
    }

    _renderManualAttendanceApprovePage() {
        const tbody = this.$1("#manual_attendance_approve_tbody");
        if (!tbody) return;
        const data = this.manualAttendanceApprovalsData || [];
        tbody.innerHTML = "";

        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center" style="padding: 20px;">No pending manual attendance requests to approve.</td></tr>';
            const info = this.$1("#manual_attendance_approve_pagination_info");
            if (info) info.textContent = "Showing 0 to 0 of 0";
            const controls = this.$1("#manual_attendance_approve_pagination_controls");
            if (controls) controls.innerHTML = "";
            return;
        }

        const startIdx = (this.manualAttendanceApprovalsCurrentPage - 1) * this.manualAttendanceApprovalsPerPage;
        const endIdx = Math.min(startIdx + this.manualAttendanceApprovalsPerPage, data.length);
        data.slice(startIdx, endIdx).forEach((req, idx) => {
            tbody.insertAdjacentHTML("beforeend", `
                <tr>
                    <td style="padding: 15px;">${startIdx + idx + 1}</td>
                    <td style="padding: 15px;">${req.employee}</td>
                    <td style="padding: 15px;">${req.category}</td>
                    <td style="padding: 15px;">${req.location || "-"}</td>
                    <td style="padding: 15px;">${req.from_date}</td>
                    <td style="padding: 15px;">${req.to_date}</td>
                    <td style="padding: 15px;">${req.reason}</td>
                    <td style="padding: 15px;" class="text-center">
                        <button class="btn btn-sm btn-success btn-approve-manual-attendance" data-id="${req.id}" title="Approve" style="margin-right: 5px;">
                            <i class="fa fa-check"></i>
                        </button>
                        <button class="btn btn-sm btn-danger btn-reject-manual-attendance" data-id="${req.id}" title="Reject" style="margin-right: 5px;">
                            <i class="fa fa-times"></i>
                        </button>
                        <button class="btn btn-sm btn-outline-primary btn-view-manual-attendance" data-id="${req.id}" title="View">
                            <i class="fa fa-eye"></i>
                        </button>
                    </td>
                </tr>
            `);
        });

        const info = this.$1("#manual_attendance_approve_pagination_info");
        if (info) info.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${data.length}`;

        const totalPages = Math.ceil(data.length / this.manualAttendanceApprovalsPerPage);
        const controls = this.$1("#manual_attendance_approve_pagination_controls");
        if (controls) {
            controls.innerHTML = "";
            if (totalPages > 1) {
                const prevDisabled = this.manualAttendanceApprovalsCurrentPage === 1 ? "disabled" : "";
                const nextDisabled = this.manualAttendanceApprovalsCurrentPage === totalPages ? "disabled" : "";
                controls.insertAdjacentHTML("beforeend", `
                    <button class="btn btn-sm btn-outline-secondary manual-attendance-approve-page-btn" data-page="prev" ${prevDisabled}>Previous</button>
                    <button class="btn btn-sm btn-outline-secondary manual-attendance-approve-page-btn" data-page="next" ${nextDisabled}>Next</button>
                `);
            }
        }
    }

    onManualAttendanceApprovePageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const totalPages = Math.ceil(this.manualAttendanceApprovalsData.length / this.manualAttendanceApprovalsPerPage);
        if (page === "prev" && this.manualAttendanceApprovalsCurrentPage > 1) {
            this.manualAttendanceApprovalsCurrentPage--;
        } else if (page === "next" && this.manualAttendanceApprovalsCurrentPage < totalPages) {
            this.manualAttendanceApprovalsCurrentPage++;
        } else {
            const pageNum = parseInt(page, 10);
            if (!isNaN(pageNum)) this.manualAttendanceApprovalsCurrentPage = pageNum;
        }
        this._renderManualAttendanceApprovePage();
    }

    async onApproveManualAttendance(ev, matchEl) {
        const reqId = matchEl.dataset.id;
        const result = await this.orm.call("hr.employee", "approve_manual_attendance", [reqId]);
        if (result && result.status === "success") {
            this.effect.add({ message: "Manual attendance approved", type: "rainbow_man" });
            this.renderManualAttendanceApprove();
        } else {
            this.notification.add((result && result.message) || "Failed to approve", { title: "Error", type: "danger" });
        }
    }

    async onRejectManualAttendance(ev, matchEl) {
        const reqId = matchEl.dataset.id;
        const result = await this.orm.call("hr.employee", "reject_manual_attendance", [reqId]);
        if (result && result.status === "success") {
            this.effect.add({ message: "Manual attendance rejected", type: "rainbow_man" });
            this.renderManualAttendanceApprove();
        } else {
            this.notification.add((result && result.message) || "Failed to reject", { title: "Error", type: "danger" });
        }
    }

    // ===== My Resignation =====
    async renderMyResignation() {
        const tbody = this.$1("#my_resignation_table_body");
        if (tbody) tbody.innerHTML = '<tr><td colspan="6" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x"></i></td></tr>';

        const requests = await this.orm.call("hr.employee", "get_my_resignations", []);
        if (!tbody) return;
        tbody.innerHTML = "";
        if (!requests || requests.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="text-center p-4 text-muted">No resignation requests found.</td></tr>';
            return;
        }
        requests.forEach((req, index) => {
            const actionBtn = req.state === "draft"
                ? `<button type="button" class="btn btn-sm btn-danger btn-delete-my-resignation" data-id="${req.id}" title="Delete Resignation Request" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                       <i class="fa fa-trash mr-1"></i>Delete
                   </button>`
                : `<span class="text-muted">-</span>`;
            tbody.insertAdjacentHTML("beforeend", `
                <tr>
                    <td>${index + 1}</td>
                    <td class="font-weight-bold">${this.escapeHtml(req.name)}</td>
                    <td>${req.expected_revealing_date || "-"}</td>
                    <td>${this.escapeHtml(req.reason || "-")}</td>
                    <td>${this.getResignationStateBadge(req.state)}</td>
                    <td class="text-center">${actionBtn}</td>
                </tr>
            `);
        });
    }

    async onDeleteMyResignationClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        if (!confirm("Are you sure you want to delete this resignation request?")) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const result = await this.orm.call("hr.employee", "delete_my_resignation", [id]);
            if (result && result.status === "success") {
                this.notification.add("Resignation request deleted successfully.", { title: "Deleted", type: "success" });
                await this.renderMyResignation();
            } else {
                this.notification.add((result && result.message) || "Failed to delete resignation request.", { title: "Error", type: "danger" });
                matchEl.disabled = false;
                matchEl.innerHTML = '<i class="fa fa-trash mr-1"></i>Delete';
            }
        } catch (e) {
            this.notification.add(e.message || String(e), { title: "Error", type: "danger" });
            matchEl.disabled = false;
            matchEl.innerHTML = '<i class="fa fa-trash mr-1"></i>Delete';
        }
    }

    async onSubmitResignation() {
        const date = this.$1("#resignation_expected_date") ? this.$1("#resignation_expected_date").value : "";
        const reason = this.$1("#resignation_reason") ? this.$1("#resignation_reason").value : "";
        if (!date || !reason) {
            this.notification.add("Please fill all required fields.", { title: "Error", type: "danger" });
            return;
        }
        const btn = this.$1("#btn_submit_resignation");
        if (btn) {
            btn.setAttribute("disabled", "disabled");
            btn.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Submitting...';
        }
        const result = await this.orm.call("hr.employee", "create_resignation", [date, reason]);
        if (btn) { btn.removeAttribute("disabled"); btn.textContent = "Submit"; }
        if (result && result.status === "success") {
            this._closeModal("#createResignationModal");
            const form = this.$1("#form_create_resignation");
            if (form) form.reset();
            this.notification.add("Resignation Request Submitted Successfully!", { title: "Success", type: "success" });
            this.renderMyResignation();
        } else {
            this.notification.add((result && result.message) || "Submission failed", { title: "Error", type: "danger" });
        }
    }

    // ===== My Timesheet =====
    async renderMyTimesheets() {
        const tbody = this.$1("#my_timesheet_table_body");
        if (tbody) tbody.innerHTML = '<tr><td colspan="10" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x"></i><div class="mt-2 text-muted">Loading timesheet records...</div></td></tr>';

        const dateFrom = this.$1("#timesheet_filter_from") ? this.$1("#timesheet_filter_from").value : false;
        const dateTo = this.$1("#timesheet_filter_to") ? this.$1("#timesheet_filter_to").value : false;
        const searchQuery = this.$1("#timesheet_search_input") ? this.$1("#timesheet_search_input").value : false;

        const result = await this.orm.call("hr.employee", "get_my_timesheets", [], {
            date_from: dateFrom,
            date_to: dateTo,
            search_query: searchQuery,
            filter_type: this.timesheetFilterType || "today",
        });

        const statPlanned = this.$1("#timesheet_stat_planned");
        const statActual = this.$1("#timesheet_stat_actual");
        const statEntries = this.$1("#timesheet_stat_entries");
        if (statPlanned) statPlanned.textContent = (result && result.total_planned) || "00:00";
        if (statActual) statActual.textContent = (result && result.total_actual) || "00:00";
        if (statEntries) statEntries.textContent = String((result && result.total_count) || "0");
        if (result && result.form_view_id) {
            this.timesheetFormViewId = result.form_view_id;
        }

        this.timesheetData = (result && result.records) || [];
        this.timesheetCurrentPage = 1;
        this._renderTimesheetPage();
    }

    _renderTimesheetPage() {
        const tbody = this.$1("#my_timesheet_table_body");
        if (!tbody) return;
        tbody.innerHTML = "";

        const total = this.timesheetData.length;
        const infoEl = this.$1("#timesheet_pagination_info");

        if (total > 0) {
            const startIdx = (this.timesheetCurrentPage - 1) * this.timesheetPerPage;
            const endIdx = Math.min(startIdx + this.timesheetPerPage, total);
            const pageData = this.timesheetData.slice(startIdx, endIdx);

            pageData.forEach((item) => {
                let typeBadgeBg = "#e0e7ff";
                let typeBadgeColor = "#3730a3";
                if (item.task_type === "general") {
                    typeBadgeBg = "#f1f5f9";
                    typeBadgeColor = "#475569";
                } else if (item.task_type === "valueaddition") {
                    typeBadgeBg = "#fef3c7";
                    typeBadgeColor = "#92400e";
                }

                const achieveVal = Math.min(Math.max(item.achievement || 0, 0), 100);
                let barColor = "#3b82f6";
                if (achieveVal >= 100) barColor = "#059669";
                else if (achieveVal < 50) barColor = "#f59e0b";

                const avatarSrc = item.employee_image
                    ? `data:image/png;base64,${item.employee_image}`
                    : "/web/static/img/placeholder.png";

                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${item.date}</td>
                        <td style="padding: 10px 14px;">
                            <div class="d-flex align-items-center" style="gap: 8px;">
                                <img src="${avatarSrc}" alt="" style="width: 24px; height: 24px; border-radius: 50%; object-fit: cover; border: 1px solid #cbd5e1;"/>
                                <span>${this.escapeHtml(item.employee_name)}</span>
                            </div>
                        </td>
                        <td style="padding: 10px 14px;">
                            <span style="background: ${typeBadgeBg}; color: ${typeBadgeColor}; padding: 3px 8px; border-radius: 12px; font-size: 0.78rem; font-weight: 600;">
                                ${this.escapeHtml(item.task_type_label)}
                            </span>
                        </td>
                        <td style="padding: 10px 14px; max-width: 150px; overflow: hidden; text-overflow: ellipsis;" title="${this.escapeHtml(item.project_name)}">${this.escapeHtml(item.project_name)}</td>
                        <td style="padding: 10px 14px; max-width: 150px; overflow: hidden; text-overflow: ellipsis;" title="${this.escapeHtml(item.task_name)}">${this.escapeHtml(item.task_name)}</td>
                        <td style="padding: 10px 14px; max-width: 200px; overflow: hidden; text-overflow: ellipsis;" title="${this.escapeHtml(item.description)}">${this.escapeHtml(item.description)}</td>
                        <td style="padding: 10px 14px; text-align: right; font-weight: 500;">${item.planned_hour}</td>
                        <td style="padding: 10px 14px; text-align: right; font-weight: 700; color: #002A5C;">${item.actual_hour}</td>
                        <td style="padding: 10px 14px;">
                            <div class="d-flex align-items-center" style="gap: 8px;">
                                <span style="min-width: 38px; font-weight: 600; font-size: 0.8rem;">${item.achievement}%</span>
                                <div style="flex-grow: 1; height: 7px; background: #e2e8f0; border-radius: 4px; overflow: hidden; min-width: 50px;">
                                    <div style="width: ${achieveVal}%; height: 100%; background: ${barColor}; border-radius: 4px;"></div>
                                </div>
                            </div>
                        </td>
                        <td style="padding: 10px 14px; text-align: center;">
                            <button class="btn btn-sm btn-outline-primary btn-view-timesheet" data-id="${item.id}" title="Edit / Details in Modal" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-pencil"></i>
                            </button>
                        </td>
                    </tr>
                `);
            });

            if (infoEl) infoEl.textContent = `Showing ${startIdx + 1} to ${endIdx} of ${total} entries`;
            const totalPages = Math.ceil(total / this.timesheetPerPage);
            this._renderSimplePagination(
                "#timesheet_pagination_controls",
                "timesheet-page-btn",
                this.timesheetCurrentPage,
                totalPages
            );
        } else {
            tbody.innerHTML = '<tr><td colspan="10" class="text-center text-muted" style="padding: 30px;"><i class="fa fa-info-circle fa-2x mb-2 d-block text-secondary"></i>No timesheet records found for the selected period.</td></tr>';
            if (infoEl) infoEl.textContent = "Showing 0 to 0 of 0 entries";
            const controls = this.$1("#timesheet_pagination_controls");
            if (controls) controls.innerHTML = "";
        }
    }

    onTimesheetFilterBtnClick(ev, matchEl) {
        const filter = matchEl.dataset.filter;
        this.timesheetFilterType = filter;
        this.$all(".timesheet-filter-btn").forEach((btn) => {
            btn.classList.remove("active");
            btn.style.backgroundColor = "";
            btn.style.color = "";
        });
        matchEl.classList.add("active");
        this.renderMyTimesheets();
    }

    onApplyTimesheetFilterClick() {
        this.timesheetFilterType = "custom";
        this.$all(".timesheet-filter-btn").forEach((btn) => {
            btn.classList.remove("active");
            btn.style.backgroundColor = "";
            btn.style.color = "";
        });
        this.renderMyTimesheets();
    }

    onTimesheetPageClick(ev, matchEl) {
        const page = matchEl.dataset.page;
        const total = this.timesheetData.length;
        const totalPages = Math.ceil(total / this.timesheetPerPage);
        if (page === "prev") {
            if (this.timesheetCurrentPage > 1) this.timesheetCurrentPage--;
        } else if (page === "next") {
            if (this.timesheetCurrentPage < totalPages) this.timesheetCurrentPage++;
        } else {
            this.timesheetCurrentPage = parseInt(page, 10) || 1;
        }
        this._renderTimesheetPage();
    }

    async onOpenTimesheetModalClick() {
        const dateInput = this.$1("#ts_modal_date");
        if (dateInput) {
            dateInput.value = new Date().toISOString().slice(0, 10);
        }

        const projectSelect = this.$1("#ts_modal_project_id");
        const typeSelect = this.$1("#ts_modal_general_task");

        if (typeSelect) typeSelect.value = "project";

        const data = await this.orm.call("hr.employee", "get_timesheet_projects_and_tasks", []);
        this.timesheetCachedProjects = (data && data.projects) || [];
        this.timesheetCachedTasks = (data && data.tasks) || [];
        this.defaultGeneralProjectId = data && data.default_general_project_id;
        this.defaultValueAdditionProjectId = data && data.default_value_addition_project_id;

        if (projectSelect) {
            projectSelect.innerHTML = '<option value="">Select Project...</option>';
            this.timesheetCachedProjects.forEach((p) => {
                projectSelect.insertAdjacentHTML("beforeend", `<option value="${p.id}">${this.escapeHtml(p.name)}</option>`);
            });
        }

        this._resetTimesheetTaskSelection();
        this._resetTimesheetSubtaskSelection();

        this._updateTimesheetModalFieldsVisibility("project");
        this._openModal("#createTimesheetModal");
    }

    _updateTimesheetModalFieldsVisibility(type) {
        const projWrap = this.$1("#ts_modal_project_wrap");
        const projSelect = this.$1("#ts_modal_project_id");
        const subtaskWrap = this.$1("#ts_modal_subtask_wrap");

        if (projSelect) {
            projSelect.value = "";
        }

        if (type === "general" || type === "valueaddition") {
            if (projWrap) projWrap.style.display = "none";
        } else {
            if (projWrap) projWrap.style.display = "";
        }
        if (subtaskWrap) {
            subtaskWrap.style.display = "";
        }

        this._resetTimesheetSubtaskSelection();
        this._filterTimesheetModalTasks();
    }

    _filterTimesheetModalTasks() {
        const projSelect = this.$1("#ts_modal_project_id");
        const typeSelect = this.$1("#ts_modal_general_task");

        const selectedProjId = projSelect && projSelect.value ? parseInt(projSelect.value, 10) : false;
        const currentType = typeSelect ? typeSelect.value : "project";

        this._resetTimesheetTaskSelection();
        this._resetTimesheetSubtaskSelection();

        const allTasks = this.timesheetCachedTasks || [];
        let filtered = [];

        if (currentType === "general") {
            filtered = allTasks.filter((t) => {
                if (t.parent_id) return false;
                if (t.general_task) {
                    return t.general_task === "general";
                }
                return this.defaultGeneralProjectId && t.project_id === this.defaultGeneralProjectId;
            });
        } else if (currentType === "valueaddition") {
            filtered = allTasks.filter((t) => {
                if (t.parent_id) return false;
                if (t.general_task) {
                    return t.general_task === "valueaddition";
                }
                return this.defaultValueAdditionProjectId && t.project_id === this.defaultValueAdditionProjectId;
            });
        } else {
            filtered = allTasks.filter((t) => {
                if (t.parent_id) return false;
                const taskType = t.general_task || "project";
                if (taskType !== "project") return false;
                if (this.defaultGeneralProjectId && t.project_id === this.defaultGeneralProjectId) return false;
                if (this.defaultValueAdditionProjectId && t.project_id === this.defaultValueAdditionProjectId) return false;
                if (selectedProjId) {
                    return t.project_id === selectedProjId;
                }
                return true;
            });
        }

        this.timesheetFilteredTasks = filtered;
        this._renderTimesheetTaskDropdown("");
    }

    _resetTimesheetTaskSelection() {
        const taskInput = this.$1("#ts_modal_task_input");
        const taskIdHidden = this.$1("#ts_modal_task_id");
        if (taskInput) taskInput.value = "";
        if (taskIdHidden) taskIdHidden.value = "";
        this._hideTaskDropdown();
    }

    _resetTimesheetSubtaskSelection() {
        const subtaskInput = this.$1("#ts_modal_subtask_input");
        const subtaskIdHidden = this.$1("#ts_modal_subtask_id");
        if (subtaskInput) subtaskInput.value = "";
        if (subtaskIdHidden) subtaskIdHidden.value = "";
        this.timesheetFilteredSubtasks = [];
        this._hideSubtaskDropdown();
    }

    _showTaskDropdown() {
        const dropdown = this.$1("#ts_modal_task_dropdown");
        const combobox = this.$1("#ts_modal_task_combobox");
        const wrap = this.$1("#ts_modal_task_wrap");
        if (dropdown) dropdown.style.display = "block";
        if (combobox) combobox.classList.add("open");
        if (wrap) wrap.classList.add("has-open-dropdown");
        this._hideSubtaskDropdown();
    }

    _hideTaskDropdown() {
        const dropdown = this.$1("#ts_modal_task_dropdown");
        const combobox = this.$1("#ts_modal_task_combobox");
        const wrap = this.$1("#ts_modal_task_wrap");
        if (dropdown) dropdown.style.display = "none";
        if (combobox) combobox.classList.remove("open");
        if (wrap) wrap.classList.remove("has-open-dropdown");
    }

    _showSubtaskDropdown() {
        const dropdown = this.$1("#ts_modal_subtask_dropdown");
        const combobox = this.$1("#ts_modal_subtask_combobox");
        const wrap = this.$1("#ts_modal_subtask_wrap");
        if (dropdown) dropdown.style.display = "block";
        if (combobox) combobox.classList.add("open");
        if (wrap) wrap.classList.add("has-open-dropdown");
        this._hideTaskDropdown();
    }

    _hideSubtaskDropdown() {
        const dropdown = this.$1("#ts_modal_subtask_dropdown");
        const combobox = this.$1("#ts_modal_subtask_combobox");
        const wrap = this.$1("#ts_modal_subtask_wrap");
        if (dropdown) dropdown.style.display = "none";
        if (combobox) combobox.classList.remove("open");
        if (wrap) wrap.classList.remove("has-open-dropdown");
    }

    _renderTimesheetTaskDropdown(query = "") {
        const dropdown = this.$1("#ts_modal_task_dropdown");
        if (!dropdown) return;

        const tasks = this.timesheetFilteredTasks || [];
        const q = (query || "").trim().toLowerCase();
        const matches = q
            ? tasks.filter((t) => t.name && t.name.toLowerCase().includes(q))
            : tasks;

        const selectedTaskId = this.$1("#ts_modal_task_id") ? this.$1("#ts_modal_task_id").value : "";

        if (matches.length === 0) {
            dropdown.innerHTML = '<div class="ts-searchable-empty">' + (tasks.length === 0 ? "No tasks available" : "No matching tasks found") + '</div>';
            return;
        }

        let html = "";
        matches.forEach((t) => {
            const activeCls = String(t.id) === String(selectedTaskId) ? " active" : "";
            html += `<button type="button" class="ts-searchable-item ts-task-option${activeCls}" data-id="${t.id}" data-name="${this.escapeHtml(t.name)}" title="${this.escapeHtml(t.name)}">${this.escapeHtml(t.name)}</button>`;
        });
        dropdown.innerHTML = html;
    }

    _renderTimesheetSubtaskDropdown(query = "") {
        const dropdown = this.$1("#ts_modal_subtask_dropdown");
        if (!dropdown) return;

        const subtasks = this.timesheetFilteredSubtasks || [];
        const q = (query || "").trim().toLowerCase();
        const matches = q
            ? subtasks.filter((st) => st.name && st.name.toLowerCase().includes(q))
            : subtasks;

        const selectedSubtaskId = this.$1("#ts_modal_subtask_id") ? this.$1("#ts_modal_subtask_id").value : "";

        if (matches.length === 0) {
            dropdown.innerHTML = '<div class="ts-searchable-empty">' + (subtasks.length === 0 ? "No sub-tasks available" : "No matching sub-tasks found") + '</div>';
            return;
        }

        let html = "";
        matches.forEach((st) => {
            const activeCls = String(st.id) === String(selectedSubtaskId) ? " active" : "";
            html += `<button type="button" class="ts-searchable-item ts-subtask-option${activeCls}" data-id="${st.id}" data-name="${this.escapeHtml(st.name)}" title="${this.escapeHtml(st.name)}">${this.escapeHtml(st.name)}</button>`;
        });
        dropdown.innerHTML = html;
    }

    onSelectTimesheetTaskOption(ev, matchEl) {
        const taskId = matchEl.dataset.id;
        const taskName = matchEl.dataset.name;

        const taskInput = this.$1("#ts_modal_task_input");
        const taskIdHidden = this.$1("#ts_modal_task_id");

        if (taskInput) taskInput.value = taskName;
        if (taskIdHidden) taskIdHidden.value = taskId;

        this._hideTaskDropdown();
        this._onTimesheetTaskSelected(parseInt(taskId, 10));
    }

    _onTimesheetTaskSelected(taskId) {
        this._resetTimesheetSubtaskSelection();

        if (!taskId) return;

        const typeSelect = this.$1("#ts_modal_general_task");
        const currentType = typeSelect ? typeSelect.value : "project";
        if (currentType === "project") {
            const selectedTask = (this.timesheetCachedTasks || []).find((t) => t.id === taskId);
            const projSelect = this.$1("#ts_modal_project_id");
            if (selectedTask && selectedTask.project_id && projSelect && !projSelect.value) {
                projSelect.value = String(selectedTask.project_id);
            }
        }

        const subtasks = (this.timesheetCachedTasks || []).filter((t) => t.parent_id === taskId);
        this.timesheetFilteredSubtasks = subtasks;
        this._renderTimesheetSubtaskDropdown("");
    }

    onSelectTimesheetSubtaskOption(ev, matchEl) {
        const subtaskId = matchEl.dataset.id;
        const subtaskName = matchEl.dataset.name;

        const subtaskInput = this.$1("#ts_modal_subtask_input");
        const subtaskIdHidden = this.$1("#ts_modal_subtask_id");

        if (subtaskInput) subtaskInput.value = subtaskName;
        if (subtaskIdHidden) subtaskIdHidden.value = subtaskId;

        this._hideSubtaskDropdown();
    }

    onTimesheetTaskInput(ev) {
        const val = ev.target.value;
        const taskIdHidden = this.$1("#ts_modal_task_id");
        if (taskIdHidden) {
            const currentSelected = (this.timesheetFilteredTasks || []).find((t) => String(t.id) === String(taskIdHidden.value));
            if (currentSelected && currentSelected.name !== val) {
                taskIdHidden.value = "";
                this._resetTimesheetSubtaskSelection();
            }
        }
        this._renderTimesheetTaskDropdown(val);
        this._showTaskDropdown();
    }

    onTimesheetSubtaskInput(ev) {
        const val = ev.target.value;
        const subtaskIdHidden = this.$1("#ts_modal_subtask_id");
        if (subtaskIdHidden) {
            const currentSelected = (this.timesheetFilteredSubtasks || []).find((st) => String(st.id) === String(subtaskIdHidden.value));
            if (currentSelected && currentSelected.name !== val) {
                subtaskIdHidden.value = "";
            }
        }
        this._renderTimesheetSubtaskDropdown(val);
        this._showSubtaskDropdown();
    }

    _validateTimesheetTaskInput() {
        const taskInput = this.$1("#ts_modal_task_input");
        const taskIdHidden = this.$1("#ts_modal_task_id");
        if (!taskInput || !taskIdHidden) return;

        const val = taskInput.value.trim();
        if (!val) {
            taskIdHidden.value = "";
            this._resetTimesheetSubtaskSelection();
            return;
        }

        const tasks = this.timesheetFilteredTasks || [];
        if (taskIdHidden.value) {
            const currentSelected = tasks.find((t) => String(t.id) === String(taskIdHidden.value));
            if (currentSelected && currentSelected.name.toLowerCase() === val.toLowerCase()) {
                taskInput.value = currentSelected.name;
                return;
            }
        }

        const exactMatch = tasks.find((t) => t.name && t.name.toLowerCase() === val.toLowerCase());
        if (exactMatch) {
            taskInput.value = exactMatch.name;
            taskIdHidden.value = exactMatch.id;
            this._onTimesheetTaskSelected(exactMatch.id);
        } else {
            taskInput.value = "";
            taskIdHidden.value = "";
            this._resetTimesheetSubtaskSelection();
        }
    }

    _validateTimesheetSubtaskInput() {
        const subtaskInput = this.$1("#ts_modal_subtask_input");
        const subtaskIdHidden = this.$1("#ts_modal_subtask_id");
        if (!subtaskInput || !subtaskIdHidden) return;

        const val = subtaskInput.value.trim();
        if (!val) {
            subtaskIdHidden.value = "";
            return;
        }

        const subtasks = this.timesheetFilteredSubtasks || [];
        if (subtaskIdHidden.value) {
            const currentSelected = subtasks.find((st) => String(st.id) === String(subtaskIdHidden.value));
            if (currentSelected && currentSelected.name.toLowerCase() === val.toLowerCase()) {
                subtaskInput.value = currentSelected.name;
                return;
            }
        }

        const exactMatch = subtasks.find((st) => st.name && st.name.toLowerCase() === val.toLowerCase());
        if (exactMatch) {
            subtaskInput.value = exactMatch.name;
            subtaskIdHidden.value = exactMatch.id;
        } else {
            subtaskInput.value = "";
            subtaskIdHidden.value = "";
        }
    }

    onTimesheetGeneralTaskChange(ev) {
        const val = ev.target.value;
        this._updateTimesheetModalFieldsVisibility(val);
    }

    onTimesheetProjectChange() {
        this._filterTimesheetModalTasks();
    }

    async onSubmitTimesheetClick() {
        this._validateTimesheetTaskInput();
        this._validateTimesheetSubtaskInput();

        const date = this.$1("#ts_modal_date") ? this.$1("#ts_modal_date").value : "";
        const generalTask = this.$1("#ts_modal_general_task") ? this.$1("#ts_modal_general_task").value : "project";
        let projectId = this.$1("#ts_modal_project_id") ? this.$1("#ts_modal_project_id").value : false;
        if (generalTask === "general") {
            projectId = this.defaultGeneralProjectId || false;
        } else if (generalTask === "valueaddition") {
            projectId = this.defaultValueAdditionProjectId || false;
        }
        const taskId = this.$1("#ts_modal_task_id") ? this.$1("#ts_modal_task_id").value : false;
        const subtaskId = this.$1("#ts_modal_subtask_id") ? this.$1("#ts_modal_subtask_id").value : false;
        const name = this.$1("#ts_modal_name") ? this.$1("#ts_modal_name").value : "";
        const plannedHour = this.$1("#ts_modal_planned_hour") ? this.$1("#ts_modal_planned_hour").value : "0";
        const unitAmount = this.$1("#ts_modal_unit_amount") ? this.$1("#ts_modal_unit_amount").value : "0";

        if (!date || !name || !unitAmount || parseFloat(unitAmount) <= 0) {
            this.notification.add("Please fill in Date, Description, and valid Actual Hours.", { title: "Error", type: "danger" });
            return;
        }

        if (generalTask === "project" && !projectId) {
            this.notification.add("Please select a Project.", { title: "Error", type: "danger" });
            return;
        }

        const btn = this.$1("#btn_submit_timesheet");
        if (btn) {
            btn.setAttribute("disabled", "disabled");
            btn.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Saving...';
        }

        const effectiveTaskId = subtaskId ? subtaskId : taskId;

        const payload = {
            date,
            general_task: generalTask,
            project_id: projectId,
            task_id: effectiveTaskId,
            parent_task_id: taskId || false,
            subtask_id: subtaskId || false,
            name,
            planned_hour: parseFloat(plannedHour) || 0.0,
            unit_amount: parseFloat(unitAmount) || 0.0,
        };

        const result = await this.orm.call("hr.employee", "create_my_timesheet", [payload]);
        if (btn) {
            btn.removeAttribute("disabled");
            btn.textContent = "Save Timesheet";
        }

        if (result && result.status === "success") {
            this._closeModal("#createTimesheetModal");
            const form = this.$1("#form_create_timesheet");
            if (form) form.reset();
            this.notification.add("Timesheet logged successfully!", { title: "Success", type: "success" });
            this.renderMyTimesheets();
        } else {
            this.notification.add((result && result.message) || "Failed to create timesheet", { title: "Error", type: "danger" });
        }
    }

    async onViewTimesheetClick(ev, matchEl) {
        const lineId = parseInt(matchEl.dataset.id, 10);
        if (!lineId) return;
        const employee = this.state.employee || {};
        let formViewId = employee.timesheet_form_view_id || this.timesheetFormViewId;
        if (!formViewId) {
            try {
                const view = await this.orm.call("ir.model.data", "check_object_reference", ["hr_timesheet", "hr_timesheet_line_form"]);
                if (view && view[1]) {
                    formViewId = view[1];
                    this.timesheetFormViewId = formViewId;
                }
            } catch (e) {
                // fallback to default
            }
        }
        this.action.doAction({
            name: "Timesheet Entry",
            type: "ir.actions.act_window",
            res_model: "account.analytic.line",
            res_id: lineId,
            views: formViewId ? [[formViewId, "form"]] : [[false, "form"]],
            target: "new",
            context: {
                is_timesheet: 1,
            },
        }, {
            onClose: () => {
                this.renderMyTimesheets();
            },
        });
    }

    // FIX (v18 bug report): the "Add Manual Entry" and "Create New"
    // (resignation) buttons did nothing when clicked. Root cause: this
    // markup uses data-toggle="modal"/data-target=.../data-dismiss="modal"
    // (Bootstrap 4 syntax). Odoo 18's web client ships Bootstrap 5, whose
    // JS plugin (if even bundled for a custom addon's own markup - not
    // guaranteed) expects data-bs-toggle/data-bs-target/data-bs-dismiss
    // instead. Rather than gamble on Bootstrap's Modal JS plugin being
    // present/wired up for arbitrary addon markup, both open and close
    // are now handled entirely ourselves (no Bootstrap JS dependency at
    // all) via the delegated dispatch table below - the same approach
    // already used for the auto-close-after-submit case, just applied
    // consistently to manual open/close too.
    _openModal(selector) {
        const modalEl = this.$1(selector);
        if (!modalEl) return;
        modalEl.classList.add("show");
        modalEl.style.display = "block";
        modalEl.removeAttribute("aria-hidden");
        modalEl.setAttribute("aria-modal", "true");
        document.body.classList.add("modal-open");
        const backdrop = document.createElement("div");
        backdrop.className = "modal-backdrop fade show";
        if (this.rootRef.el) this.rootRef.el.appendChild(backdrop);
    }

    _closeModal(selector) {
        const modalEl = this.$1(selector);
        if (!modalEl) return;
        modalEl.classList.remove("show");
        modalEl.style.display = "none";
        modalEl.setAttribute("aria-hidden", "true");
        modalEl.removeAttribute("aria-modal");
        document.body.classList.remove("modal-open");
        this.$all(".modal-backdrop").forEach((el) => el.remove());
        if (selector === "#createTimesheetModal") {
            this._hideTaskDropdown();
            this._hideSubtaskDropdown();
        }
    }

    // data-toggle="modal" buttons: open whatever modal their data-target
    // points to.
    onModalOpenTrigger(ev, matchEl) {
        ev.preventDefault();
        const target = matchEl.getAttribute("data-target");
        if (target) this._openModal(target);
    }

    // data-dismiss="modal" buttons (Close buttons, the header X): close
    // whichever modal they're inside.
    onModalCloseTrigger(ev, matchEl) {
        ev.preventDefault();
        const modalEl = matchEl.closest(".modal");
        if (modalEl && modalEl.id) this._closeModal("#" + modalEl.id);
    }

    // Clicking the backdrop (outside the dialog) closes the open modal,
    // matching normal Bootstrap modal behavior.
    onModalBackdropClick() {
        const openModal = this.rootRef.el && this.rootRef.el.querySelector(".modal.show");
        if (openModal && openModal.id) this._closeModal("#" + openModal.id);
    }

    // ===== Leaves Pending Approval =====
    async renderPendingLeaves() {
        const tbody = this.$1("#pending_leaves_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="8" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading pending approvals...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_pending_leave_approvals", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted p-4"><i class="fa fa-check-circle fa-2x mb-2 d-block text-success"></i>No pending leave approvals found.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const canApprove = (r.state === "confirm" || r.state === "validate1");
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${canApprove ? `
                            <button class="btn btn-sm btn-success btn-approve-pending-leave" data-id="${r.id}" title="Approve Leave" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-check mr-1"></i>Approve
                            </button>
                            <button class="btn btn-sm btn-danger btn-refuse-pending-leave" data-id="${r.id}" title="Refuse Leave" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-times mr-1"></i>Refuse
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-pending-leave" data-id="${r.id}" title="View Details" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.employee_name)}</td>
                        <td style="padding: 10px 14px;"><span style="background: #eff6ff; color: #1e40af; padding: 2px 8px; border-radius: 4px; font-size: 0.82rem; font-weight: 500;">${this.escapeHtml(r.leave_type)}</span></td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.date_from} to ${r.date_to}</td>
                        <td style="padding: 10px 14px; font-weight: 500;">${this.escapeHtml(r.duration)}</td>
                        <td style="padding: 10px 14px; max-width: 200px; overflow: hidden; text-overflow: ellipsis;" title="${this.escapeHtml(r.reason)}">${this.escapeHtml(r.reason)}</td>
                        <td style="padding: 10px 14px;">${this.getLeaveStateBadge(r.state)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="8" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load pending leaves: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    async onApprovePendingLeaveClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "approve_leave_request", [id]);
            if (res && res.status === "error") {
                alert("Error approving leave: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderPendingLeaves();
    }

    async onRefusePendingLeaveClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        if (!confirm("Are you sure you want to refuse this leave request?")) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "refuse_leave_request", [id]);
            if (res && res.status === "error") {
                alert("Error refusing leave: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderPendingLeaves();
    }

    onViewPendingLeaveClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        this.action.doAction({
            name: "Time Off Details",
            type: "ir.actions.act_window",
            res_model: "hr.leave",
            res_id: id,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                this.renderPendingLeaves();
            }
        });
    }

    // ===== My Payslips =====
    async renderMyPayslips() {
        const tbody = this.$1("#my_payslips_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="6" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading payslips...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_my_payslip_records", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted p-4"><i class="fa fa-info-circle fa-2x mb-2 d-block text-secondary"></i>No payslip records found.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${r.state === "draft" ? `
                            <button class="btn btn-sm btn-primary btn-apply-my-payslip" data-id="${r.id}" title="Apply Payslip" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-paper-plane mr-1"></i>Apply
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-payslip" data-id="${r.id}" title="View Details" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.name)}</td>
                        <td style="padding: 10px 14px;">${this.escapeHtml(r.sheet_name)}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.start_date} ${r.start_date && r.end_date ? 'to' : ''} ${r.end_date}</td>
                        <td style="padding: 10px 14px;">${this.getPayslipStateBadge(r.state)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="6" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load payslips: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    async onApplyMyPayslipClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "action_apply_my_payslip", [id]);
            if (res && res.status === "error") {
                alert("Error applying payslip: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderMyPayslips();
    }

    onViewPayslipClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        this.action.doAction({
            name: "Payslip Details",
            type: "ir.actions.act_window",
            res_model: "diu_payroll.salary_apply_approve",
            res_id: id,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                if (this.$1(".section-my-payslips") && this.$1(".section-my-payslips").style.display !== "none") {
                    this.renderMyPayslips();
                } else if (this.$1(".section-payslip-recommendation") && this.$1(".section-payslip-recommendation").style.display !== "none") {
                    this.renderPayslipRecommendation();
                }
            }
        });
    }

    // ===== Payslip Recommendation =====
    async renderPayslipRecommendation() {
        const tbody = this.$1("#payslip_recommendation_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="6" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading recommendations...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_payslip_recommendation_records", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted p-4"><i class="fa fa-check-circle fa-2x mb-2 d-block text-success"></i>No payslip recommendations pending.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${r.state === "applied" ? `
                            <button class="btn btn-sm btn-success btn-approve-payslip-rec" data-id="${r.id}" title="Approve Recommendation" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-check mr-1"></i>Approve
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-payslip" data-id="${r.id}" title="View Details" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.employee_name)}</td>
                        <td style="padding: 10px 14px;">${this.escapeHtml(r.sheet_name)}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.start_date} ${r.start_date && r.end_date ? 'to' : ''} ${r.end_date}</td>
                        <td style="padding: 10px 14px;">${this.getPayslipStateBadge(r.state)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="6" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load recommendations: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    async onApprovePayslipRecommendationClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "action_approve_payslip_recommendation", [id]);
            if (res && res.status === "error") {
                alert("Error approving recommendation: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderPayslipRecommendation();
    }

    // ===== Resignation Approval =====
    async renderResignationApproval() {
        const tbody = this.$1("#resignation_approval_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="7" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading resignation requests...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_resignation_approvals", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted p-4"><i class="fa fa-check-circle fa-2x mb-2 d-block text-success"></i>No pending resignation approvals found.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const canAct = (r.state === "draft" || r.state === "confirm");
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${canAct ? `
                            <button class="btn btn-sm btn-success btn-approve-resignation-action" data-id="${r.id}" title="Approve Resignation" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-check mr-1"></i>Approve
                            </button>
                            <button class="btn btn-sm btn-danger btn-reject-resignation-action" data-id="${r.id}" title="Reject Resignation" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-times mr-1"></i>Reject
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-resignation-action" data-id="${r.id}" title="View Details" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.employee_name)}</td>
                        <td style="padding: 10px 14px;">${this.escapeHtml(r.name || '-')}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.expected_revealing_date || '-'}</td>
                        <td style="padding: 10px 14px; max-width: 200px; overflow: hidden; text-overflow: ellipsis;" title="${this.escapeHtml(r.reason)}">${this.escapeHtml(r.reason || '-')}</td>
                        <td style="padding: 10px 14px;">${this.getResignationStateBadge(r.state)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load resignations: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    async onApproveResignationClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "approve_employee_resignation", [id]);
            if (res && res.status === "error") {
                alert("Error approving resignation: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderResignationApproval();
    }

    async onRejectResignationClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        if (!confirm("Are you sure you want to reject this resignation request?")) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "reject_employee_resignation", [id]);
            if (res && res.status === "error") {
                alert("Error rejecting resignation: " + (res.message || "Unknown error"));
            }
        } catch (e) {
            alert("Error: " + (e.message || String(e)));
        }
        await this.renderResignationApproval();
    }

    onViewResignationClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        this.action.doAction({
            name: "Resignation Details",
            type: "ir.actions.act_window",
            res_model: "hr.resignation",
            res_id: id,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                this.renderResignationApproval();
            }
        });
    }

    // ===== My Requisitions =====
    async renderMyRequisitions() {
        const tbody = this.$1("#my_requisitions_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="9" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading requisitions...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_my_requisitions", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted p-4"><i class="fa fa-info-circle fa-2x mb-2 d-block text-secondary"></i>No requisition records found. Click "+ Create Requisition" to create one.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const canConfirm = (r.state === "draft" && r.lines_count > 0);
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${canConfirm ? `
                            <button class="btn btn-sm btn-primary btn-confirm-requisition" data-id="${r.id}" title="Submit / Confirm Requisition" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-paper-plane mr-1"></i>Confirm
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-requisition" data-id="${r.id}" title="${r.state === 'draft' ? 'Edit Requisition' : 'View Details'}" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa ${r.state === 'draft' ? 'fa-pencil' : 'fa-eye'}"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.name || '-')}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.requisition_date || '-'}</td>
                        <td style="padding: 10px 14px;">${this.escapeHtml(r.location_name || '-')}</td>
                        <td style="padding: 10px 14px; text-align: center;"><span class="badge badge-light" style="font-size:0.82rem; font-weight:600; padding:3px 8px; background:#f1f5f9; border-radius:6px;">${r.lines_count}</span></td>
                        <td style="padding: 10px 14px; text-align: center; font-weight:600;">${r.total_qty_required}</td>
                        <td style="padding: 10px 14px; text-align: center; color: ${r.total_qty_received >= r.total_qty_required && r.total_qty_required > 0 ? '#10b981' : '#64748b'}; font-weight:600;">${r.total_qty_received}</td>
                        <td style="padding: 10px 14px;">${this.getRequisitionStateBadge(r.state, r.rejection_reason)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="9" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load requisitions: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    // ===== Requisition Department Approval =====
    async renderDepartmentRequisitions() {
        const tbody = this.$1("#department_requisitions_tbody");
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="10" class="text-center p-4"><i class="fa fa-spinner fa-spin fa-2x text-primary d-block mb-2"></i>Loading department requisitions...</td></tr>';
        try {
            const records = await this.orm.call("hr.employee", "get_department_requisitions", []);
            if (!records || records.length === 0) {
                tbody.innerHTML = '<tr><td colspan="10" class="text-center text-muted p-4"><i class="fa fa-check-circle fa-2x mb-2 d-block text-success"></i>No pending department requisitions found.</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            records.forEach((r, idx) => {
                const canApprove = (r.state === "confirmed");
                const actionButtons = `
                    <div class="d-flex justify-content-center" style="gap: 6px;">
                        ${canApprove ? `
                            <button class="btn btn-sm btn-success btn-approve-requisition" data-id="${r.id}" title="Approve Requisition" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-check mr-1"></i>Approve
                            </button>
                            <button class="btn btn-sm btn-danger btn-reject-requisition" data-id="${r.id}" title="Reject Requisition" style="padding: 2px 10px; font-size: 0.8rem; border-radius: 4px;">
                                <i class="fa fa-times mr-1"></i>Reject
                            </button>
                        ` : ''}
                        <button class="btn btn-sm btn-outline-primary btn-view-requisition" data-id="${r.id}" title="View Details" style="padding: 2px 8px; font-size: 0.8rem; border-radius: 4px;">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                `;
                tbody.insertAdjacentHTML("beforeend", `
                    <tr>
                        <td style="padding: 10px 14px; font-weight: 500;">${idx + 1}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #002A5C;">${this.escapeHtml(r.employee_name)}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${this.escapeHtml(r.department_name || '-')}</td>
                        <td style="padding: 10px 14px; font-weight: 600; color: #1e293b;">${this.escapeHtml(r.name || '-')}</td>
                        <td style="padding: 10px 14px; font-size: 0.85rem;">${r.requisition_date || '-'}</td>
                        <td style="padding: 10px 14px;">${this.escapeHtml(r.location_name || '-')}</td>
                        <td style="padding: 10px 14px; text-align: center;"><span class="badge badge-light" style="font-size:0.82rem; font-weight:600; padding:3px 8px; background:#f1f5f9; border-radius:6px;">${r.lines_count}</span></td>
                        <td style="padding: 10px 14px; text-align: center; font-weight: 600;">${r.total_qty_required}</td>
                        <td style="padding: 10px 14px;">${this.getRequisitionStateBadge(r.state)}</td>
                        <td style="padding: 10px 14px; text-align: center;">${actionButtons}</td>
                    </tr>
                `);
            });
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="10" class="text-center text-danger p-4"><i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>Failed to load department requisitions: ${this.escapeHtml(err.message || String(err))}</td></tr>`;
        }
    }

    onCreateRequisitionClick(ev, matchEl) {
        const employee = this.state.employee || {};
        const employeeId = employee.id || false;
        this.action.doAction({
            name: "New Requisition Request",
            type: "ir.actions.act_window",
            res_model: "dsl.general.requisition",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_employee_id: employeeId,
            }
        }, {
            onClose: () => {
                this.renderMyRequisitions();
                this.fetchEmployeeData();
            }
        });
    }

    onViewRequisitionClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        this.action.doAction({
            name: "Requisition Details",
            type: "ir.actions.act_window",
            res_model: "dsl.general.requisition",
            res_id: id,
            views: [[false, "form"]],
            target: "new",
        }, {
            onClose: () => {
                if (this.$1(".section-requisition-request") && this.$1(".section-requisition-request").style.display !== "none") {
                    this.renderMyRequisitions();
                } else if (this.$1(".section-requisition-approval") && this.$1(".section-requisition-approval").style.display !== "none") {
                    this.renderDepartmentRequisitions();
                }
            }
        });
    }

    async onConfirmRequisitionClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "action_confirm_requisition", [id]);
            if (res && res.status === "error") {
                this.notification.add("Error confirming requisition: " + (res.message || "Unknown error"), { title: "Error", type: "danger" });
            } else {
                this.notification.add("Requisition submitted for approval!", { title: "Success", type: "success" });
            }
        } catch (e) {
            this.notification.add("Error: " + (e.message || String(e)), { title: "Error", type: "danger" });
        }
        await this.renderMyRequisitions();
        await this.fetchEmployeeData();
    }

    async onApproveRequisitionClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        if (!confirm("Are you sure you want to approve this requisition?")) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "action_dept_approve_requisition", [id]);
            if (res && res.status === "error") {
                this.notification.add("Error approving requisition: " + (res.message || "Unknown error"), { title: "Error", type: "danger" });
            } else {
                this.notification.add("Requisition approved successfully!", { title: "Success", type: "success" });
            }
        } catch (e) {
            this.notification.add("Error: " + (e.message || String(e)), { title: "Error", type: "danger" });
        }
        await this.renderDepartmentRequisitions();
        await this.fetchEmployeeData();
    }

    async onRejectRequisitionClick(ev, matchEl) {
        const id = parseInt(matchEl.dataset.id, 10);
        if (!id) return;
        const reason = prompt("Please enter rejection reason (optional):");
        if (reason === null) return;
        matchEl.disabled = true;
        matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i>';
        try {
            const res = await this.orm.call("hr.employee", "action_dept_reject_requisition", [id, reason]);
            if (res && res.status === "error") {
                this.notification.add("Error rejecting requisition: " + (res.message || "Unknown error"), { title: "Error", type: "danger" });
            } else {
                this.notification.add("Requisition rejected.", { title: "Rejected", type: "warning" });
            }
        } catch (e) {
            this.notification.add("Error: " + (e.message || String(e)), { title: "Error", type: "danger" });
        }
        await this.renderDepartmentRequisitions();
        await this.fetchEmployeeData();
    }

    // ===== Self Learning =====
    async renderSelfLearning(filterType = "self", categoryId = "all") {
        this.selfLearningFilterType = filterType;
        this.selfLearningSelectedCategoryId = categoryId;
        const grid = this.$1("#self_learning_grid");
        if (!grid) return;
        grid.innerHTML = `
            <div class="text-center py-5 text-muted w-100" style="grid-column: 1/-1;">
                <i class="fa fa-spinner fa-spin fa-2x mb-2 text-primary d-block"></i>
                Loading tutorials...
            </div>
        `;

        try {
            const catParam = categoryId === "all" ? false : parseInt(categoryId, 10);
            const res = await this.orm.call("hr.employee", "get_self_learning_courses", [filterType, catParam]);
            if (res && res.status === "not_installed") {
                grid.innerHTML = `
                    <div class="text-center py-5 text-muted w-100" style="grid-column: 1/-1;">
                        <i class="fa fa-info-circle fa-2x mb-2 text-warning d-block"></i>
                        <p class="font-weight-bold">eLearning module is not installed.</p>
                        <p class="text-muted">Please install the website_slides (eLearning) module to use Self-Learning.</p>
                    </div>
                `;
                return;
            }
            if (res && res.status === "error") {
                grid.innerHTML = `
                    <div class="text-center py-5 text-danger w-100" style="grid-column: 1/-1;">
                        <i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>
                        <p class="font-weight-bold mb-1">Failed to load tutorials</p>
                        <p class="text-muted" style="font-size:0.85rem;">${this.escapeHtml(res.message || "Please try again.")}</p>
                    </div>
                `;
                return;
            }

            this.selfLearningCourses = (res && res.courses) || [];
            this.selfLearningCategories = (res && res.categories) || [];

            // Populate category filter dropdown
            const catSelect = this.$1("#self_learning_category_filter");
            if (catSelect) {
                let catHtml = '<option value="all">All Categories</option>';
                this.selfLearningCategories.forEach((cat) => {
                    const selected = String(cat.id) === String(categoryId) ? "selected" : "";
                    catHtml += `<option value="${cat.id}" ${selected}>${this.escapeHtml(cat.name)}</option>`;
                });
                catSelect.innerHTML = catHtml;
            }

            if (this.selfLearningCourses.length === 0) {
                grid.innerHTML = `
                    <div class="text-center py-5 text-muted w-100" style="grid-column: 1/-1;">
                        <i class="fa fa-folder-open-o fa-2x mb-2 text-muted d-block"></i>
                        <p class="font-weight-bold mb-1">No tutorials found</p>
                        <p class="text-muted" style="font-size:0.9rem;">There are no available courses matching your filter.</p>
                    </div>
                `;
                return;
            }

            let cardsHtml = "";
            this.selfLearningCourses.forEach((c) => {
                const coverImgHtml = c.cover_img
                    ? `<img class="sl-course-card-cover" src="${c.cover_img}" alt="${this.escapeHtml(c.name)}"/>`
                    : `<div class="sl-course-card-cover-placeholder"><i class="${c.icon || 'fa fa-graduation-cap'}"></i></div>`;

                const isCompleted = c.completion >= 100;
                let btnText = "Start Course";
                let btnIcon = "fa-play";
                let btnClass = "sl-course-btn-action btn-open-course";

                if (isCompleted) {
                    btnText = "Review Course";
                    btnIcon = "fa-check-circle";
                    btnClass = "sl-course-btn-action completed btn-open-course";
                } else if (c.completed_slides_count > 0 || c.completion > 0) {
                    btnText = "Resume Course";
                    btnIcon = "fa-play-circle";
                }

                cardsHtml += `
                    <div class="sl-course-card">
                        ${coverImgHtml}
                        <div class="sl-course-card-body">
                            <div class="sl-course-card-header">
                                <span class="sl-course-badge">
                                    <i class="fa fa-book"></i> ${c.total_slides} Lessons
                                </span>
                                ${c.code ? `<span class="sl-course-category-badge">${this.escapeHtml(c.code)}</span>` : ""}
                            </div>
                            <h4 class="sl-course-title" title="${this.escapeHtml(c.name)}">
                                ${this.escapeHtml(c.name)}
                            </h4>
                            <p class="sl-course-description" title="${this.escapeHtml(c.description)}">
                                ${this.escapeHtml(c.description)}
                            </p>
                            <div class="sl-course-progress-wrap">
                                <div class="sl-course-progress-stats">
                                    <span>${c.completion}% Completed</span>
                                    <span>${c.completed_slides_count}/${c.total_slides} Lessons</span>
                                </div>
                                <div class="sl-course-progress-bar">
                                    <div class="sl-course-progress-fill ${isCompleted ? 'completed' : ''}" style="width: ${c.completion}%;"></div>
                                </div>
                                <button class="${btnClass}" data-channel-id="${c.id}">
                                    <i class="fa ${btnIcon}"></i> ${btnText}
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            });
            grid.innerHTML = cardsHtml;
        } catch (err) {
            console.error("Error loading self learning courses:", err);
            const errMsg = err && (err.message || (err.data && err.data.message) || String(err));
            grid.innerHTML = `
                <div class="text-center py-5 text-danger w-100" style="grid-column: 1/-1;">
                    <i class="fa fa-exclamation-triangle fa-2x mb-2 d-block"></i>
                    <p class="font-weight-bold mb-1">Failed to load tutorials</p>
                    <p class="text-muted" style="font-size:0.85rem;">${this.escapeHtml(errMsg || "Please try again.")}</p>
                </div>
            `;
        }
    }

    async openCourseDetail(channelId) {
        this.currentCourseId = channelId;
        this.showSection("course_detail");
        const titleEl = this.$1("#course_detail_title");
        if (titleEl) titleEl.textContent = "Loading course...";
        const lessonsContainer = this.$1("#course_lessons_container");
        if (lessonsContainer) {
            lessonsContainer.innerHTML = `
                <div class="p-4 text-center text-muted">
                    <i class="fa fa-spinner fa-spin fa-2x mb-2 text-primary d-block"></i>
                    Loading lessons...
                </div>
            `;
        }
        const playerContainer = this.$1("#lesson_content_container");
        if (playerContainer) {
            playerContainer.innerHTML = `
                <div class="p-4 text-center text-muted">
                    <i class="fa fa-spinner fa-spin fa-2x mb-2 text-primary d-block"></i>
                    Loading player...
                </div>
            `;
        }

        try {
            const res = await this.orm.call("hr.employee", "get_self_learning_course_lessons", [channelId]);
            if (!res || res.status === "error") {
                if (titleEl) titleEl.textContent = "Course Not Available";
                if (lessonsContainer) lessonsContainer.innerHTML = `<div class="p-4 text-center text-danger">${this.escapeHtml((res && res.message) || "Course not found")}</div>`;
                return;
            }

            this.currentCourseData = res;
            if (titleEl) titleEl.textContent = res.channel_name || "Course Details";
            const breadcrumbEl = this.$1("#current_breadcrumb");
            if (breadcrumbEl) {
                const sectionLabel = this.selfLearningFilterType === "all" ? "All Training" : "Self Training";
                breadcrumbEl.textContent = `Dashboard > ${sectionLabel} > ${res.channel_name}`;
            }

            this.renderCourseLessonsList(res);

            let initialLesson = res.first_lesson;
            if (!initialLesson && res.sections && res.sections.length > 0 && res.sections[0].lessons && res.sections[0].lessons.length > 0) {
                initialLesson = res.sections[0].lessons[0];
            }

            if (initialLesson) {
                this.selectLesson(initialLesson.id);
            } else {
                if (playerContainer) {
                    playerContainer.innerHTML = `
                        <div class="p-4 text-center text-muted">
                            <i class="fa fa-info-circle fa-2x mb-2 text-muted d-block"></i>
                            No lessons available in this course.
                        </div>
                    `;
                }
            }
        } catch (err) {
            console.error("Error opening course detail:", err);
            if (lessonsContainer) {
                lessonsContainer.innerHTML = '<div class="p-4 text-center text-danger">Failed to load course lessons.</div>';
            }
        }
    }

    renderCourseLessonsList(courseData) {
        const container = this.$1("#course_lessons_container");
        if (!container) return;
        let html = "";
        (courseData.sections || []).forEach((sec) => {
            if (sec.name) {
                html += `<div class="sl-section-header">${this.escapeHtml(sec.name)}</div>`;
            }
            (sec.lessons || []).forEach((lesson) => {
                const statusIcon = lesson.is_completed
                    ? '<i class="fa fa-check-circle sl-lesson-status-icon completed"></i>'
                    : '<i class="fa fa-circle-o sl-lesson-status-icon"></i>';
                const activeClass = lesson.id === this.currentLessonId ? "active" : "";
                html += `
                    <div class="sl-lesson-item ${activeClass}" data-lesson-id="${lesson.id}">
                        <div class="sl-lesson-item-left">
                            <i class="${lesson.icon || 'fa fa-play-circle-o'} sl-lesson-item-icon"></i>
                            <span class="sl-lesson-item-title" title="${this.escapeHtml(lesson.name)}">${this.escapeHtml(lesson.name)}</span>
                        </div>
                        <div class="sl-lesson-item-right">
                            ${statusIcon}
                        </div>
                    </div>
                `;
            });
        });
        container.innerHTML = html || '<div class="p-4 text-center text-muted">No lessons found.</div>';
    }

    selectLesson(lessonId) {
        this.currentLessonId = lessonId;
        if (!this.currentCourseData) return;

        let lesson = null;
        for (const sec of (this.currentCourseData.sections || [])) {
            for (const l of (sec.lessons || [])) {
                if (l.id === lessonId) {
                    lesson = l;
                    break;
                }
            }
            if (lesson) break;
        }
        if (!lesson) return;

        this.$all(".sl-lesson-item").forEach((el) => {
            if (parseInt(el.dataset.lessonId, 10) === lessonId) {
                el.classList.add("active");
            } else {
                el.classList.remove("active");
            }
        });

        const titleEl = this.$1("#current_lesson_title");
        if (titleEl) {
            titleEl.textContent = lesson.name;
            titleEl.title = lesson.name;
        }

        this.updateMarkCompletedButton(lesson.is_completed);

        const playerContainer = this.$1("#lesson_content_container");
        if (!playerContainer) return;

        if (lesson.slide_category === "video" && lesson.embed_url) {
            playerContainer.innerHTML = `
                <div class="sl-video-wrapper w-100">
                    <iframe src="${this.escapeHtml(lesson.embed_url)}" allowfullscreen="1" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"></iframe>
                </div>
            `;
        } else if (lesson.slide_category === "video" && lesson.external_url) {
            playerContainer.innerHTML = `
                <div class="sl-video-wrapper w-100">
                    <iframe src="${this.escapeHtml(lesson.external_url)}" allowfullscreen="1"></iframe>
                </div>
            `;
        } else if (lesson.slide_category === "document") {
            playerContainer.innerHTML = `
                <iframe class="sl-doc-viewer" src="/web/content/slide.slide/${lesson.id}/document_binary_content" style="border:none; width:100%; height:550px; border-radius:8px;"></iframe>
            `;
        } else if (lesson.html_content) {
            playerContainer.innerHTML = `
                <div class="sl-doc-viewer" style="overflow-y:auto; max-height:550px; width:100%;">
                    ${this.cleanDescriptionHtml(lesson.html_content)}
                </div>
            `;
        } else {
            playerContainer.innerHTML = `
                <div class="text-center py-5 text-muted">
                    <i class="${lesson.icon || 'fa fa-file-text-o'} fa-3x mb-3 text-primary d-block"></i>
                    <h5 class="font-weight-bold text-dark">${this.escapeHtml(lesson.name)}</h5>
                    <p class="m-0 text-muted">This lesson does not contain embedded media.</p>
                </div>
            `;
        }
    }

    updateMarkCompletedButton(isCompleted) {
        const btn = this.$1("#btn_mark_completed");
        if (!btn) return;
        if (isCompleted) {
            btn.className = "btn btn-sm btn-success btn-mark-completed";
            btn.innerHTML = '<i class="fa fa-check-circle"></i> Completed';
            btn.dataset.completed = "true";
        } else {
            btn.className = "btn btn-sm btn-outline-primary btn-mark-completed";
            btn.innerHTML = '<i class="fa fa-circle-o"></i> Mark Completed';
            btn.dataset.completed = "false";
        }
    }

    async onMarkLessonCompletedClick(ev, matchEl) {
        if (!this.currentLessonId) return;
        const isCurrentlyCompleted = matchEl.dataset.completed === "true";
        if (isCurrentlyCompleted) {
            return;
        }

        try {
            matchEl.disabled = true;
            matchEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Updating...';
            const res = await this.orm.call("hr.employee", "mark_self_learning_lesson_completed", [this.currentLessonId]);
            if (res && res.status === "success") {
                for (const sec of (this.currentCourseData.sections || [])) {
                    for (const l of (sec.lessons || [])) {
                        if (l.id === this.currentLessonId) {
                            l.is_completed = true;
                            break;
                        }
                    }
                }
                this.updateMarkCompletedButton(true);

                const activeItem = this.$1(`.sl-lesson-item[data-lesson-id="${this.currentLessonId}"]`);
                if (activeItem) {
                    const rightEl = activeItem.querySelector(".sl-lesson-item-right");
                    if (rightEl) {
                        rightEl.innerHTML = '<i class="fa fa-check-circle sl-lesson-status-icon completed"></i>';
                    }
                }

                this.notification.add("Lesson marked as completed!", { type: "success" });
            } else {
                this.notification.add((res && res.message) || "Failed to mark lesson completed.", { type: "danger" });
            }
        } catch (err) {
            console.error("Error marking lesson completed:", err);
            this.notification.add("Failed to mark lesson completed.", { type: "danger" });
        } finally {
            matchEl.disabled = false;
        }
    }

    onBackToCoursesClick() {
        this.showSection(this.selfLearningFilterType === "all" ? "all_training" : "self_training");
    }

    onOpenCourseClick(ev, matchEl) {
        const channelId = parseInt(matchEl.dataset.channelId, 10);
        if (channelId) {
            this.openCourseDetail(channelId);
        }
    }

    onSelectLessonItemClick(ev, matchEl) {
        const lessonId = parseInt(matchEl.dataset.lessonId, 10);
        if (lessonId && lessonId !== this.currentLessonId) {
            this.selectLesson(lessonId);
        }
    }

    onRefreshSelfLearningClick() {
        this.renderSelfLearning(this.selfLearningFilterType, this.selfLearningSelectedCategoryId || "all");
    }

    onSelfLearningCategoryChange(ev) {
        const val = ev.target.value;
        this.selfLearningSelectedCategoryId = val;
        this.renderSelfLearning(this.selfLearningFilterType, val);
    }

    // ===== Sidebar (collapse / mobile / submenus / nav) =====
    initSidebar() {
        const isMobile = window.innerWidth < 992;
        if (!isMobile) {
            const collapsed = localStorage.getItem("hr_nav_collapsed") === "true";
            if (collapsed) {
                const sidebar = this.$1(".dashboard_sidebar");
                const icon = this.$1(".collapse-icon");
                if (sidebar) {
                    sidebar.classList.add("collapsed");
                    this.$all(".sidebar-nav-item.open").forEach((el) => el.classList.remove("open"));
                }
                if (icon) { icon.classList.remove("fa-arrow-left"); icon.classList.add("fa-arrow-right"); }
            }
        }
        if (this._resizeHandler) {
            window.removeEventListener("resize", this._resizeHandler);
        }
        this._resizeHandler = () => {
            if (window.innerWidth < 992) {
                const sidebar = this.$1(".dashboard_sidebar");
                if (sidebar) sidebar.classList.remove("collapsed");
            }
        };
        window.addEventListener("resize", this._resizeHandler);
    }

    onToggleSidebar() {
        if (window.innerWidth < 992) {
            this.onMobileClose();
            return;
        }
        const sidebar = this.$1(".dashboard_sidebar");
        const icon = this.$1(".collapse-icon");
        if (!sidebar) return;
        sidebar.classList.toggle("collapsed");
        const collapsed = sidebar.classList.contains("collapsed");
        if (icon) {
            if (collapsed) { icon.classList.remove("fa-arrow-left"); icon.classList.add("fa-arrow-right"); }
            else { icon.classList.remove("fa-arrow-right"); icon.classList.add("fa-arrow-left"); }
        }
        if (collapsed) {
            this.$all(".sidebar-nav-item.open").forEach((el) => el.classList.remove("open"));
        }
        localStorage.setItem("hr_nav_collapsed", String(collapsed));
    }

    onMobileOpen() {
        const sidebar = this.$1(".dashboard_sidebar");
        const wrapper = this.$1(".hr_dashboard_wrapper");
        if (sidebar) sidebar.classList.add("mobile-open");
        if (wrapper && !this.$1(".mobile-overlay")) {
            wrapper.insertAdjacentHTML("beforeend", '<div class="mobile-overlay active"></div>');
        }
    }

    onMobileClose() {
        const sidebar = this.$1(".dashboard_sidebar");
        if (sidebar) sidebar.classList.remove("mobile-open");
        this.$all(".mobile-overlay").forEach((el) => el.remove());
    }

    onSubmenuToggle(ev, matchEl) {
        const sidebar = this.$1(".dashboard_sidebar");
        if (sidebar && sidebar.classList.contains("collapsed")) {
            sidebar.classList.remove("collapsed");
            const icon = this.$1(".collapse-icon");
            if (icon) { icon.classList.remove("fa-arrow-right"); icon.classList.add("fa-arrow-left"); }
            localStorage.setItem("hr_nav_collapsed", "false");
        }
        const item = matchEl.closest(".sidebar-nav-item");
        if (item) item.classList.toggle("open");
    }

    onNavClick(ev, matchEl) {
        const section = matchEl.dataset.section || matchEl.dataset.action;
        this.$all(".sidebar-nav-btn").forEach((el) => el.classList.remove("active"));
        this.$all(".sidebar-submenu-btn").forEach((el) => el.classList.remove("active"));
        matchEl.classList.add("active");
        if (section) this.showSection(section);
        if (window.innerWidth < 992) this.onMobileClose();
    }

    onSubmenuAction(ev, matchEl) {
        const action = matchEl.dataset.action;
        this.$all(".sidebar-submenu-btn").forEach((el) => el.classList.remove("active"));
        this.$all(".sidebar-nav-btn").forEach((el) => el.classList.remove("active"));
        matchEl.classList.add("active");

        const uid = user.userId;
        const employeeId = this.state.employee ? this.state.employee.id : false;

        if (action === "leave_dashboard") {
            this.showSection("leaves");
        } else if (action === "my_leaves") {
            this.showSection("leaves");
        } else if (action === "pending_approval") {
            this.showSection("pending_approval");
        } else if (action === "my_attendances") {
            this.showSection("attendance");
        } else if (action === "manual_attendance") {
            this.showSection("manual_attendance");
        } else if (action === "manual_attendance_approve") {
            this.showSection("manual_attendance_approve");
        } else if (action === "team_attendance") {
            this.showSection("team_attendance");
        } else if (action === "holidays") {
            this.showSection("holidays");
        } else if (action === "my_payslips") {
            this.showSection("my_payslips");
        } else if (action === "payslip_recommendation") {
            this.showSection("payslip_recommendation");
        } else if (action === "requisition_request") {
            this.showSection("requisition_request");
        } else if (action === "requisition_department_approval") {
            this.showSection("requisition_department_approval");
        } else if (action === "my_resignation") {
            this.showSection("my_resignation");
        } else if (action === "resignation_approval") {
            this.showSection("resignation_approval");
        } else if (action === "self_training") {
            this.showSection("self_training");
        } else if (action === "all_training") {
            this.showSection("all_training");
        } else if (action) {
            this.action.doAction(action);
        }
        if (window.innerWidth < 992) this.onMobileClose();
    }

    // ===== Root-level delegated event dispatch (replaces the legacy
    // Backbone-style `events: {selector: handler}` map) =====
    onRootClick(ev) {
        // Timesheet combobox option selection
        const taskOption = ev.target.closest(".ts-task-option");
        if (taskOption) {
            this.onSelectTimesheetTaskOption(ev, taskOption);
            return;
        }
        const subtaskOption = ev.target.closest(".ts-subtask-option");
        if (subtaskOption) {
            this.onSelectTimesheetSubtaskOption(ev, subtaskOption);
            return;
        }

        // Timesheet combobox input click / toggle
        if (ev.target.closest("#ts_modal_task_input") || ev.target.closest("#ts_modal_task_combobox .ts-combobox-arrow")) {
            const input = this.$1("#ts_modal_task_input");
            this._renderTimesheetTaskDropdown(input ? input.value : "");
            this._showTaskDropdown();
        } else if (!ev.target.closest("#ts_modal_task_combobox")) {
            this._hideTaskDropdown();
            this._validateTimesheetTaskInput();
        }

        if (ev.target.closest("#ts_modal_subtask_input") || ev.target.closest("#ts_modal_subtask_combobox .ts-combobox-arrow")) {
            const input = this.$1("#ts_modal_subtask_input");
            this._renderTimesheetSubtaskDropdown(input ? input.value : "");
            this._showSubtaskDropdown();
        } else if (!ev.target.closest("#ts_modal_subtask_combobox")) {
            this._hideSubtaskDropdown();
            this._validateTimesheetSubtaskInput();
        }

        const dispatch = [
            [".sidebar_collapse_btn", "onToggleSidebar"],
            [".mobile_hamburger", "onMobileOpen"],
            [".mobile-overlay", "onMobileClose"],
            [".sidebar-nav-item.has-submenu > .sidebar-nav-btn.sidebar-submenu-toggle", "onSubmenuToggle"],
            [".sidebar-submenu-btn", "onSubmenuAction"],
            [".sidebar-nav-btn[data-section]", "onNavClick"],
            [".edit-profile-btn", "onEditProfile"],
            [".save-profile-btn", "onSaveProfile"],
            ["#btn_attendance_toggle", "onToggleAttendance"],
            ["#btn_filter_attendance", "onFilterAttendanceClick"],
            [".attendance-tracking-page-btn", "onAttendanceTrackingPageClick"],
            ["#btn_filter_team_attendance", "onFilterTeamAttendanceClick"],
            [".btn-team-attendance-details", "onTeamAttendanceDetailsClick"],
            ["#btn_team_attendance_back", "onTeamAttendanceBackClick"],
            [".team-attendance-employee-page-btn", "onTeamAttendanceEmployeePageClick"],
            [".team-attendance-detail-page-btn", "onTeamAttendanceDetailPageClick"],
            [".btn-request-leave", "onRequestLeave"],
            ["#btn_submit_leave_request", "onSubmitLeaveRequestClick"],
            [".btn-remove-lr-file", "onRemoveLeaveAttachmentClick"],
            [".btn-view-leave", "onViewLeave"],
            [".leave-history-page-btn", "onLeaveHistoryPageClick"],
            [".manual-attendance-page-btn", "onManualAttendancePageClick"],
            [".btn-view-manual-attendance", "onViewManualAttendance"],
            [".manual-attendance-approve-page-btn", "onManualAttendanceApprovePageClick"],
            [".btn-approve-manual-attendance", "onApproveManualAttendance"],
            [".btn-reject-manual-attendance", "onRejectManualAttendance"],
            ["#btn_submit_resignation", "onSubmitResignation"],
            [".btn-delete-my-resignation", "onDeleteMyResignationClick"],
            [".timesheet-filter-btn", "onTimesheetFilterBtnClick"],
            ["#btn_apply_timesheet_filter", "onApplyTimesheetFilterClick"],
            [".timesheet-page-btn", "onTimesheetPageClick"],
            ["#btn_open_timesheet_modal", "onOpenTimesheetModalClick"],
            ["#btn_submit_timesheet", "onSubmitTimesheetClick"],
            [".btn-view-timesheet", "onViewTimesheetClick"],
            [".btn-approve-pending-leave", "onApprovePendingLeaveClick"],
            [".btn-refuse-pending-leave", "onRefusePendingLeaveClick"],
            [".btn-view-pending-leave", "onViewPendingLeaveClick"],
            [".btn-apply-my-payslip", "onApplyMyPayslipClick"],
            [".btn-view-payslip", "onViewPayslipClick"],
            [".btn-approve-payslip-rec", "onApprovePayslipRecommendationClick"],
            [".btn-approve-resignation-action", "onApproveResignationClick"],
            [".btn-reject-resignation-action", "onRejectResignationClick"],
            [".btn-view-resignation-action", "onViewResignationClick"],
            [".btn-create-requisition", "onCreateRequisitionClick"],
            [".btn-view-requisition", "onViewRequisitionClick"],
            [".btn-confirm-requisition", "onConfirmRequisitionClick"],
            [".btn-approve-requisition", "onApproveRequisitionClick"],
            [".btn-reject-requisition", "onRejectRequisitionClick"],
            [".mp-avatar-edit-overlay", "onAvatarOverlayClick"],
            ['[data-toggle="modal"]', "onModalOpenTrigger"],
            ['[data-dismiss="modal"]', "onModalCloseTrigger"],
            [".modal-backdrop", "onModalBackdropClick"],
            [".btn-open-course", "onOpenCourseClick"],
            [".btn-back-to-courses", "onBackToCoursesClick"],
            ["#btn_refresh_self_learning", "onRefreshSelfLearningClick"],
            [".sl-lesson-item", "onSelectLessonItemClick"],
            ["#btn_mark_completed", "onMarkLessonCompletedClick"],
        ];
        for (const [selector, method] of dispatch) {
            const matchEl = ev.target.closest(selector);
            if (matchEl && this.rootRef.el && this.rootRef.el.contains(matchEl)) {
                this[method](ev, matchEl);
            }
        }
    }

    onRootInput(ev) {
        if (ev.target.closest("#ts_modal_task_input")) {
            this.onTimesheetTaskInput(ev);
        } else if (ev.target.closest("#ts_modal_subtask_input")) {
            this.onTimesheetSubtaskInput(ev);
        }
    }

    onRootKeydown(ev) {
        if (ev.key === "Enter") {
            if (ev.target.closest("#ts_modal_task_input")) {
                ev.preventDefault();
                const dropdown = this.$1("#ts_modal_task_dropdown");
                const firstOption = dropdown ? dropdown.querySelector(".ts-task-option") : null;
                if (firstOption) {
                    this.onSelectTimesheetTaskOption(ev, firstOption);
                }
            } else if (ev.target.closest("#ts_modal_subtask_input")) {
                ev.preventDefault();
                const dropdown = this.$1("#ts_modal_subtask_dropdown");
                const firstOption = dropdown ? dropdown.querySelector(".ts-subtask-option") : null;
                if (firstOption) {
                    this.onSelectTimesheetSubtaskOption(ev, firstOption);
                }
            }
        } else if (ev.key === "Escape") {
            this._hideTaskDropdown();
            this._hideSubtaskDropdown();
        }
    }

    onRootChange(ev) {
        if (ev.target.closest("#mp_avatar_upload")) {
            this.onAvatarFileChange(ev);
        } else if (ev.target.closest("#lr_modal_leave_type")) {
            this.onLeaveModalTypeChange(ev);
        } else if (ev.target.closest("#lr_modal_attachments")) {
            this.onLeaveModalFileChange(ev);
        } else if (
            ev.target.closest("#lr_modal_date_from") ||
            ev.target.closest("#lr_modal_date_to") ||
            ev.target.closest("#lr_modal_date_period") ||
            ev.target.closest("#lr_modal_hour_from") ||
            ev.target.closest("#lr_modal_hour_to") ||
            ev.target.closest("#lr_modal_sandwich_rule") ||
            ev.target.closest('input[name="lr_unit_mode"]')
        ) {
            this.onLeaveModalFieldChange(ev);
        } else if (ev.target.closest("#ts_modal_general_task")) {
            this.onTimesheetGeneralTaskChange(ev);
        } else if (ev.target.closest("#ts_modal_project_id")) {
            this.onTimesheetProjectChange(ev);
        } else if (ev.target.closest("#self_learning_category_filter")) {
            this.onSelfLearningCategoryChange(ev);
        }
    }

    onRootSubmit(ev) {
        const form = ev.target.closest("#manual_attendance_form");
        if (form) {
            ev.preventDefault();
            this.onSubmitManualAttendance(ev, form);
        }
    }
}

registry.category("actions").add("hr_dashboard", HrDashboard);
