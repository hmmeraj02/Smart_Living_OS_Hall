# -*- coding: utf-8 -*-
"""Nightly "Sync Student": discover new students in EduERP and create them locally.

EduERP has no "list students" endpoint, but registration numbers are structured
(semester(3)-program(2)-serial(3)) and serials are sequential. For every
(semester, program) pair we keep a cursor (last serial seen) and only ask EduERP
for the next few serials. A pair is "done" for the night after a few consecutive
misses. A look-ahead semester (the next one after the latest) is scanned too, so a
new intake is picked up as soon as admissions start.
"""
import json
import logging
import time
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .student_sync_engine import PROFILE_CODE, REG_RE

_logger = logging.getLogger(__name__)

LOCK_KEY = 7421903  # pg advisory lock: one discovery run at a time
MAX_CONSECUTIVE_FAILS = 5
MAX_CHAIN_RUNS_PER_DAY = 40
CURSOR_COOLDOWN_HOURS = 2
CRON_XMLID = "daffodil_edu_erp_api.ir_cron_eduerp_student_discovery"


def next_prefix(prefix):
    """263 -> 271 (three semesters per year)."""
    yy, n = int(prefix[:2]), int(prefix[2])
    return "%02d%d" % ((yy + 1) % 100, 1) if n >= 3 else "%02d%d" % (yy, n + 1)


