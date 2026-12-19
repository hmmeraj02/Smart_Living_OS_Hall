# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class DslAccountBulkNarrationWizard(models.TransientModel):
    _name = "dsl.account.bulk.narration.wizard"
    _description = "Bulk Add/Update Invoice Narration"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_ids = self.env.context.get("active_ids", [])
        active_model = self.env.context.get("active_model", "account.move")
        if active_ids and active_model == "account.move":
            moves = self.env["account.move"].browse(active_ids)
            res["move_ids"] = [(6, 0, moves.ids)]
            res["move_count"] = len(moves)
        return res

    move_ids = fields.Many2many(
        "account.move",
        string="Selected Invoices",
        required=True,
    )
    move_count = fields.Integer(
        string="Selected Invoices Count",
        compute="_compute_move_count",
    )
    mode = fields.Selection(
        [
            ("overwrite", "Overwrite Existing Narration"),
            ("append", "Append to Existing Narration"),
            ("prepend", "Prepend to Existing Narration"),
        ],
        string="Update Mode",
        default="overwrite",
        required=True,
        help="Choose how the narration should be applied to the selected invoices.",
    )
    narration = fields.Html(
        string="Narration",
        required=True,
        help="Content to be set or added to the selected invoices.",
    )

    @api.depends("move_ids")
    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    def action_apply(self):
        self.ensure_one()
        if not self.move_ids:
            raise UserError(_("Please select at least one invoice."))

        if not self.narration:
            raise UserError(_("Please enter a narration."))

        updated_count = 0
        for move in self.move_ids:
            new_narration = self.narration
            if self.mode == "append" and move.narration:
                new_narration = f"{move.narration}<br/>{self.narration}"
            elif self.mode == "prepend" and move.narration:
                new_narration = f"{self.narration}<br/>{move.narration}"

            try:
                # Standard ORM write (allowed on posted moves for non-accounting fields)
                move.sudo().write({"narration": new_narration})
            except Exception as e:
                _logger.warning(
                    "Standard write on move %s failed, attempting direct update: %s",
                    move.id,
                    e,
                )
                # Fallback directly in DB in case custom locks block field write on posted moves
                self.env.cr.execute(
                    "UPDATE account_move SET narration = %s, write_date = NOW(), write_uid = %s WHERE id = %s",
                    (new_narration, self.env.uid, move.id),
                )
                move.invalidate_recordset(["narration"])

            updated_count += 1

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Success"),
                "message": _("Narration successfully updated for %s invoice(s).") % updated_count,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
