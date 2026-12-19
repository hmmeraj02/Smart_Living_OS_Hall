/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const WEEKDAY_OPTIONS = [
    { key: "Saturday", bn: "শনিবার", en: "Saturday" },
    { key: "Sunday", bn: "রবিবার", en: "Sunday" },
    { key: "Monday", bn: "সোমবার", en: "Monday" },
    { key: "Tuesday", bn: "মঙ্গলবার", en: "Tuesday" },
    { key: "Wednesday", bn: "বুধবার", en: "Wednesday" },
    { key: "Thursday", bn: "বৃহস্পতিবার", en: "Thursday" },
    { key: "Friday", bn: "শুক্রবার", en: "Friday" },
];

const BN_DIGITS = ["০", "১", "২", "৩", "৪", "৫", "৬", "৭", "৮", "৯"];
function toBnDigits(val) {
    return String(val == null ? "" : val).replace(/\d/g, (d) => BN_DIGITS[Number(d)]);
}

function addDaysIso(iso, delta) {
    if (!iso) return "";
    const [y, m, d] = iso.split("-").map(Number);
    const dt = new Date(Date.UTC(y, (m || 1) - 1, (d || 1) + delta));
    return dt.toISOString().slice(0, 10);
}

export class DslHallCleaningRosterApp extends Component {
    static template = "dsl_hall_cleaning_roster.RosterApp";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.weekdayOptions = WEEKDAY_OPTIONS;

        this.state = useState({
            loading: true,
            saving: false,
            lang: "en",
            activeTab: "master",
            grayscale: false,
            selectedHallId: false,
            selectedWorkerSl: "1",
            selectedFloor: "2",
            selectedMatrixFloor: "2",
            doorSearch: "",
            dbSubTab: "notices",
            dbScheduleFloor: "2",
            searchStaff: "",
            rotationMap: {},
            rotationReasons: {},
            rotationStartDate: "",
            rotationEndDate: "",
            rotationPeriodBn: "",
            rotationNote: "",
            noticesDraft: {},
            onboardOpts: {
                startDate: "2026-12-14",
                endDate: "2027-01-12",
                includeExterior: true,
                relieverCount: 2,
                squadCount: 1,
            },
            dailyDateIso: "",
            dailyFloorFilter: "ALL",
            dailyBoard: {
                dateIso: "",
                dayNameEn: "",
                dayNameBn: "",
                backupCandidates: [],
                attendance: [],
                supervisor: {},
                roomLogs: [],
            },
            bundle: {
                needsOnboard: false,
                selectedHallId: false,
                halls: [],
                permissions: {},
                config: {},
                posts: [],
                floors: [],
                floorRoomsMap: {},
                floorRoomsMapEn: {},
                staffList: [],
                floorSchedules: {},
                dailyRoutine: [],
                roleRoutines: [],
                auxiliaryTasks: [],
                supervisorRows: [],
                masterMatrix: { dates: [], rows: [], specialRow: [], supervisorRow: [] },
                assignmentHistory: [],
                rotationLogs: [],
            },
        });

