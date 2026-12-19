# -*- coding: utf-8 -*-
from datetime import timedelta
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DisposalCommittee(models.Model):
    _name = "disposal.committee"
    _description = "Asset & Store Disposal Committee"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "id desc"

    name = fields.Char(string="Committee Name", required=True, tracking=True)
    category_ids = fields.Many2many(
        'product.category',
        string="Product Category",
        help="Asset/Product categories under this committee's jurisdiction",
        tracking=True,
    )
    convenor_id = fields.Many2one(
        'hr.employee',
        string="Convenor",
        tracking=True,
    )
    co_convenor_id = fields.Many2one(
        'hr.employee',
        string="Co-Convenor",
        tracking=True,
    )
    member_secretary_id = fields.Many2one(
        'hr.employee',
        string="Member Secretary",
        tracking=True,
    )
    leadership_summary = fields.Text(
        string="Convenor, Co-Convenor & Secretary",
        compute="_compute_leadership_summary",
    )
    member_ids = fields.Many2many(
        'hr.employee',
        'disposal_committee_hr_employee_rel',
        'committee_id',
        'employee_id',
        string="Committee Member",
    )
    date_start = fields.Date(
        string="Start Date",
        tracking=True,
        help="Effective start date of the committee tenure as per the official office order.",
    )
    date_end = fields.Date(
        string="End Date",
        tracking=True,
        help="Expiry date of the committee tenure.",
    )
    duration = fields.Char(
        string="Duration",
        compute="_compute_duration",
        store=True,
        readonly=False,
        tracking=True,
        help="Committee tenure duration (auto-calculated from Start Date and End Date, or editable manually).",
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('expired', 'Expired'),
    ], string="Status", default='active', tracking=True)

    attachment_file = fields.Binary(string="Attach Hardcopy", attachment=True)
    attachment_filename = fields.Char(string="Attachment Filename")
    notes = fields.Text(string="Notes / TOR")

    @api.depends('convenor_id', 'co_convenor_id', 'member_secretary_id')
    def _compute_leadership_summary(self):
        for rec in self:
            lines = []
            if rec.convenor_id:
                lines.append(f"Convenor: {rec.convenor_id.name}")
            if rec.co_convenor_id:
                lines.append(f"Co-Convenor: {rec.co_convenor_id.name}")
            if rec.member_secretary_id:
                lines.append(f"Secretary: {rec.member_secretary_id.name}")
            rec.leadership_summary = "\n".join(lines)

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for rec in self:
            if rec.date_start and rec.date_end and rec.date_end < rec.date_start:
                raise ValidationError(_("Committee End Date cannot be earlier than Start Date."))

    @api.depends('date_start', 'date_end')
    def _compute_duration(self):
        for rec in self:
            if rec.date_start and rec.date_end and rec.date_end >= rec.date_start:
                rd = relativedelta(rec.date_end + timedelta(days=1), rec.date_start)
                parts = []
                if rd.years:
                    parts.append(f"{rd.years} Year" + ("s" if rd.years > 1 else ""))
                if rd.months:
                    parts.append(f"{rd.months} Month" + ("s" if rd.months > 1 else ""))
                if rd.days:
                    parts.append(f"{rd.days} Day" + ("s" if rd.days > 1 else ""))
                rec.duration = ", ".join(parts) if parts else "1 Day"
            elif not rec.duration:
                rec.duration = False

    def action_set_active(self):
        self.write({'state': 'active'})

    def action_set_expired(self):
        self.write({'state': 'expired'})

    def action_set_draft(self):
        self.write({'state': 'draft'})

    def action_open_disposal_approvals(self):
        return {
            'name': _('Disposal Approval'),
            'type': 'ir.actions.act_window',
            'res_model': 'disposal.approval',
            'view_mode': 'list,form',
            'target': 'current',
        }
