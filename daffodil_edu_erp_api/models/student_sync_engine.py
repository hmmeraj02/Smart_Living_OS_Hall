# -*- coding: utf-8 -*-
"""Shared engine for pulling students from EduERP into dsl.student.

Used by the manual wizard, the nightly discovery cron and the config screen.
EduERP is only ever read (GET) through the Integration Hub connectors:

  * eduerp_student_profile  GET /v4/student/basic-info/{reg}   profile / existence
  * eduerp_student_details  GET /studentDetails                photo (optional)

Identifiers
  Registration No.  232-15-068            (EduERP "studentId")
  Student ID        0242320005101068      024 + semester(3) + 00 + program code(5) + serial(3)
                    the program code is learned from existing students (see _program_code_lookup).
"""
import base64
import json
import logging
import re
from datetime import datetime

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import image_process

_logger = logging.getLogger(__name__)

PROFILE_CODE = "eduerp_student_profile"
DETAILS_CODE = "eduerp_student_details"
REG_RE = re.compile(r"^\d{3}-\d{2}-\d{3}$")
PHOTO_PLACEHOLDER = "ZmlsZSBub3QgZm91bmQ="  # base64 of "file not found"
MIN_SUPPORT = 5   # existing students needed to trust a program code
MIN_SHARE = 0.9
PHOTO_MAX_SIZE = (512, 512)


