# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, _
from odoo.exceptions import UserError


class AssetPostWizard(models.TransientModel):
    _name = "asset.post.wizard"
    _description = "Post Asset Depreciation Entries"

    date = fields.Date(
        string='POST TILL DATE',
        required=True,
        default=fields.Date.context_today,
    )

    def action_asset_post_button(self):
        self.ensure_one()
        lines = self.env['account.asset.depreciation.line'].search([
            ('move_id', '!=', False),
            ('depreciation_date', '<', self.date),
            ('move_posted_check', '=', False),
        ])
        draft_moves = lines.mapped('move_id').filtered(
            lambda move: move.state == 'draft'
        )

        if not draft_moves:
            raise UserError(_('No draft depreciation journal entry was found.'))

        # Keep compatibility with account.move action_post overrides that
        # expect a singleton recordset.
        for move in draft_moves:
            move.action_post()
        return {'type': 'ir.actions.act_window_close'}
