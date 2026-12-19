# -*- coding: utf-8 -*-
"""Manual "Manual Sync" wizard for dsl.student (specific registration numbers).

Preview (nothing written) -> Apply. All EduERP logic lives in
dsl.student.eduerp.sync.engine, shared with the nightly discovery cron.
"""
import json
import logging
import re
import time

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

REG_RE = re.compile(r"^\d{3}-\d{2}-\d{3}$")
MAX_IDS = 300
TIME_BUDGET = 150          # seconds spent calling EduERP in one click
MAX_CONSECUTIVE_FAILS = 5  # stop early if EduERP looks down


class DslStudentEduerpSyncLine(models.TransientModel):
    _name = "dsl.student.eduerp.sync.line"
    _description = "EduERP Student Sync Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one("dsl.student.eduerp.sync.wizard", ondelete="cascade")
    sequence = fields.Integer()
    reg_no = fields.Char(string="Registration No.")
    name = fields.Char(string="Name")
    action = fields.Selection(
        [
            ("create", "Create"),
            ("update", "Update (fill blanks)"),
            ("skip", "Already up to date"),
            ("not_found", "Not found in EduERP"),
            ("conflict", "Conflict"),
            ("error", "Error"),
            ("pending", "Not processed"),
        ],
        string="Action",
    )
    result = fields.Selection(
        [("created", "Created"), ("updated", "Updated"), ("failed", "Failed")],
        string="Result", readonly=True,
    )
    long_id = fields.Char(string="Student ID")
    long_id_source = fields.Selection(
        [("existing", "Existing"), ("derived", "Derived (verify)"), ("auto", "Auto CID")],
        string="ID Source",
    )
    semester_text = fields.Char(string="Semester")
    note = fields.Text(string="Note")
    student_id = fields.Many2one("dsl.student", string="Student", readonly=True)
    payload = fields.Text(string="Payload")  # EduERP basic-info JSON, kept for the apply phase


