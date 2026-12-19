# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

import logging
_logger = logging.getLogger(__name__)


class DslStudentSupervisor(models.Model):
    _name = "dsl.student.supervisor"
    _description = "Student Supervisor History"
    _order = "start_date desc"

    student_id = fields.Many2one(
        "dsl.student",
        string="Student",
        required=True,
        ondelete="cascade",
        index=True,
    )
    faculty_id = fields.Many2one(
        "dsl.faculty",
        string="Supervisor",
        required=True,
        tracking=True,
    )
    co_faculty_id = fields.Many2one(
        "dsl.faculty",
        string="Co-Supervisor",
        tracking=True,
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        tracking=True,
        help="Only one supervisor history record can be active per student.",
    )
    start_date = fields.Date(string="Start Date", tracking=True)
    end_date = fields.Date(string="End Date", tracking=True)

    # ── Computed display ───────────────────────────────────────────────────────
    faculty_name = fields.Char(
        string="Supervisor Name",
        related="faculty_id.name",
        store=True,
    )
    co_faculty_name = fields.Char(
        string="Co-Supervisor Name",
        related="co_faculty_id.name",
        store=True,
    )

    # =========================================================================
    # Constraints
    # =========================================================================

    @api.constrains("start_date", "end_date")
    def _check_dates(self):
        for rec in self:
            if rec.start_date and rec.end_date and rec.end_date < rec.start_date:
                raise ValidationError(
                    _("End Date cannot be earlier than Start Date.")
                )

    # =========================================================================
    # ORM overrides – enforce single-active-per-student rule
    # =========================================================================

    def _deactivate_others(self):
        """Set active=False on all other supervisor history records
        for the same student when the current record is active."""
        for rec in self:
            if rec.active:
                others = self.with_context(active_test=False).search([
                    ('student_id', '=', rec.student_id.id),
                    ('id', '!=', rec.id),
                    ('active', '=', True),
                ])
                if others:
                    others.write({'active': False})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._deactivate_others()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'active' in vals and vals['active']:
            self._deactivate_others()
        return res


class DslStudentInherit(models.Model):
    """Inherit dsl.student to add supervisor history."""
    _inherit = "dsl.student"

    supervisor_history_ids = fields.One2many(
        "dsl.student.supervisor",
        "student_id",
        string="Supervisor History",
        context={'active_test': False},  # show all history, including inactive
    )

    active_supervisor_id = fields.Many2one(
        "dsl.faculty",
        string="Current Supervisor",
        compute="_compute_active_supervisor",
        store=True,
    )

    active_co_supervisor_id = fields.Many2one(
        "dsl.faculty",
        string="Current Co-Supervisor",
        compute="_compute_active_supervisor",
        store=True,
    )

    # ── Compute ───────────────────────────────────────────────────────────────

    @api.depends(
        "supervisor_history_ids",
        "supervisor_history_ids.active",
        "supervisor_history_ids.faculty_id",
        "supervisor_history_ids.co_faculty_id",
    )
    def _compute_active_supervisor(self):
        for rec in self:
            active_rec = rec.supervisor_history_ids.filtered(lambda h: h.active)
            if active_rec:
                rec.active_supervisor_id = active_rec[:1].faculty_id
                rec.active_co_supervisor_id = active_rec[:1].co_faculty_id
            else:
                rec.active_supervisor_id = False
                rec.active_co_supervisor_id = False
