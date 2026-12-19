# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)


class SupplyChainCleanupWizard(models.TransientModel):
    _name = "dsl.supply.chain.cleanup.wizard"
    _description = "Reset Supply Chain Test Data (Admin Only)"

    company_id = fields.Many2one(
        'res.company',
        string="Target Company",
        required=True,
        default=lambda self: self.env.company,
        help="Only records belonging to this Company will be affected. Other companies are never touched.",
    )

    # ── Scope Checkboxes ─────────────────────────────────────────────
    delete_requisitions = fields.Boolean(
        string="Delete Main Requisitions, SRFs & Disposals",
        default=True,
        help="Deletes Main Requisitions, Central Requisitions, Store Requisition Forms (SRF), and Disposal Approvals. "
             "Hall Core Requisitions are NOT deleted (only unlinked).",
    )
    delete_purchase_orders = fields.Boolean(
        string="Delete Purchase Orders & Linked Vendor Bills",
        default=True,
        help="Deletes Purchase Orders and their linked Vendor Bills / Assets for this company.",
    )
    delete_stock_transfers = fields.Boolean(
        string="Delete Receipts, Deliveries, Stock Moves & Quants (Reset On-Hand to 0)",
        default=True,
        help="Deletes all Receipts, Deliveries, Moves History, Stock Valuation Layers, and On-Hand Stock Quants for this company.",
    )
    reset_sequences = fields.Boolean(
        string="Reset Sequence Numbers back to 00001",
        default=False,
        help="Resets GR/, PO/REQ/, Purchase Order, SRF, and WH/IN & WH/OUT sequence counters to 1.",
    )

    # ── Live Preview Counts ──────────────────────────────────────────
    requisition_count = fields.Integer(string="Main Requisitions", compute="_compute_preview_counts")
    srf_count = fields.Integer(string="SRFs / Store Issues", compute="_compute_preview_counts")
    disposal_count = fields.Integer(string="Disposal Approvals", compute="_compute_preview_counts")
    po_count = fields.Integer(string="Purchase Orders", compute="_compute_preview_counts")
    bill_count = fields.Integer(string="Linked Vendor Bills", compute="_compute_preview_counts")
    picking_count = fields.Integer(string="Receipts & Deliveries", compute="_compute_preview_counts")
    move_count = fields.Integer(string="Stock Moves", compute="_compute_preview_counts")
    quant_count = fields.Integer(string="Stock Quants (On-Hand)", compute="_compute_preview_counts")

    # ── Safety Confirmation ──────────────────────────────────────────
    confirm_text = fields.Char(
        string="Type DELETE to Confirm",
        help="Type DELETE (all caps) to enable cleaning the selected test data.",
    )

    def _get_company_records(self, company):
        """Return a dict of all Supply Chain transactional recordsets strictly scoped to `company`."""
        env = self.env

        def _search_scoped(model_name):
            if model_name not in env:
                return env['res.company'].browse()
            Model = env[model_name].sudo()
            if 'company_id' in Model._fields:
                return Model.search([('company_id', '=', company.id)])
            return Model.search([])

        reqs = _search_scoped('dsl.general.requisition')
        central_reqs = _search_scoped('dsl.central.requisition')
        srfs = _search_scoped('dsl.product.issue')
        disposals = _search_scoped('disposal.approval')
        pos = _search_scoped('purchase.order')
        bills = pos.mapped('invoice_ids')
        pickings = _search_scoped('stock.picking')
        moves = _search_scoped('stock.move')
        move_lines = _search_scoped('stock.move.line')

        affected_prod_ids = (moves.mapped('product_id') | move_lines.mapped('product_id')).ids
        quants = _search_scoped('stock.quant')
        if affected_prod_ids:
            quants |= env['stock.quant'].sudo().search([
                ('company_id', '=', False),
                ('product_id', 'in', affected_prod_ids),
            ])
        return {
            'reqs': reqs,
            'central_reqs': central_reqs,
            'srfs': srfs,
            'disposals': disposals,
            'pos': pos,
            'bills': bills,
            'pickings': pickings,
            'moves': moves,
            'move_lines': move_lines,
            'quants': quants,
        }

    @api.depends('company_id')
    def _compute_preview_counts(self):
        for wiz in self:
            if not wiz.company_id:
                wiz.requisition_count = wiz.srf_count = wiz.disposal_count = 0
                wiz.po_count = wiz.bill_count = wiz.picking_count = wiz.move_count = wiz.quant_count = 0
                continue
            data = wiz._get_company_records(wiz.company_id)
            wiz.requisition_count = len(data['reqs'])
            wiz.srf_count = len(data['srfs'])
            wiz.disposal_count = len(data['disposals'])
            wiz.po_count = len(data['pos'])
            wiz.bill_count = len(data['bills'])
            wiz.picking_count = len(data['pickings'])
            wiz.move_count = len(data['moves'])
            wiz.quant_count = len(data['quants'])

    def action_clean_data(self):
        self.ensure_one()
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')):
            raise AccessError(_("Only System Administrators (Settings) can run Supply Chain Data Cleanup."))

        if (self.confirm_text or '').strip() != 'DELETE':
            raise UserError(_("Please type DELETE in the confirmation box before proceeding."))

        if not (self.delete_requisitions or self.delete_purchase_orders or self.delete_stock_transfers):
            raise UserError(_("Please select at least one data category to clean."))

        comp = self.company_id
        data = self._get_company_records(comp)
        cr = self.env.cr
        deleted_summary = []

        reqs = data['reqs']
        central_reqs = data['central_reqs']
        srfs = data['srfs']
        disposals = data['disposals']
        pos = data['pos']
        bills = data['bills']
        pickings = data['pickings']
        moves = data['moves']
        move_lines = data['move_lines']
        quants = data['quants']

        # Determine which stock objects must be removed
        if self.delete_stock_transfers:
            target_pickings = pickings
            target_moves = moves
            target_move_lines = move_lines
            target_quants = quants
        elif self.delete_purchase_orders:
            target_pickings = pos.mapped('picking_ids')
            target_moves = target_pickings.mapped('move_ids') | pos.mapped('order_line.move_ids')
            target_move_lines = target_moves.mapped('move_line_ids')
            target_quants = self.env['stock.quant'].sudo().browse()
        else:
            target_pickings = self.env['stock.picking'].sudo().browse()
            target_moves = self.env['stock.move'].sudo().browse()
            target_move_lines = self.env['stock.move.line'].sudo().browse()
            target_quants = self.env['stock.quant'].sudo().browse()

        # 1) Unlink Requisition -> PO references before deleting POs
        if self.delete_purchase_orders and pos:
            for model_name in ('dsl.general.requisition.line', 'dsl.central.requisition.line'):
                if model_name in self.env:
                    self.env[model_name].sudo().search([('purchase_order_id', 'in', pos.ids)]).write({
                        'purchase_order_id': False,
                        'purchase_line_id': False,
                    })

        # 2) Delete linked Assets & Vendor Bills when deleting POs
        if self.delete_purchase_orders and pos:
            if 'account.asset.asset' in self.env and 'purchase_order_id' in self.env['account.asset.asset']._fields:
                assets = self.env['account.asset.asset'].sudo().search([('purchase_order_id', 'in', pos.ids)])
                if assets:
                    assets.write({'state': 'draft'})
                    assets.unlink()
            if bills:
                for bill in bills:
                    if bill.state == 'posted':
                        bill.line_ids.remove_move_reconcile()
                        bill.button_draft()
                    if bill.state != 'cancel':
                        bill.button_cancel()
                bill_cnt = len(bills)
                bills.unlink()
                deleted_summary.append(f"{bill_cnt} Vendor Bill(s)")

        # 3) Delete Requisitions, SRFs, Disposals
        if self.delete_requisitions:
            if 'dsl.sl.core.requisition' in self.env and reqs:
                self.env['dsl.sl.core.requisition'].sudo().search([
                    ('general_requisition_id', 'in', reqs.ids)
                ]).write({'general_requisition_id': False})

            if srfs:
                srf_cnt = len(srfs)
                cr.execute(
                    "UPDATE dsl_product_issue SET state = 'draft', picking_id = NULL WHERE id IN %s",
                    (tuple(srfs.ids),),
                )
                srfs.invalidate_recordset()
                srfs.unlink()
                deleted_summary.append(f"{srf_cnt} SRF(s)")

            if disposals:
                disp_cnt = len(disposals)
                cr.execute("UPDATE disposal_approval SET state = 'draft' WHERE id IN %s", (tuple(disposals.ids),))
                disposals.invalidate_recordset()
                disposals.unlink()
                deleted_summary.append(f"{disp_cnt} Disposal(s)")

            if central_reqs:
                cr.execute("UPDATE dsl_central_requisition SET state = 'draft' WHERE id IN %s", (tuple(central_reqs.ids),))
                central_reqs.invalidate_recordset()
                central_reqs.unlink()

            if reqs:
                req_cnt = len(reqs)
                cr.execute("UPDATE dsl_general_requisition SET state = 'draft' WHERE id IN %s", (tuple(reqs.ids),))
                reqs.invalidate_recordset()
                reqs.unlink()
                deleted_summary.append(f"{req_cnt} Main Requisition(s)")

        # 4) Delete Stock Valuation Layers, Stock Journal Entries, Move Lines, Moves, Pickings, Quants
        if target_moves or target_pickings or target_quants:
            # If deleting PO-only moves without full quant wipe, reverse quants for done/assigned move lines first
            if not self.delete_stock_transfers and target_move_lines:
                Quant = self.env['stock.quant'].sudo()
                for ml in target_move_lines.filtered(lambda l: l.state == 'done' and l.quantity_product_uom):
                    if ml.location_dest_id.usage == 'internal':
                        Quant._update_available_quantity(
                            ml.product_id, ml.location_dest_id, -ml.quantity_product_uom,
                            lot_id=ml.lot_id, package_id=ml.result_package_id, owner_id=ml.owner_id,
                        )
                    if ml.location_id.usage == 'internal':
                        Quant._update_available_quantity(
                            ml.product_id, ml.location_id, ml.quantity_product_uom,
                            lot_id=ml.lot_id, package_id=ml.package_id, owner_id=ml.owner_id,
                        )
                # Release reservations for non-done move lines safely (strict=False)
                for ml in target_move_lines.filtered(lambda l: l.state not in ('done', 'cancel') and l.quantity_product_uom):
                    if ml.location_id.usage == 'internal':
                        Quant._update_reserved_quantity(
                            ml.product_id, ml.location_id, -ml.quantity_product_uom,
                            lot_id=ml.lot_id, package_id=ml.package_id, owner_id=ml.owner_id, strict=False,
                        )

            if target_moves:
                acc_moves = self.env['account.move'].sudo().browse()
                if 'stock_move_id' in self.env['account.move']._fields:
                    acc_moves |= self.env['account.move'].sudo().search([('stock_move_id', 'in', target_moves.ids)])
                svls = self.env['stock.valuation.layer'].sudo().browse()
                if 'stock.valuation.layer' in self.env:
                    svls = self.env['stock.valuation.layer'].sudo().search([('stock_move_id', 'in', target_moves.ids)])
                    acc_moves |= svls.mapped('account_move_id')
                for am in acc_moves:
                    if am.state == 'posted':
                        am.line_ids.remove_move_reconcile()
                        am.button_draft()
                if acc_moves:
                    acc_moves.unlink()
                if svls:
                    svl_ids = tuple(svls.ids)
                    self.env.flush_all()
                    if 'stock_valuation_layer_id' in self.env['stock.valuation.layer']._fields:
                        cr.execute("UPDATE stock_valuation_layer SET stock_valuation_layer_id = NULL WHERE stock_valuation_layer_id IN %s", (svl_ids,))
                    cr.execute("DELETE FROM stock_valuation_layer WHERE id IN %s", (svl_ids,))
                    self.env.invalidate_all()

            if target_move_lines:
                # Delete directly via SQL to avoid stock.move.line.unlink() running strict=True unreserve on done lines
                self.env.flush_all()
                cr.execute("DELETE FROM stock_move_line WHERE id IN %s", (tuple(target_move_lines.ids),))
                self.env.invalidate_all()

            if target_moves:
                mv_cnt = len(target_moves)
                mv_ids = tuple(target_moves.ids)
                self.env.flush_all()
                # Break chained move links (e.g. Receipt <-> Return moves) so stock.move._unlink_if_draft_or_cancel passes
                cr.execute(
                    "DELETE FROM stock_move_move_rel WHERE move_orig_id IN %s OR move_dest_id IN %s",
                    (mv_ids, mv_ids),
                )
                cr.execute(
                    "UPDATE stock_move SET origin_returned_move_id = NULL WHERE origin_returned_move_id IN %s",
                    (mv_ids,),
                )
                cr.execute(
                    "UPDATE stock_move SET state = 'cancel', origin_returned_move_id = NULL WHERE id IN %s",
                    (mv_ids,),
                )
                self.env.invalidate_all()
                target_moves.unlink()
                self.env.flush_all()
                deleted_summary.append(f"{mv_cnt} Stock Move(s)")

            if target_pickings:
                pk_cnt = len(target_pickings)
                pk_ids = tuple(target_pickings.ids)
                self.env.flush_all()
                # Clear backorder / return links (both outgoing and incoming FKs) before unlinking
                cols = [c for c in ('backorder_id', 'return_id') if c in self.env['stock.picking']._fields]
                for col in cols:
                    cr.execute(f"UPDATE stock_picking SET {col} = NULL WHERE {col} IN %s", (pk_ids,))
                set_sql = ", ".join(["state = 'cancel'"] + [f"{c} = NULL" for c in cols])
                cr.execute(f"UPDATE stock_picking SET {set_sql} WHERE id IN %s", (pk_ids,))
                self.env.invalidate_all()
                target_pickings.unlink()
                self.env.flush_all()
                deleted_summary.append(f"{pk_cnt} Receipt/Delivery Transfer(s)")

            if target_quants:
                q_cnt = len(target_quants)
                self.env.flush_all()
                cr.execute("DELETE FROM stock_quant WHERE id IN %s", (tuple(target_quants.ids),))
                self.env.invalidate_all()
                deleted_summary.append(f"{q_cnt} Stock Quant(s)")

        # 5) Delete Purchase Orders
        if self.delete_purchase_orders and pos:
            po_cnt = len(pos)
            self.env.flush_all()
            cr.execute("UPDATE purchase_order SET state = 'cancel' WHERE id IN %s", (tuple(pos.ids),))
            cr.execute("UPDATE purchase_order_line SET state = 'cancel' WHERE order_id IN %s", (tuple(pos.ids),))
            self.env.invalidate_all()
            pos.unlink()
            self.env.flush_all()
            deleted_summary.append(f"{po_cnt} Purchase Order(s)")

        # 6) Optional: Reset Sequences to 1
        if self.reset_sequences:
            seqs = self.env['ir.sequence'].sudo().search([
                ('code', 'in', [
                    'dsl.general.requisition',
                    'dsl.requisition.po.number',
                    'dsl.product.issue',
                    'purchase.order',
                ]),
                '|', ('company_id', '=', comp.id), ('company_id', '=', False),
            ])
            seqs.write({'number_next': 1})
            pt_seqs = self.env['stock.picking.type'].sudo().search([
                ('company_id', '=', comp.id)
            ]).mapped('sequence_id')
            pt_seqs.write({'number_next': 1})
            deleted_summary.append("Sequences reset to 1")

        msg = ", ".join(deleted_summary) if deleted_summary else _("No matching records found to delete.")
        _logger.info("Supply Chain Cleanup executed by %s for company %s: %s", self.env.user.login, comp.name, msg)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Supply Chain Data Cleaned'),
                'message': f"{comp.name}: {msg}",
                'type': 'success',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
