# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class CsAssetScheduleReport(models.TransientModel):
    """
    Transient model to hold computed Fixed Asset Schedule data
    for a given date range before rendering to PDF/XLS/Preview.
    """
    _name = 'cs.asset.schedule.report'
    _description = 'CS Fixed Asset Schedule Report Line'

    # ── Header / grouping ──────────────────────────────────────────────────
    wizard_id = fields.Many2one('cs.asset.report.wizard', string='Wizard')
    category_id = fields.Many2one('account.asset.category', string='Particulars')

    # ── Historical Cost ────────────────────────────────────────────────────
    hist_opening = fields.Float('Opening Balance (Cost)', default=0.0)
    hist_addition = fields.Float('Addition during the year', default=0.0)
    hist_disposal = fields.Float('Disposal during the year', default=0.0)
    hist_closing = fields.Float('Closing Balance (Cost)', default=0.0)

    # ── Depreciation Rate ──────────────────────────────────────────────────
    dep_rate = fields.Float('Dep rate (%)', default=0.0)

    # ── Accumulated Depreciation ───────────────────────────────────────────
    dep_opening = fields.Float('Opening Balance (Dep)', default=0.0)
    dep_charge = fields.Float('Depreciation Charge during the year', default=0.0)
    dep_adjustment = fields.Float('Adjustment during the year', default=0.0)
    dep_closing = fields.Float('Closing Balance (Dep)', default=0.0)

    # ── Written Down Value ─────────────────────────────────────────────────
    wdv = fields.Float('Written Down Value', default=0.0)

    # ── Report meta ────────────────────────────────────────────────────────
    company_id = fields.Many2one('res.company', string='Company')
    currency_id = fields.Many2one('res.currency', string='Currency')
    date_from = fields.Date('Date From')
    date_to = fields.Date('Date To')
    sequence = fields.Integer('Sequence', default=10)