class DslStudentEduerpSyncConfig(models.Model):
    _name = "dsl.student.eduerp.sync.config"
    _description = "Sync Student - Configuration"
    _inherit = ["dsl.student.eduerp.sync.engine"]
    _order = "id"

    name = fields.Char(string="Configuration Name", required=True, default="EduERP Student Sync")
    sync_enabled = fields.Boolean(
        string="Sync Enabled", default=False,
        help="Master switch for the nightly cron. Off: the cron does nothing.",
    )
    company_id = fields.Many2one("res.company", string="Company", default=lambda s: s.env.company)
    scan_semesters = fields.Integer(
        string="Semesters to Scan", default=3,
        help="Latest N semesters (by registration prefix) that are scanned every night. "
             "3 = current + previous two. A look-ahead semester is always added.",
    )
    gap_tolerance = fields.Integer(
        string="Gap Tolerance", default=8,
        help="Stop scanning a program after this many consecutive serials are not found.",
    )
    time_budget = fields.Integer(
        string="Time per Run (s)", default=240,
        help="One cron run stops after this many seconds and continues in a new run.",
    )
    fetch_photo = fields.Boolean(string="Fetch Photos", default=True)
    schedule_info = fields.Char(string="Schedule", compute="_compute_schedule_info")
    # the cron's own settings, editable here (written with sudo, shown to system admins).
    # Each non-stored field has its own compute/inverse so saving one does not protect
    # (and blank out in cache) its siblings during write().
    schedule_interval_number = fields.Integer(
        string="Run Every",
        compute="_compute_schedule_interval_number",
        inverse="_inverse_schedule_interval_number",
    )
    schedule_interval_type = fields.Selection(
        [("minutes", "Minutes"), ("hours", "Hours"), ("days", "Days"), ("weeks", "Weeks"), ("months", "Months")],
        string="Interval Unit",
        compute="_compute_schedule_interval_type",
        inverse="_inverse_schedule_interval_type",
    )
    schedule_nextcall = fields.Datetime(
        string="Next Run",
        compute="_compute_schedule_nextcall",
        inverse="_inverse_schedule_nextcall",
    )

    last_run_at = fields.Datetime(string="Last Run", readonly=True)
    last_run_state = fields.Selection(
        [("ok", "Completed"), ("partial", "Partially done"), ("failed", "Failed"), ("stopped", "Stopped"),
         ("disabled", "Disabled")],
        string="Last Result", readonly=True,
    )
    last_run_summary = fields.Char(string="Last Run Summary", readonly=True)

    cursor_ids = fields.One2many("dsl.student.eduerp.sync.cursor", "config_id", string="Scan Cursors")
    log_ids = fields.One2many("dsl.student.eduerp.sync.log", "config_id", string="Run Logs")
    conflict_ids = fields.One2many("dsl.student.eduerp.sync.conflict", "config_id", string="Conflicts")

    total_students = fields.Integer(compute="_compute_stats")
    active_students = fields.Integer(compute="_compute_stats")
    auto_created_total = fields.Integer(compute="_compute_stats")
    auto_created_today = fields.Integer(compute="_compute_stats")
    review_count = fields.Integer(compute="_compute_stats")
    cursor_count = fields.Integer(compute="_compute_stats")
    pending_cursor_count = fields.Integer(compute="_compute_stats")
    log_count = fields.Integer(compute="_compute_stats")
    conflict_count = fields.Integer(string="Open Conflicts", compute="_compute_stats")
    connector_state = fields.Selection(
        [("ok", "Connected"), ("off", "Connector disabled"), ("missing", "Connector missing")],
        compute="_compute_stats",
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    def _cron(self):
        cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
        return cron.sudo() if cron else cron

    def _cursor_cutoff(self):
        """Cursors checked before this timestamp are eligible for the next scheduled sweep.

        Uses a short cooldown (up to CURSOR_COOLDOWN_HOURS, capped at half the cron interval)
        so chained continuation runs skip cursors already scanned in the current sweep, while
        multi-run-per-day schedules (e.g. every 12 hours) still scan every cursor each run.
        """
        cron = self._cron()
        cooldown = timedelta(hours=CURSOR_COOLDOWN_HOURS)
        if cron and cron.interval_number:
            unit_map = {
                "minutes": timedelta(minutes=cron.interval_number),
                "hours": timedelta(hours=cron.interval_number),
                "days": timedelta(days=cron.interval_number),
                "weeks": timedelta(weeks=cron.interval_number),
                "months": timedelta(days=30 * cron.interval_number),
            }
            interval = unit_map.get(cron.interval_type)
            if interval:
                cooldown = min(cooldown, interval / 2)
        return fields.Datetime.now() - cooldown

    def _compute_schedule_info(self):
        cron = self._cron()
        for rec in self:
            if not cron:
                rec.schedule_info = _("Cron not installed")
                continue
            nxt = fields.Datetime.context_timestamp(rec, cron.nextcall).strftime("%d %b %Y, %H:%M") if cron.nextcall else "-"
            rec.schedule_info = _("Every %(n)s %(u)s, next run %(t)s") % {
                "n": cron.interval_number, "u": cron.interval_type, "t": nxt}

    def _compute_schedule_interval_number(self):
        cron = self._cron()
        val = cron.interval_number if cron else 1
        for rec in self:
            rec.schedule_interval_number = val

    def _compute_schedule_interval_type(self):
        cron = self._cron()
        val = cron.interval_type if cron else "days"
        for rec in self:
            rec.schedule_interval_type = val

    def _compute_schedule_nextcall(self):
        cron = self._cron()
        val = cron.nextcall if cron else False
        for rec in self:
            rec.schedule_nextcall = val

    def _write_cron_schedule(self, vals):
        if not vals:
            return
        if not self.env.is_superuser() and not self.env.user.has_group("base.group_system"):
            return
        cron = self._cron()
        if cron:
            cron.write(vals)
            self.invalidate_recordset(["schedule_info"])

    def _inverse_schedule_interval_number(self):
        for rec in self:
            if rec.schedule_interval_number:
                num = max(1, rec.schedule_interval_number)
                rec._write_cron_schedule({"interval_number": num})

    def _inverse_schedule_interval_type(self):
        for rec in self:
            if rec.schedule_interval_type:
                rec._write_cron_schedule({"interval_type": rec.schedule_interval_type})

    def _inverse_schedule_nextcall(self):
        for rec in self:
            if rec.schedule_nextcall:
                rec._write_cron_schedule({"nextcall": rec.schedule_nextcall})

    @api.depends("cursor_ids", "log_ids", "conflict_ids.state", "sync_enabled")
    def _compute_stats(self):
        Student = self.env["dsl.student"].with_context(active_test=False)
        today = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff = self._cursor_cutoff()
        total = Student.search_count([])
        active = Student.search_count([("active", "=", True)])
        auto = Student.search_count([("eduerp_sync_source", "=", "auto")])
        auto_today = Student.search_count([("eduerp_sync_source", "=", "auto"), ("create_date", ">=", today)])
        review = Student.search_count([("eduerp_id_review", "=", True)])
        try:
            conn = self.env["dsl.api.connector"].sudo().get_connector(PROFILE_CODE)
            conn_state = "ok" if conn.active else "off"
        except UserError:
            conn_state = "missing"
        for rec in self:
            rec.total_students, rec.active_students = total, active
            rec.auto_created_total, rec.auto_created_today, rec.review_count = auto, auto_today, review
            rec.cursor_count = len(rec.cursor_ids.filtered(lambda c: c.state == "active"))
            rec.pending_cursor_count = len(rec.cursor_ids.filtered(
                lambda c: c.state == "active" and (not c.last_checked or c.last_checked < cutoff)))
            rec.log_count = len(rec.log_ids)
            rec.conflict_count = len(rec.conflict_ids.filtered(lambda c: c.state == "open"))
            rec.connector_state = conn_state

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def _notify(self, message, kind="success", sticky=False):
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"title": _("Sync Student"), "message": message, "type": kind, "sticky": sticky},
        }

    def action_test_connection(self):
        self.ensure_one()
        sample = self.env["dsl.student"].search(
            [("student_registration_no", "=like", "___-__-___")], order="id desc", limit=1)
        reg = sample.student_registration_no or "232-15-068"
        try:
            data = self._fetch_json(PROFILE_CODE, "/v4/student/basic-info/%s" % reg)
        except Exception as exc:
            return self._notify(_("EduERP not reachable: %s") % str(exc)[:200], "danger", True)
        if data.get("status") == "success":
            return self._notify(_("Connected to EduERP. Test student %s found.") % reg)
        return self._notify(_("EduERP answered, but student %s was not found: %s") % (reg, data.get("message")), "warning")

    def action_sync_now(self):
        self.ensure_one()
        log = self.run_discovery(trigger="manual", budget=min(self.time_budget, 100), force=True)
        kind = {"ok": "success", "partial": "info"}.get(log.state, "danger")
        return self._notify(log.summary or _("Done"), kind, sticky=(kind == "danger"))

    def action_rebuild_cursors(self):
        self.ensure_one()
        self._seed_cursors()
        return self._notify(_("Scan cursors rebuilt from the student data (%s active).") % self.cursor_count)

    def action_view_cursors(self):
        self.ensure_one()
        return self._open("dsl.student.eduerp.sync.cursor", _("Scan Cursors"), [("config_id", "=", self.id)])

    def action_view_logs(self):
        self.ensure_one()
        return self._open("dsl.student.eduerp.sync.log", _("Sync Logs"), [("config_id", "=", self.id)])

    def action_view_conflicts(self):
        self.ensure_one()
        return self._open("dsl.student.eduerp.sync.conflict", _("Conflicts"),
                          [("config_id", "=", self.id), ("state", "=", "open")])

    def action_view_auto_students(self):
        return self._open("dsl.student", _("Auto-created Students"), [("eduerp_sync_source", "=", "auto")],
                          "kanban,list,form")

    def action_view_review_students(self):
        return self._open("dsl.student", _("Student IDs to Verify"), [("eduerp_id_review", "=", True)],
                          "list,kanban,form")

    def action_view_all_students(self):
        return self._open("dsl.student", _("Students"), [], "kanban,list,form")

    def action_open_manual(self):
        return self.env["ir.actions.actions"]._for_xml_id(
            "daffodil_edu_erp_api.action_dsl_student_eduerp_sync_wizard")

    def _open(self, model, name, domain, mode="list,form"):
        return {
            "type": "ir.actions.act_window", "name": name, "res_model": model,
            "view_mode": mode, "domain": domain, "context": {"active_test": False} if model == "dsl.student" else {},
        }

    # ------------------------------------------------------------------
    # Cron entry point
    # ------------------------------------------------------------------
    @api.model
    def _cron_run(self):
        for config in self.search([("sync_enabled", "=", True)]):
            config.run_discovery(trigger="cron")

    # ------------------------------------------------------------------
    # Cursors
    # ------------------------------------------------------------------
    def _seed_cursors(self):
        """Create / refresh cursors from the student data. Idempotent."""
        self.ensure_one()
        Cursor = self.env["dsl.student.eduerp.sync.cursor"]
        self.env.cr.execute(
            """
            SELECT substr(student_registration_no, 1, 3) AS sem,
                   substr(student_registration_no, 5, 2) AS prog,
                   max(substr(student_registration_no, 8, 3)::int) AS mx
              FROM dsl_student
             WHERE student_registration_no ~ '^[0-9]{3}-[0-9]{2}-[0-9]{3}$'
             GROUP BY 1, 2
            """
        )
        rows = self.env.cr.fetchall()
        if not rows:
            return
        prefixes = sorted({r[0] for r in rows}, reverse=True)
        window = prefixes[: max(1, self.scan_semesters)]
        wanted = {(r[0], r[1]): r[2] for r in rows if r[0] in window}
        # look-ahead: next semester, same programs as the latest one
        ahead = next_prefix(prefixes[0])
        for sem, prog, _mx in rows:
            if sem == prefixes[0]:
                wanted.setdefault((ahead, prog), 0)

        existing = {(c.sem_prefix, c.program): c for c in self.cursor_ids}
        vals = []
        for key, mx in wanted.items():
            cur = existing.get(key)
            if cur:
                upd = {}
                if mx > cur.last_serial:
                    upd["last_serial"] = mx
                if cur.state != "active":
                    upd["state"] = "active"
                if upd:
                    cur.write(upd)
            else:
                vals.append({"config_id": self.id, "sem_prefix": key[0], "program": key[1],
                             "last_serial": mx, "state": "active"})
        if vals:
            Cursor.create(vals)
        # semesters that left the window stop being scanned
        self.cursor_ids.filtered(lambda c: (c.sem_prefix, c.program) not in wanted and c.state == "active").write(
            {"state": "archived"})

    def _local_serials(self, sem, prog, above):
        self.env.cr.execute(
            """
            SELECT substr(student_registration_no, 8, 3)::int
              FROM dsl_student
             WHERE student_registration_no ~ '^[0-9]{3}-[0-9]{2}-[0-9]{3}$'
               AND substr(student_registration_no, 1, 3) = %s
               AND substr(student_registration_no, 5, 2) = %s
               AND substr(student_registration_no, 8, 3)::int > %s
            """,
            (sem, prog, above),
        )
        return {r[0] for r in self.env.cr.fetchall()}

    # ------------------------------------------------------------------
    # Discovery run
    # ------------------------------------------------------------------
    def run_discovery(self, trigger="cron", budget=None, force=False):
        """Scan cursors, create new students. Returns the run log record.

        force=True (manual button): ignore "already checked today", oldest cursor first.
        Commits after every student so a long run keeps its progress (skipped when
        context no_commit is set, used by tests).
        """
        self.ensure_one()
        Log = self.env["dsl.student.eduerp.sync.log"]
        commit = not self.env.context.get("no_commit")
        budget = budget or self.time_budget or 240
        started = time.monotonic()
        log = Log.create({"config_id": self.id, "trigger": trigger, "state": "ok"})

        if not self.sync_enabled and trigger == "cron":
            log.write({"state": "failed", "summary": _("Sync is disabled."), "end_at": fields.Datetime.now()})
            return log

        self.env.cr.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,))
        if not self.env.cr.fetchone()[0]:
            log.write({"state": "stopped", "summary": _("Another sync is already running."),
                       "end_at": fields.Datetime.now()})
            return log

        stats = {"probes": 0, "created": 0, "skipped": 0, "conflicts": 0, "errors": 0}
        notes, fails, finished = [], 0, True
        try:
            conn = self.env["dsl.api.connector"].sudo().get_connector(PROFILE_CODE)
            if not conn.active:
                raise UserError(_("The EduERP Student Profile connector is disabled in Integration Hub."))
            self._seed_cursors()
            if commit:
                self.env.cr.commit()

            cutoff = self._cursor_cutoff()
            cursors = self.cursor_ids.filtered(lambda c: c.state == "active")
            if not force:
                cursors = cursors.filtered(lambda c: not c.last_checked or c.last_checked < cutoff)
            cursors = cursors.sorted(lambda c: (c.last_checked or fields.Datetime.from_string("2000-01-01 00:00:00"),
                                                [-ord(ch) for ch in c.sem_prefix], c.program))
            ctx_self = self.with_company(self.company_id) if self.company_id else self
            cache = {}
            for cur in cursors:
                if time.monotonic() - started > budget:
                    finished = False
                    break
                if fails >= MAX_CONSECUTIVE_FAILS:
                    notes.append(_("Stopped: EduERP did not respond %s times in a row.") % fails)
                    finished = False
                    break
                done, fails = ctx_self._scan_cursor(cur, stats, notes, fails, cache, started, budget, commit)
                if not done:
                    finished = False
                    break
            state = "ok" if finished else ("failed" if fails >= MAX_CONSECUTIVE_FAILS else "partial")
        except Exception as exc:
            _logger.exception("EduERP student discovery failed")
            state = "failed"
            notes.append(str(exc)[:300])
        finally:
            self.env.cr.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))

        summary = _("Probes %(p)s, created %(c)s, conflicts %(f)s, errors %(e)s.",
                    p=stats["probes"], c=stats["created"], f=stats["conflicts"], e=stats["errors"])
        log.write({
            "state": state, "end_at": fields.Datetime.now(), "probes": stats["probes"],
            "created": stats["created"], "conflicts": stats["conflicts"], "errors": stats["errors"],
            "summary": summary, "note": "\n".join(notes)[:3000] or False,
        })
        self.write({"last_run_at": fields.Datetime.now(), "last_run_state": state, "last_run_summary": summary})
        if commit:
            self.env.cr.commit()

        # more to do (time budget hit)? continue in a fresh cron run, bounded per day
        if trigger == "cron" and state == "partial":
            today = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            runs_today = Log.search_count([("config_id", "=", self.id), ("trigger", "=", "cron"),
                                           ("start_at", ">=", today)])
            cron = self._cron()
            if cron and runs_today < MAX_CHAIN_RUNS_PER_DAY:
                cron._trigger(fields.Datetime.now() + timedelta(minutes=1))
        return log

    def _scan_cursor(self, cur, stats, notes, fails, cache, started, budget, commit):
        """Probe the next serials of one (semester, program). Returns (finished, consecutive_fails)."""
        misses, serial = 0, cur.last_serial
        local = self._local_serials(cur.sem_prefix, cur.program, cur.last_serial)
        while misses < max(1, self.gap_tolerance) and serial < 999:
            if time.monotonic() - started > budget:
                return False, fails
            serial += 1
            reg = "%s-%s-%03d" % (cur.sem_prefix, cur.program, serial)
            if serial in local:  # already in the system (e.g. imported): no EduERP call needed
                cur.last_serial, misses = serial, 0
                continue
            stats["probes"] += 1
            try:
                plan = self.plan_one(reg, cache=cache)
                fails = 0
            except Exception as exc:
                fails += 1
                stats["errors"] += 1
                if len(notes) < 20:
                    notes.append("%s: %s" % (reg, str(exc)[:150]))
                if fails >= MAX_CONSECUTIVE_FAILS:
                    return False, fails
                serial -= 1  # retry this serial on the next run
                break
            if plan["action"] == "not_found":
                misses += 1
                continue
            misses = 0
            cur.last_serial = serial
            if plan["action"] == "create":
                res = self.apply_one(reg, plan, fetch_photo=self.fetch_photo, source="auto")
                if res["result"] == "created":
                    stats["created"] += 1
                    cur.found_total += 1
                else:
                    stats["errors"] += 1
                    if len(notes) < 20:
                        notes.append("%s: %s" % (reg, res["note"]))
                if commit:
                    self.env.cr.commit()
            elif plan["action"] == "conflict":
                stats["conflicts"] += 1
                self.env["dsl.student.eduerp.sync.conflict"]._record(self, reg, plan)
                if commit:
                    self.env.cr.commit()
            else:
                stats["skipped"] += 1  # exists already (update/skip): never touched in auto mode
        cur.last_checked = fields.Datetime.now()
        if commit:
            self.env.cr.commit()
        return True, fails