        onWillStart(async () => {
            await this.loadBundle();
        });
    }

    get isEn() {
        return this.state.lang === "en";
    }

    t(bn, en) {
        return this.state.lang === "en" ? en : bn;
    }

    fmtNum(val) {
        return this.state.lang === "en" ? String(val == null ? "" : val) : toBnDigits(val);
    }

    postLabel(fk) {
        const p = (this.state.bundle.posts || []).find((x) => x.code === fk);
        if (p) return this.isEn ? p.name : p.nameBn;
        return fk;
    }

    setLang(lang) {
        this.state.lang = lang;
    }

    async onSelectHall(ev) {
        const hid = Number(ev.target.value);
        this.state.selectedHallId = hid;
        await this.loadBundle(hid);
    }

    async loadBundle(hallId = null) {
        this.state.loading = true;
        try {
            const targetHall = hallId !== null ? hallId : (this.state.selectedHallId || null);
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "get_roster_bundle", [targetHall]);
            this._applyBundle(bundle);
        } finally {
            this.state.loading = false;
        }
    }

    _applyBundle(bundle) {
        this.state.bundle = bundle;
        this.state.selectedHallId = bundle.selectedHallId || false;
        const rot = {};
        for (const s of bundle.staffList || []) {
            rot[s.id] = s.floorKey;
        }
        this.state.rotationMap = rot;
        this.state.rotationReasons = {};
        if (bundle.config && bundle.config.rosterStartDate) {
            const nextStart = addDaysIso(bundle.config.rosterEndDate, 1);
            this.state.rotationStartDate = nextStart || bundle.config.rosterStartDate;
            this.state.rotationEndDate = nextStart ? addDaysIso(nextStart, 29) : bundle.config.rosterEndDate;
            this.state.dailyDateIso = this.state.dailyDateIso || bundle.config.rosterStartDate;
        }
        this.state.rotationPeriodBn = (bundle.config && bundle.config.rosterPeriodBn) || "";
        this.state.noticesDraft = { ...(bundle.config || {}) };
        const firstFl = (bundle.floors && bundle.floors[0] && bundle.floors[0].key) || "G";
        if (!(bundle.floors || []).some((f) => f.key === this.state.selectedFloor)) {
            this.state.selectedFloor = firstFl;
        }
        if (!(bundle.floors || []).some((f) => f.key === this.state.selectedMatrixFloor)) {
            this.state.selectedMatrixFloor = firstFl;
        }
        if (!(bundle.floors || []).some((f) => f.key === this.state.dbScheduleFloor)) {
            this.state.dbScheduleFloor = firstFl;
        }
        if (!(bundle.staffList || []).some((s) => String(s.sl) === String(this.state.selectedWorkerSl))) {
            this.state.selectedWorkerSl = (bundle.staffList[0] && String(bundle.staffList[0].sl)) || "1";
        }
    }

    async setTab(tab) {
        this.state.activeTab = tab;
        if (tab === "daily" && !this.state.bundle.needsOnboard) {
            await this.loadDailyBoard();
        }
    }

    triggerPrint() {
        window.print();
    }

    async downloadServerPdf(reportMethod) {
        const cfgId = this.state.bundle.config && this.state.bundle.config.id;
        if (!cfgId) return;
        const action = await this.orm.call("dsl.hall.cleaning.config", reportMethod, [[cfgId]]);
        if (action) {
            await this.action.doAction(action);
        }
    }

    async onboardCurrentHall() {
        if (!this.state.selectedHallId) return;
        this.state.saving = true;
        try {
            const o = this.state.onboardOpts;
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "onboard_hall", [
                this.state.selectedHallId,
                o.startDate,
                o.endDate,
                o.includeExterior,
                Number(o.relieverCount || 2),
                Number(o.squadCount || 1),
            ]);
            this._applyBundle(bundle);
            this.notification.add(this.t("নতুন হল সফলভাবে সেটআপ হয়েছে!", "Hall roster initialized!"), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async onToggleWeeklySwap(ev) {
        const checked = ev.target.checked;
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "toggle_weekly_swap", [checked, this.state.selectedHallId]);
            this._applyBundle(bundle);
            this.notification.add(this.t("সাপ্তাহিক রোটেশন হালনাগাদ হয়েছে।", "Weekly swap updated."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    openWorkerSchedule(sl) {
        this.state.selectedWorkerSl = String(sl);
        this.state.activeTab = "worker";
    }

    openFloorDoorCards(floorKey) {
        this.state.selectedFloor = String(floorKey);
        this.state.activeTab = "doors";
    }

    get filteredStaff() {
        const q = (this.state.searchStaff || "").trim().toLowerCase();
        const list = this.state.bundle.staffList || [];
        if (!q) return list;
        return list.filter(
            (s) =>
                (s.name && s.name.toLowerCase().includes(q)) ||
                (s.nameBn && s.nameBn.toLowerCase().includes(q)) ||
                (s.employeeId && s.employeeId.toLowerCase().includes(q)) ||
                (s.assignedRoleBn && s.assignedRoleBn.toLowerCase().includes(q)) ||
                (s.assignedRole && s.assignedRole.toLowerCase().includes(q))
        );
    }

    get selectedWorkers() {
        const list = this.state.bundle.staffList || [];
        if (this.state.selectedWorkerSl === "ALL") return list;
        const found = list.find((s) => String(s.sl) === String(this.state.selectedWorkerSl));
        return found ? [found] : list.slice(0, 1);
    }

    // ---- Role & Weekday Routine Merging (Front Page) ----
    _toMin(str) {
        const m = String(str || "").match(/(\d{1,2})[:.](\d{2})/);
        if (!m) return 9999;
        let h = Number(m[1]);
        if (h < 7) h += 12;
        return h * 60 + Number(m[2]);
    }

    getRoleRowsForDay(roleKey, dayEn) {
        const all = (this.state.bundle.roleRoutines || []).filter((r) => r.roleKey === roleKey);
        const base = all.filter((r) => r.dayEn === "All");
        const overrides = all.filter((r) => r.dayEn === dayEn);
        const toSpan = (str) => {
            const pts = String(str || "").split(/[–-]/);
            const s = this._toMin(pts[0] || "");
            const e = pts.length > 1 ? this._toMin(pts[pts.length - 1]) : s + 1;
            return [s, e > s ? e : s + 1];
        };
        const ovSpans = overrides.map((o) => toSpan(this.isEn ? o.timeEn : o.timeBn));
        const merged = [
            ...base.filter((b) => {
                const [bs, be] = toSpan(this.isEn ? b.timeEn : b.timeBn);
                return !ovSpans.some(([os, oe]) => bs < oe && os < be);
            }),
            ...overrides,
        ];
        return merged.sort((a, b) => this._toMin(a.timeEn || a.timeBn) - this._toMin(b.timeEn || b.timeBn));
    }

    getWorkerFrontRoutine(worker) {
        const fk = worker.floorKey || "";
        const useRole = fk === "G" || fk === "1" || !worker.isFloor;
        if (!useRole) {
            return {
                baseRows: (this.state.bundle.dailyRoutine || []).map((r) => ({
                    time: this.isEn ? r.timeRange : r.timeSlotBn,
                    work: this.isEn ? r.title : r.taskTitleBn,
                    detail: this.isEn ? r.details : r.taskDetailBn,
                })),
                changes: [],
            };
        }
        const rk = fk.startsWith("REL_") ? "REL" : fk;
        const base = this.getRoleRowsForDay(rk, "__none__");
        const baseSet = new Set(base.map((r) => `${r.timeEn}|${r.workEn}`));
        const changes = [];
        for (const wd of WEEKDAY_OPTIONS) {
            if (wd.key === worker.weeklyOff) continue;
            for (const r of this.getRoleRowsForDay(rk, wd.key)) {
                if (!baseSet.has(`${r.timeEn}|${r.workEn}`)) {
                    changes.push({
                        day: this.isEn ? wd.en : wd.bn,
                        time: this.isEn ? r.timeEn : r.timeBn,
                        work: this.isEn ? r.workEn : r.workBn,
                    });
                }
            }
        }
        return {
            baseRows: base.map((r) => ({
                time: this.isEn ? r.timeEn : r.timeBn,
                work: this.isEn ? r.workEn : r.workBn,
                detail: "",
            })),
            changes,
        };
    }

    getRelieverWeeklyRows(worker) {
        const staffList = this.state.bundle.staffList || [];
        const schedules = this.state.bundle.floorSchedules || {};
        return WEEKDAY_OPTIONS.map((wd) => {
            const isOff = worker.weeklyOff === wd.key;
            let covered = null;
            if (!isOff) {
                covered = staffList.find(
                    (s) => s.isRegular && s.weeklyOff === wd.key && s.substituteId === worker.employeeId
                );
            }
            const dates =
                !isOff && covered && schedules[covered.floorKey]
                    ? schedules[covered.floorKey].filter((d) => d.dayNameEn === wd.key)
                    : [];
            return {
                dayEn: wd.key,
                dayLabel: this.isEn ? wd.en : wd.bn,
                isOff,
                postLabel: isOff
                    ? this.t("সাপ্তাহিক ছুটি", "Weekly Off")
                    : covered
                    ? this.postLabel(covered.floorKey)
                    : this.t("সুপারভাইজারের নির্দেশে", "Per Supervisor"),
                coveredStaff: covered,
                datesText: dates.map((d) => (this.isEn ? d.dateIso : d.dateShortBn)).join(", "),
            };
        });
    }

    getWorkerScheduleRows(worker) {
        const schedules = this.state.bundle.floorSchedules || {};
        if (schedules[worker.floorKey]) {
            return schedules[worker.floorKey].map((row) => {
                if (row.dayNameEn === worker.weeklyOff) {
                    return {
                        ...row,
                        isWeeklyOff: true,
                        morningRoomsStr: this.t("সাপ্তাহিক ছুটি", "Weekly Off"),
                        starRoom: "",
                        specialTaskBn: this.t(
                            `বদলি: ${worker.designatedSubstituteBn}`,
                            `Relief: ${worker.designatedSubstitute}`
                        ),
                    };
                }
                return { ...row, isWeeklyOff: false };
            });
        }
        const refDays = Object.values(schedules)[0] || [];
        const allStaff = this.state.bundle.staffList || [];
        const canteenIso = (refDays.find((d) => d.dayNameEn === "Sunday") || refDays[0] || {}).dateIso;
        return refDays.map((d) => {
            if (d.dayNameEn === worker.weeklyOff) {
                return {
                    ...d,
                    isWeeklyOff: true,
                    morningRoomsStr: this.t("সাপ্তাহিক ছুটি", "Weekly Off"),
                    starRoom: "",
                    specialTaskBn: this.t("সাপ্তাহিক ছুটি", "Weekly Off"),
                };
            }
            if (worker.floorKey.startsWith("REL_") || worker.floorKey.startsWith("SQUAD_")) {
                const covered = allStaff.find(
                    (st) => st.isRegular && st.weeklyOff === d.dayNameEn && st.substituteId === worker.employeeId
                );
                if (covered && schedules[covered.floorKey]) {
                    const fRow = schedules[covered.floorKey].find((x) => x.dateIso === d.dateIso);
                    if (fRow) {
                        return {
                            ...fRow,
                            isWeeklyOff: false,
                            specialTaskBn: this.t(
                                `${covered.floorLabelBn}-এ বদলি (${covered.nameBn}-এর ছুটি)`,
                                `Relief at ${covered.floorLabel} (${covered.name}'s Off)`
                            ),
                        };
                    }
                }
            }
            if (worker.floorKey === "EXT_FRONT" || worker.floorKey === "EXT_BACK") {
                const isDust = d.dayNameEn === "Sunday" || d.dayNameEn === "Wednesday";
                return {
                    ...d,
                    isWeeklyOff: false,
                    morningRoomsStr: this.postLabel(worker.floorKey),
                    starRoom: this.t("ফটক ও ল্যাম্পপোস্ট", "Gates & Lampposts"),
                    specialTaskBn: isDust
                        ? this.t("০৯:৩০–১১:১০ কমন ডাস্টবিন ধোয়া", "09:30–11:10 Common Dustbin Area Wash")
                        : this.t("নিয়মিত বহির্ভাগ ও ড্রেন পরিষ্কার", "Regular exterior & drain cleaning"),
                };
            }
            const isCan = d.dateIso === canteenIso;
            const isThu = d.dayNameEn === "Thursday";
            return {
                ...d,
                isWeeklyOff: false,
                morningRoomsStr: this.t("নির্ধারিত তলার সিঁড়ি, জানালা ও ফিল্টার", "Assigned stairs, washroom fans & filters"),
                starRoom: isCan
                    ? this.t("ক্যান্টিন পরিষ্কার", "Canteen Deep Clean")
                    : isThu
                    ? this.t("ছাদ পরিষ্কার", "Roof Cleaning")
                    : this.t("সিঁড়ি ২য় রাউন্ড", "Stairs Round 2"),
                specialTaskBn: isCan
                    ? this.t("০২:০০–০৩:০০ হলের ক্যান্টিন পরিষ্কার", "02:00–03:00 Canteen Deep Clean")
                    : isThu
                    ? this.t("বিকালে ছাদ পরিষ্কার", "Afternoon Roof Cleaning")
                    : this.t("নিয়মিত সহায়ক রুটিন", "Regular Squad Routine"),
            };
        });
    }

    // ---- Door Cards with Exact Time Slots ----
    get doorCardsForSelectedFloor() {
        const fk = this.state.selectedFloor;
        const targetFloors = fk === "ALL" ? (this.state.bundle.floors || []).map((f) => f.key) : [fk];
        const q = (this.state.doorSearch || "").trim().toLowerCase();
        const slots = (this.state.bundle.dailyRoutine || []).filter((r) => r.category === "rooms");
        const starSlotObj = (this.state.bundle.dailyRoutine || []).find((r) => r.category === "star_room");
        const starTime = starSlotObj ? (this.isEn ? starSlotObj.timeRange : starSlotObj.timeSlotBn) : "03:10 - 04:00";

        const cards = [];
        for (const fKey of targetFloors) {
            const rooms = (this.isEn ? this.state.bundle.floorRoomsMapEn : this.state.bundle.floorRoomsMap)[fKey] || [];
            const sched = (this.state.bundle.floorSchedules || {})[fKey] || [];
            const staff = (this.state.bundle.staffList || []).find((s) => s.floorKey === fKey);
            for (const roomCode of rooms) {
                if (q && !roomCode.toLowerCase().includes(q)) continue;
                const visits = [];
                for (const day of sched) {
                    const mIdx = (day.morningRooms || []).findIndex(
                        (r) => r.trim() === roomCode.trim() || r.includes(roomCode.trim())
                    );
                    if (mIdx !== -1) {
                        const slObj = fKey === "1" ? (mIdx === 0 ? slots[0] : starSlotObj) : slots[mIdx];
                        visits.push({
                            dateText: this.isEn ? `${day.dateIso} (${day.dayNameEn.slice(0, 3)})` : `${day.dateDisplayBn} (${day.dayNameBn})`,
                            timeText: slObj ? (this.isEn ? slObj.timeRange : slObj.timeSlotBn) : starTime,
                            isStar: false,
                            worker: this.isEn ? day.activeWorkerName : day.activeWorkerNameBn,
                        });
                    }
                    if (day.starRoom && (day.starRoom.trim() === roomCode.trim() || day.starRoom.includes(roomCode.trim()))) {
                        visits.push({
                            dateText: this.isEn ? `${day.dateIso} (${day.dayNameEn.slice(0, 3)})` : `${day.dateDisplayBn} (${day.dayNameBn})`,
                            timeText: starTime,
                            isStar: true,
                            worker: this.isEn ? day.activeWorkerName : day.activeWorkerNameBn,
                        });
                    }
                }
                cards.push({
                    floorKey: fKey,
                    floorLabel: this.postLabel(fKey),
                    roomCode,
                    cleanerName: staff ? (this.isEn ? staff.name : staff.nameBn) : "-",
                    employeeId: staff ? staff.employeeId : "",
                    visits,
                });
            }
        }
        return cards;
    }

    // ---- Supervisor Routine Rows ----
    get supervisorRoutineRows() {
        const base = this.getRoleRowsForDay("SUPERVISOR", "__none__");
        const sun = this.getRoleRowsForDay("SUPERVISOR", "Sunday").filter(
            (x) => !base.some((b) => b.timeEn === x.timeEn && b.workEn === x.workEn)
        );
        const thu = this.getRoleRowsForDay("SUPERVISOR", "Thursday").filter(
            (x) => !base.some((b) => b.timeEn === x.timeEn && b.workEn === x.workEn)
        );
        return { base, sun, thu };
    }

    // ---- Daily Board Actions ----
    async loadDailyBoard(dateIso = null) {
        const d = dateIso || this.state.dailyDateIso || (this.state.bundle.config && this.state.bundle.config.rosterStartDate);
        if (!d) return;
        this.state.dailyDateIso = d;
        const data = await this.orm.call("dsl.hall.cleaning.config", "get_daily_board", [this.state.selectedHallId, d]);
        this.state.dailyBoard = data;
    }

    async onDailyDateChange(ev) {
        await this.loadDailyBoard(ev.target.value);
    }

    async markCleanerAbsent(staffId) {
        const candidates = this.state.dailyBoard.backupCandidates || [];
        const backupId = candidates[0] ? candidates[0].id : false;
        const status = backupId ? "absent_covered" : "absent_uncovered";
        this.state.dailyBoard = await this.orm.call("dsl.hall.cleaning.config", "set_daily_attendance", [
            this.state.selectedHallId,
            this.state.dailyBoard.dateIso,
            staffId,
            status,
            backupId,
            "",
        ]);
    }

    async markCleanerPresent(staffId) {
        this.state.dailyBoard = await this.orm.call("dsl.hall.cleaning.config", "set_daily_attendance", [
            this.state.selectedHallId,
            this.state.dailyBoard.dateIso,
            staffId,
            "present",
            false,
            "",
        ]);
    }

    async changeBackupStaff(staffId, ev) {
        const backupId = Number(ev.target.value) || false;
        this.state.dailyBoard = await this.orm.call("dsl.hall.cleaning.config", "set_daily_attendance", [
            this.state.selectedHallId,
            this.state.dailyBoard.dateIso,
            staffId,
            backupId ? "absent_covered" : "absent_uncovered",
            backupId,
            "",
        ]);
    }

    async toggleSupChecklist(field, ev) {
        const sup = this.state.dailyBoard.supervisor;
        if (!sup || !sup.id) return;
        sup[field] = ev.target.checked;
        const pyField = {
            corridorOk: "corridor_ok",
            washroomOk: "washroom_ok",
            roomCardSigned: "room_card_signed",
            stairsOk: "stairs_ok",
        }[field];
        await this.orm.call("dsl.hall.cleaning.config", "update_supervisor_checklist", [sup.id, { [pyField]: ev.target.checked }]);
    }

    get filteredDailyRoomLogs() {
        const logs = this.state.dailyBoard.roomLogs || [];
        if (this.state.dailyFloorFilter === "ALL") return logs;
        return logs.filter((r) => r.floorKey === this.state.dailyFloorFilter);
    }

    async changeRoomLogStatus(row, ev) {
        const newState = ev.target.value;
        const resDate = newState === "staff_busy" ? addDaysIso(this.state.dailyBoard.dateIso, 1) : false;
        this.state.dailyBoard = await this.orm.call("dsl.hall.cleaning.config", "save_room_log_status", [
            this.state.selectedHallId,
            this.state.dailyBoard.dateIso,
            row.floorKey,
            row.roomCode,
            row.isStarClean,
            newState,
            resDate,
            row.note || "",
        ]);
    }

    async markAllRemainingCleaned() {
        const fl = this.state.dailyFloorFilter === "ALL" ? false : this.state.dailyFloorFilter;
        this.state.dailyBoard = await this.orm.call("dsl.hall.cleaning.config", "mark_remaining_rooms_cleaned", [
            this.state.selectedHallId,
            this.state.dailyBoard.dateIso,
            fl,
        ]);
        this.notification.add(this.t("বাকি কক্ষগুলো সম্পন্ন হিসেবে সংরক্ষিত হয়েছে।", "Remaining rooms marked cleaned."), { type: "success" });
    }

    // ---- Hungarian Rotation ----
    onRotationFloorChange(staffId, ev) {
        this.state.rotationMap[staffId] = ev.target.value;
        this.state.rotationReasons[staffId] = this.t("অ্যাডমিন নির্ধারিত", "Admin Override");
    }

    async suggestHungarianRotation() {
        this.state.saving = true;
        try {
            const list = await this.orm.call("dsl.hall.cleaning.config", "suggest_hungarian_rotation", [this.state.selectedHallId]);
            const nextMap = { ...this.state.rotationMap };
            const reasons = {};
            for (const item of list) {
                nextMap[item.staffId] = item.suggestedPost;
                reasons[item.staffId] = this.isEn ? item.reasonEn : item.reasonBn;
            }
            this.state.rotationMap = nextMap;
            this.state.rotationReasons = reasons;
            this.notification.add(
                this.t("হানগেরিয়ান অ্যালগরিদম অনুযায়ী নতুন কর্মস্থল সাজানো হয়েছে।", "Hungarian rotation suggestion applied to draft."),
                { type: "info" }
            );
        } finally {
            this.state.saving = false;
        }
    }

    async applyRotation() {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "apply_floor_rotation", [
                this.state.rotationMap,
                this.state.rotationStartDate || false,
                this.state.rotationEndDate || false,
                this.state.rotationPeriodBn || false,
                this.state.rotationNote || "",
                this.state.selectedHallId,
            ]);
            this._applyBundle(bundle);
            this.state.rotationNote = "";
            this.notification.add(
                this.t("পালাবদল সংরক্ষিত ও ইতিহাসভুক্ত হয়েছে!", "Rotation validated, archived to history & regenerated!"),
                { type: "success" }
            );
        } finally {
            this.state.saving = false;
        }
    }

    // ---- PDF Links Index ----
    get pdfIndexRows() {
        const rows = [];
        let sl = 1;
        rows.push({ sl: sl++, category: this.t("মাস্টার রোস্টার", "Master Roster"), title: this.t("সম্পূর্ণ হল মাস্টার রোস্টার ও ম্যাট্রিক্স", "Full Hall Master Roster & Matrix"), format: "A4 Landscape", actionType: "master", reportMethod: "action_print_master_pdf" });
        rows.push({ sl: sl++, category: this.t("সুপারভাইজার রুটিন", "Supervisor Plan"), title: this.t("সুপারভাইজার রুটিন ও পরিদর্শন তালিকা", "Supervisor 2-Hr Routine & Inspection Plan"), format: "A4 (2-Sided)", actionType: "supervisor", reportMethod: "action_print_supervisor_pdf" });
        rows.push({ sl: sl++, category: this.t("সকল কর্মীর শিডিউল", "All Workers"), title: this.t("সকল কর্মীর ব্যক্তিগত শিডিউল একত্রে", `All Cleaners Combined (${(this.state.bundle.staffList || []).length} Staff)`), format: "A4 Duplex", actionType: "all_workers", targetId: "ALL", reportMethod: "action_print_all_workers_pdf" });
        for (const s of this.state.bundle.staffList || []) {
            rows.push({
                sl: sl++,
                category: this.t("কর্মীর শিডিউল", "Worker Schedule"),
                title: `${this.isEn ? s.name : s.nameBn} (${s.employeeId}) — ${this.postLabel(s.floorKey)}`,
                format: s.floorKey.startsWith("REL_") ? "A4 Relief" : "A4 (2-Sided)",
                actionType: "worker",
                targetId: String(s.sl),
            });
        }
        for (const f of this.state.bundle.floors || []) {
            const cnt = ((this.state.bundle.floorRoomsMap || {})[f.key] || []).length;
            rows.push({
                sl: sl++,
                category: this.t("রুমের দরজার কার্ড", "Room Door Cards"),
                title: `${this.postLabel(f.key)} — ${cnt} ${this.t("টি কক্ষ", "Rooms")}`,
                format: "A4 Cards",
                actionType: "floor_doors",
                targetId: f.key,
            });
        }
        return rows;
    }

    executePdfLink(row) {
        if (row.actionType === "master") this.state.activeTab = "master";
        else if (row.actionType === "supervisor") this.state.activeTab = "supervisor";
        else if (row.actionType === "all_workers") { this.state.selectedWorkerSl = "ALL"; this.state.activeTab = "worker"; }
        else if (row.actionType === "worker") { this.state.selectedWorkerSl = row.targetId; this.state.activeTab = "worker"; }
        else if (row.actionType === "floor_doors") { this.state.selectedFloor = row.targetId; this.state.activeTab = "doors"; }
        setTimeout(() => window.print(), 450);
    }

    // ---- Database CRUD Actions ----
    updateField(obj, field, ev) {
        obj[field] = ev.target.value;
    }

    async saveNotices() {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "update_config_notices", [this.state.noticesDraft, this.state.selectedHallId]);
            this._applyBundle(bundle);
            this.notification.add(this.t("সেটিংস সংরক্ষিত হয়েছে।", "Settings saved."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async saveStaff(staff) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "save_staff_row", [
                staff.id || false,
                {
                    name: staff.name,
                    nameBn: staff.nameBn,
                    employeeId: staff.employeeId,
                    weeklyOff: staff.weeklyOff,
                    floorKey: staff.floorKey,
                    assignedRoleBn: staff.assignedRoleBn,
                    auxiliaryResponsibilityBn: staff.auxiliaryResponsibilityBn,
                },
                this.state.selectedHallId,
            ]);
            this._applyBundle(bundle);
            this.notification.add(this.t("কর্মীর তথ্য সংরক্ষিত হয়েছে।", "Cleaner saved."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async addStaff() {
        await this.saveStaff({
            id: false,
            name: "New Cleaner",
            nameBn: "নতুন পরিচ্ছন্নতাকর্মী",
            employeeId: `ID-${(this.state.bundle.staffList || []).length + 1}`,
            weeklyOff: "Friday",
            floorKey: (this.state.bundle.posts && this.state.bundle.posts[0] && this.state.bundle.posts[0].code) || "G",
        });
    }

    async deleteStaff(id) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "delete_staff_row", [id, this.state.selectedHallId]);
            this._applyBundle(bundle);
        } finally {
            this.state.saving = false;
        }
    }

    async saveRoutine(r) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "save_routine_row", [r.id || false, r, this.state.selectedHallId]);
            this._applyBundle(bundle);
            this.notification.add(this.t("রুটিন সংরক্ষিত হয়েছে।", "Routine saved."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async addRoutine() {
        await this.saveRoutine({ id: false, timeRange: "04:30 - 05:00", timeSlotBn: "বিকাল ০৪:৩০ – ০৫:০০", duration: "30m", durationBn: "৩০ মিনিট", title: "New Task", taskTitleBn: "নতুন কাজ", details: "Details", taskDetailBn: "বিস্তারিত" });
    }

    async deleteRoutine(id) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "delete_routine_row", [id, this.state.selectedHallId]);
            this._applyBundle(bundle);
        } finally {
            this.state.saving = false;
        }
    }

    async saveAuxiliary(a) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "save_auxiliary_row", [a.id || false, a, this.state.selectedHallId]);
            this._applyBundle(bundle);
            this.notification.add(this.t("সহায়ক কাজ সংরক্ষিত হয়েছে।", "Auxiliary task saved."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async addAuxiliary() {
        await this.saveAuxiliary({ id: false, taskTitle: "New Task", taskTitleBn: "নতুন সহায়ক কাজ", frequency: "Weekly", frequencyBn: "সাপ্তাহিক", timeSlot: "10:00 - 10:30", timeSlotBn: "সকাল ১০:০০ – ১০:৩০", assignedStaff: "Squad", assignedStaffBn: "সহায়ক কর্মী" });
    }

    async deleteAuxiliary(id) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "delete_auxiliary_row", [id, this.state.selectedHallId]);
            this._applyBundle(bundle);
        } finally {
            this.state.saving = false;
        }
    }

    async saveScheduleLine(line) {
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "save_schedule_line", [
                line.id,
                {
                    morningRoomsStr: line.morningRoomsStr,
                    starRoom: line.starRoom,
                    activeWorkerNameBn: line.activeWorkerNameBn,
                    substituteNoteBn: line.substituteNoteBn,
                    specialTaskBn: line.specialTaskBn,
                },
                this.state.selectedHallId,
            ]);
            this._applyBundle(bundle);
            this.notification.add(this.t("শিডিউল সংরক্ষিত হয়েছে।", "Schedule line saved."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    async resetDefaultRoster() {
        if (!window.confirm(this.t("ডিফল্ট RASG-2 ডেটা রিসেট করবেন?", "Reset default RASG-2 Roster data?"))) return;
        this.state.saving = true;
        try {
            const bundle = await this.orm.call("dsl.hall.cleaning.config", "reset_default_roster", []);
            this._applyBundle(bundle);
            this.notification.add(this.t("ডিফল্ট ডেটা পুনরুদ্ধার হয়েছে।", "Default data restored."), { type: "success" });
        } finally {
            this.state.saving = false;
        }
    }

    openNativeModel(modelName, title) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: title,
            res_model: modelName,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("dsl_hall_cleaning_roster.roster_app", DslHallCleaningRosterApp);