class DslStudentEduerpSyncEngine(models.AbstractModel):
    _name = "dsl.student.eduerp.sync.engine"
    _description = "EduERP Student Sync Engine"

    # ------------------------------------------------------------------
    # EduERP access
    # ------------------------------------------------------------------
    def _fetch_json(self, connector_code, path, params=None):
        connector = self.env["dsl.api.connector"].sudo().get_connector(connector_code)
        # is_test: keeps bulk calls out of the hub health stats.
        # log_response=False: responses hold personal data, don't store them in the call log.
        response = connector.request("GET", path, params=params, is_test=True, log_response=False)
        try:
            return response.json()
        except ValueError:
            return {}

    def _fetch_photo(self, reg):
        """Photo as base64 text (resized), or False."""
        connector = self.env["dsl.api.connector"].sudo().get_connector(DETAILS_CODE)
        if not connector.active or not connector.password:
            return False  # client secret not configured / connector off: skip photo silently
        try:
            data = self._fetch_json(DETAILS_CODE, "/studentDetails", params={
                "clientId": connector.username, "clientSecret": connector.password, "studentId": reg,
            })
        except Exception as exc:
            _logger.info("EduERP photo fetch failed for %s: %s", reg, exc)
            return False
        photo = data.get("studentPhoto")
        if not photo or photo == PHOTO_PLACEHOLDER:
            return False
        try:
            raw = base64.b64decode(photo, validate=True)
            # keep the database small: ~190 KB originals become a few tens of KB
            return base64.b64encode(image_process(raw, size=PHOTO_MAX_SIZE, quality=85))
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Identifier rules
    # ------------------------------------------------------------------
    def _program_code_lookup(self, program_2digit, cache):
        """5-char program part of the long Student ID, learned from existing students.

        Returned only when enough existing students agree on it.
        """
        if program_2digit in cache:
            return cache[program_2digit]
        self.env.cr.execute(
            """
            SELECT substr(student_id_string, 9, 5) AS mid, count(*)
              FROM dsl_student
             WHERE student_id_string ~ '^[0-9]{16}$'
               AND student_registration_no ~ '^[0-9]{3}-[0-9]{2}-[0-9]{3}$'
               AND substr(student_registration_no, 5, 2) = %s
             GROUP BY 1 ORDER BY 2 DESC
            """,
            (program_2digit,),
        )
        rows = self.env.cr.fetchall()
        total = sum(r[1] for r in rows)
        mid = None
        if rows and rows[0][1] >= MIN_SUPPORT and rows[0][1] / total >= MIN_SHARE:
            mid = rows[0][0]
        cache[program_2digit] = mid
        return mid

    def _derive_long_id(self, reg, cache):
        mid = self._program_code_lookup(reg[4:6], cache)
        if not mid:
            return None
        return "024" + reg[:3] + "00" + mid + reg[7:10]

    def _resolve_semester(self, reg, data):
        """Admission semester from the registration prefix (YY + n); type from EduERP."""
        yy, n = reg[:2], int(reg[2])
        per_year = str(data.get("noOfSemesterPerYear") or "")
        type_name = {"3": "Tri-Semester", "2": "Bi-Semester"}.get(per_year)
        sem_type = self.env["dsl.semester.type"].search([("name", "=", type_name)], limit=1) if type_name else False
        semester = False
        if sem_type:
            semester = self.env["dsl.semester"].search(
                [("semester_type_id", "=", sem_type.id), ("semester_no", "=", n)], limit=1
            )
        year = "20" + yy
        valid = [k for k, _v in self.env["dsl.student"]._fields["semester_year"]._description_selection(self.env)]
        return sem_type, semester, (year if year in valid else False)

    @staticmethod
    def _split_name(full):
        parts = (full or "").split()
        if not parts:
            return "", "", ""
        if len(parts) == 1:
            return parts[0], "", ""
        if len(parts) == 2:
            return parts[0], "", parts[1]
        return parts[0], " ".join(parts[1:-1]), parts[-1]

    def _build_vals(self, reg, data):
        """Profile values from the EduERP basic-info payload (no ids, no semester)."""
        first, middle, last = self._split_name(
            " ".join(filter(None, [data.get("firstName"), data.get("lastName")]))
        )
        gender = (data.get("gender") or "").strip().lower()
        blood = (data.get("bloodGroup") or "").strip().lower()
        blood_keys = [k for k, _v in self.env["dsl.student"]._fields["blood_group"]._description_selection(self.env)]
        dob = False
        if data.get("birthDate"):
            try:
                dob = datetime.strptime(str(data["birthDate"])[:10], "%Y-%m-%d").date()
            except ValueError:
                dob = False
        country = self.env["res.country"].search([("code", "=", "BD")], limit=1)
        vals = {
            "first_name": first or False,
            "middle_name": middle or False,
            "last_name": last or False,
            "gender": gender if gender in ("male", "female", "other") else False,
            "blood_group": blood if blood in blood_keys else False,
            "date_of_birth": dob,
            "email": (data.get("email") or "").strip() or False,
            "mobile": (data.get("mobile") or "").strip() or False,
            "phone": (data.get("mobile") or "").strip() or False,
            "street": (data.get("presentHouse") or "").strip() or False,
            "country_id": country.id if country else False,
        }
        return {k: v for k, v in vals.items() if v}

    def _find_existing(self, reg, data, derived_id, match_email=True):
        Student = self.env["dsl.student"].with_context(active_test=False)
        found = Student.search([("student_registration_no", "=", reg)])
        if not found and derived_id:
            found = Student.search([("student_id_string", "=", derived_id)])
            if found and found.student_registration_no and found.student_registration_no != reg:
                return found, "ID %s belongs to student %s" % (derived_id, found.student_registration_no)
        email = (data.get("email") or "").strip()
        if not found and email and match_email:
            by_mail = Student.search([("email", "=ilike", email)])
            if len(by_mail) == 1 and not by_mail.student_registration_no:
                found = by_mail
            elif by_mail:
                return by_mail, "Email %s is used by another student record" % email
        if len(found) > 1:
            return found, "Multiple students match (%s)" % ", ".join(found.mapped("name"))
        return found, None

    # ------------------------------------------------------------------
    # Plan (read only) and apply (write)
    # ------------------------------------------------------------------
    def plan_one(self, reg, overwrite=False, cache=None, match_email=True):
        """Look one student up in EduERP and decide what would happen. Writes nothing.

        Raises (UserError from the hub) when EduERP cannot be reached.
        Returns a dict: action, name, payload, long_id, long_id_source, semester_text, note, student.
        """
        cache = {} if cache is None else cache
        Student = self.env["dsl.student"].with_context(active_test=False)
        data = self._fetch_json(PROFILE_CODE, "/v4/student/basic-info/%s" % reg)
        if data.get("status") != "success":
            return {"action": "not_found", "note": data.get("message") or _("EduERP returned no student.")}

        derived = self._derive_long_id(reg, cache)
        existing, problem = self._find_existing(reg, data, derived, match_email=match_email)
        sem_type, semester, year = self._resolve_semester(reg, data)
        plan = {
            "name": " ".join(filter(None, [data.get("firstName"), data.get("lastName")])),
            "payload": data,
            "semester_text": "%s %s" % (semester.display_name if semester else "-", year or ""),
            "student": existing[:1],
        }
        warn = []
        if str(data.get("semesterId") or "") and str(data.get("semesterId")) != reg[:3]:
            warn.append(_("EduERP semesterId %(a)s differs from reg prefix %(b)s (using prefix).",
                          a=data.get("semesterId"), b=reg[:3]))
        if not semester:
            warn.append(_("Semester could not be resolved."))

        if problem:
            plan.update(action="conflict", note=problem)
        elif existing:
            missing = [f for f, v in self._build_vals(reg, data).items() if not existing[f]]
            no_reg = not existing.student_registration_no
            plan.update(long_id=existing.student_id_string, long_id_source="existing")
            if overwrite or missing or no_reg:
                plan["action"] = "update"
                plan["note"] = (
                    _("Will overwrite profile fields.") if overwrite
                    else _("Will fill: %s") % ", ".join(missing + (["registration no"] if no_reg else []))
                )
            else:
                plan.update(action="skip", note=_("Nothing to fill."))
        else:
            if derived and not Student.search_count([("student_id_string", "=", derived)]):
                plan.update(long_id=derived, long_id_source="derived")
            else:
                plan["long_id_source"] = "auto"
                warn.append(_("Long Student ID not derived: an automatic CID number will be used."))
            plan["action"] = "create"
        if warn:
            plan["note"] = " | ".join(filter(None, [plan.get("note")] + warn))
        return plan

    def apply_one(self, reg, plan, overwrite=False, fetch_photo=True, source="manual", drop_email=False):
        """Create / fill the student described by plan. Isolated in a savepoint.

        Returns dict(result in created/updated/failed, student, long_id, note).
        """
        data = plan.get("payload") or {}
        Student = self.env["dsl.student"].with_context(
            mail_create_nosubscribe=True, mail_create_nolog=True, tracking_disable=True,
        )
        stamp = _("Synced from EduERP (%(src)s) on %(dt)s by %(user)s.",
                  src=source, dt=fields.Datetime.now(), user=self.env.user.name)
        try:
            with self.env.cr.savepoint():
                vals = self._build_vals(reg, data)
                if drop_email:
                    vals.pop("email", None)
                if plan["action"] == "update":
                    student = plan["student"]
                    if not overwrite:
                        vals = {k: v for k, v in vals.items() if not student[k]}
                    if not student.student_registration_no:
                        vals["student_registration_no"] = reg
                    vals.update(is_sync_eduerp=True, is_sync_eduerp_note=stamp)
                    student.write(vals)
                    return {"result": "updated", "student": student, "long_id": student.student_id_string, "note": ""}

                # create: re-check right before writing (another user/cron may have created it)
                if Student.with_context(active_test=False).search_count([("student_registration_no", "=", reg)]):
                    raise UserError(_("Student %s already exists (created meanwhile).") % reg)
                sem_type, semester, year = self._resolve_semester(reg, data)
                vals.update(
                    student_registration_no=reg,
                    is_sync_eduerp=True,
                    is_sync_eduerp_note=stamp,
                    active=True,
                    is_alumni=bool(data.get("passOutDate")),
                    eduerp_sync_source=source,
                    eduerp_id_review=plan.get("long_id_source") in ("derived", "auto"),
                )
                if plan.get("long_id_source") == "derived" and plan.get("long_id"):
                    vals["student_id_string"] = plan["long_id"]
                if sem_type:
                    vals["semester_type_id"] = sem_type.id
                if semester:
                    vals["semester_id"] = semester.id
                if year:
                    vals["semester_year"] = year
                if fetch_photo:
                    photo = self._fetch_photo(reg)
                    if photo:
                        vals["picture"] = photo
                student = Student.create(vals)
                src_label = {"derived": _("derived - please verify"), "auto": _("automatic CID")}.get(
                    plan.get("long_id_source"), "")
                student.message_post(body=_(
                    "Created from EduERP sync (%(src)s). Student ID: %(sid)s %(lbl)s",
                    src=source, sid=student.student_id_string, lbl=("(%s)" % src_label) if src_label else ""))
                return {"result": "created", "student": student, "long_id": student.student_id_string, "note": ""}
        except Exception as exc:
            _logger.warning("EduERP student sync failed for %s: %s", reg, exc)
            return {"result": "failed", "student": self.env["dsl.student"], "long_id": False, "note": str(exc)[:500]}