class DslStudentEduerpSyncCursor(models.Model):
    _name = "dsl.student.eduerp.sync.cursor"
    _description = "Sync Student - Scan Cursor"
    _order = "sem_prefix desc, program"
    _sql_constraints = [
        ("uniq", "unique(config_id, sem_prefix, program)", "Cursor already exists for this semester/program."),
    ]

    config_id = fields.Many2one("dsl.student.eduerp.sync.config", required=True, ondelete="cascade", index=True)
    sem_prefix = fields.Char(string="Semester Code", required=True)
    program = fields.Char(string="Program", required=True)
    last_serial = fields.Integer(string="Last Serial")
    found_total = fields.Integer(string="Created by Sync")
    last_checked = fields.Datetime(string="Last Checked")
    state = fields.Selection([("active", "Active"), ("archived", "Out of scan window")], default="active")
    next_reg = fields.Char(string="Next to Check", compute="_compute_next_reg")

    @api.depends("sem_prefix", "program", "last_serial")
    def _compute_next_reg(self):
        for rec in self:
            rec.next_reg = "%s-%s-%03d" % (rec.sem_prefix, rec.program, (rec.last_serial or 0) + 1)


class DslStudentEduerpSyncLog(models.Model):
    _name = "dsl.student.eduerp.sync.log"
    _description = "Sync Student - Run Log"
    _order = "start_at desc, id desc"

    config_id = fields.Many2one("dsl.student.eduerp.sync.config", required=True, ondelete="cascade", index=True)
    start_at = fields.Datetime(string="Started", default=fields.Datetime.now)
    end_at = fields.Datetime(string="Finished")
    trigger = fields.Selection([("cron", "Scheduled cron"), ("manual", "Sync Now button")], string="Trigger")
    state = fields.Selection(
        [("ok", "Completed"), ("partial", "Partially done"), ("failed", "Failed"), ("stopped", "Stopped")],
        string="Result",
    )
    probes = fields.Integer(string="EduERP Lookups")
    created = fields.Integer(string="Created")
    conflicts = fields.Integer(string="Conflicts")
    errors = fields.Integer(string="Errors")
    summary = fields.Char(string="Summary")
    note = fields.Text(string="Details")
    duration = fields.Float(string="Duration (min)", compute="_compute_duration")

    @api.depends("start_at", "end_at")
    def _compute_duration(self):
        for rec in self:
            rec.duration = ((rec.end_at - rec.start_at).total_seconds() / 60.0) if rec.start_at and rec.end_at else 0.0