class DslStudentEduerpSyncWizard(models.TransientModel):
    _name = "dsl.student.eduerp.sync.wizard"
    _inherit = ["dsl.student.eduerp.sync.engine"]
    _description = "Manual Sync from EduERP"

    student_ids_text = fields.Text(
        string="Registration Numbers",
        help="One per line, or separated by commas/spaces. Format: 271-22-003. Maximum %s per run." % MAX_IDS,
    )
    fetch_photo = fields.Boolean(string="Fetch Photo", default=True)
    overwrite_existing = fields.Boolean(
        string="Overwrite Existing Data", default=False,
        help="Off: existing students only get their blank fields filled. "
             "On: profile fields are overwritten with EduERP values. "
             "Semester, Student ID and Active status are never changed on existing students.",
    )
    state = fields.Selection(
        [("draft", "Input"), ("preview", "Preview"), ("done", "Done")],
        default="draft",
    )
    line_ids = fields.One2many("dsl.student.eduerp.sync.line", "wizard_id", string="Lines")
    summary = fields.Html(string="Summary", readonly=True)
    can_apply = fields.Boolean(compute="_compute_can_apply")
    total_students = fields.Integer(string="Students in system", compute="_compute_totals")
    active_students = fields.Integer(string="Active students", compute="_compute_totals")

    @api.depends("state")
    def _compute_totals(self):
        Student = self.env["dsl.student"].with_context(active_test=False)
        total = Student.search_count([])
        active = Student.search_count([("active", "=", True)])
        for rec in self:
            rec.total_students = total
            rec.active_students = active

    @api.depends("line_ids.action", "state")
    def _compute_can_apply(self):
        for rec in self:
            rec.can_apply = rec.state == "preview" and any(
                l.action in ("create", "update") for l in rec.line_ids
            )

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _parse_ids(self):
        raw = re.split(r"[\s,;]+", (self.student_ids_text or "").strip())
        seen, ids = set(), []
        for token in raw:
            token = token.strip()
            if token and token not in seen:
                seen.add(token)
                ids.append(token)
        if not ids:
            raise UserError(_("Please enter at least one registration number."))
        if len(ids) > MAX_IDS:
            raise UserError(_(
                "Too many IDs (%(n)s). Maximum is %(m)s per run, please split the list.",
                n=len(ids), m=MAX_IDS,
            ))
        return ids

    # Phase 1: Preview -------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        ids = self._parse_ids()
        self.line_ids.unlink()
        Line = self.env["dsl.student.eduerp.sync.line"]
        cache, started, fails = {}, time.monotonic(), 0
        for seq, reg in enumerate(ids, start=1):
            line = {"wizard_id": self.id, "sequence": seq, "reg_no": reg}
            if not REG_RE.match(reg):
                line.update(action="error", note=_("Invalid format. Expected like 271-22-003."))
                Line.create(line)
                continue
            if time.monotonic() - started > TIME_BUDGET or fails >= MAX_CONSECUTIVE_FAILS:
                line.update(
                    action="pending",
                    note=_("Stopped (time limit or EduERP not responding). Run again for the rest."),
                )
                Line.create(line)
                continue
            try:
                plan = self.plan_one(reg, overwrite=self.overwrite_existing, cache=cache)
                fails = 0
            except Exception as exc:  # hub raises UserError after retries
                fails += 1
                line.update(action="error", note=str(exc)[:300])
                Line.create(line)
                continue
            line.update(
                action=plan["action"], name=plan.get("name"), note=plan.get("note"),
                long_id=plan.get("long_id"), long_id_source=plan.get("long_id_source"),
                semester_text=plan.get("semester_text"), student_id=plan.get("student") and plan["student"].id,
                payload=json.dumps(plan["payload"]) if plan.get("payload") else False,
            )
            Line.create(line)
        self.state = "preview"
        self._update_summary()
        return self._reopen()

    # Phase 2: Apply ----------------------------------------------------
    def action_apply(self):
        self.ensure_one()
        if self.state != "preview":
            raise UserError(_("Run Preview first."))
        # only one apply at a time, so double clicks cannot create duplicates
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext('dsl_student_eduerp_sync'))")
        for line in self.line_ids.filtered(lambda l: l.action in ("create", "update")):
            plan = {
                "action": line.action, "payload": json.loads(line.payload or "{}"),
                "student": line.student_id, "long_id": line.long_id, "long_id_source": line.long_id_source,
            }
            res = self.apply_one(
                line.reg_no, plan, overwrite=self.overwrite_existing,
                fetch_photo=self.fetch_photo, source="manual",
            )
            vals = {"result": res["result"]}
            if res["student"]:
                vals.update(student_id=res["student"].id, long_id=res["long_id"])
            if res["note"]:
                vals["note"] = ((line.note or "") + " | " + res["note"])[:500]
            line.write(vals)
        self.state = "done"
        self._update_summary()
        return self._reopen()

    def _update_summary(self):
        counts = {}
        for l in self.line_ids:
            key = l.result or l.action
            counts[key] = counts.get(key, 0) + 1
        labels = [
            ("create", "To create"), ("update", "To update"), ("skip", "Up to date"),
            ("not_found", "Not found"), ("conflict", "Conflicts"), ("error", "Errors"),
            ("pending", "Not processed"), ("created", "Created"), ("updated", "Updated"), ("failed", "Failed"),
        ]
        bits = ["<b>%s:</b> %s" % (lab, counts[k]) for k, lab in labels if counts.get(k)]
        self.summary = " &nbsp;|&nbsp; ".join(bits) or ""

    def action_view_students(self):
        self.ensure_one()
        students = self.line_ids.filtered(lambda l: l.result in ("created", "updated")).mapped("student_id")
        return {
            "type": "ir.actions.act_window",
            "name": _("Synced Students"),
            "res_model": "dsl.student",
            "view_mode": "kanban,list,form",
            "domain": [("id", "in", students.ids)],
            "target": "current",
        }

    def action_back(self):
        self.ensure_one()
        self.write({"state": "draft", "summary": False})
        self.line_ids.unlink()
        return self._reopen()