class DslStudentEduerpSyncConflict(models.Model):
    _name = "dsl.student.eduerp.sync.conflict"
    _description = "Sync Student - Conflict"
    _inherit = ["dsl.student.eduerp.sync.engine"]
    _order = "state, id desc"
    _rec_name = "reg_no"
    _sql_constraints = [("reg_uniq", "unique(reg_no)", "A conflict already exists for this registration number.")]

    config_id = fields.Many2one("dsl.student.eduerp.sync.config", required=True, ondelete="cascade", index=True)
    reg_no = fields.Char(string="Registration No.", required=True, index=True)
    eduerp_name = fields.Char(string="Name in EduERP")
    eduerp_email = fields.Char(string="Email in EduERP")
    eduerp_mobile = fields.Char(string="Mobile in EduERP")
    reason = fields.Char(string="Why it was not created")
    matched_student_id = fields.Many2one("dsl.student", string="Existing Student", ondelete="set null")
    matched_reg_no = fields.Char(related="matched_student_id.student_registration_no", string="Existing Reg. No.")
    matched_name = fields.Char(related="matched_student_id.name", string="Existing Name")
    payload = fields.Text(string="EduERP Data")
    state = fields.Selection(
        [("open", "Open"), ("created", "Created"), ("ignored", "Ignored")], default="open", index=True)
    first_seen = fields.Datetime(default=fields.Datetime.now)
    created_student_id = fields.Many2one("dsl.student", string="Created Student", readonly=True)

    @api.model
    def _record(self, config, reg, plan):
        """Store (or refresh) a conflict found by the sync. Never reopens an ignored/created one."""
        data = plan.get("payload") or {}
        vals = {
            "config_id": config.id, "reg_no": reg, "reason": plan.get("note"),
            "eduerp_name": plan.get("name"), "eduerp_email": data.get("email"),
            "eduerp_mobile": data.get("mobile"),
            "matched_student_id": plan.get("student") and plan["student"].id or False,
            "payload": json.dumps(data),
        }
        existing = self.search([("reg_no", "=", reg)], limit=1)
        if existing:
            if existing.state == "open":
                existing.write({k: v for k, v in vals.items() if k != "config_id"})
            return existing
        return self.create(vals)

    def action_open_matched(self):
        self.ensure_one()
        if not self.matched_student_id:
            raise UserError(_("No existing student is linked to this conflict."))
        return {"type": "ir.actions.act_window", "res_model": "dsl.student",
                "res_id": self.matched_student_id.id, "view_mode": "form", "target": "current"}

    def action_create_without_email(self):
        """Create the student anyway, without the clashing email (the other record keeps it)."""
        self.ensure_one()
        if self.state != "open":
            raise UserError(_("This conflict is already handled."))
        plan = self.plan_one(self.reg_no, match_email=False)
        if plan["action"] != "create":
            raise UserError(_("Cannot create: %s") % (plan.get("note") or plan["action"]))
        res = self.apply_one(self.reg_no, plan, fetch_photo=True, source="auto", drop_email=True)
        if res["result"] != "created":
            raise UserError(_("Creation failed: %s") % res["note"])
        res["student"].message_post(body=_(
            "Created from a sync conflict without email (EduERP email %(e)s belongs to %(o)s).",
            e=self.eduerp_email, o=self.matched_name or "-"))
        self.write({"state": "created", "created_student_id": res["student"].id})
        return {"type": "ir.actions.act_window", "res_model": "dsl.student", "res_id": res["student"].id,
                "view_mode": "form", "target": "current"}

    def action_ignore(self):
        self.write({"state": "ignored"})
        return True

    def action_reopen(self):
        self.write({"state": "open"})
        return True
