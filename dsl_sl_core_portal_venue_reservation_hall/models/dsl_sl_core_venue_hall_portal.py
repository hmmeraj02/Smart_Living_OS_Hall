# -*- coding: utf-8 -*-
from odoo import models, fields, api


class DslSlCoreVenueHallPortal(models.Model):
    """
    Adds compute functions to current_loc_* fields so they auto-derive from
    the hall allocation_id when a portal-created venue is opened in the backend.

    The original fields in dsl_sl_core_venue_reservation_hall are store=False
    with NO compute — meaning they're always empty unless an onchange runs.
    Here we ADD a compute function (keeping store=False) so the values are
    re-derived from allocation_id on every read, without needing a DB column.

    Also handles the case where both hall + residence portal modules are
    installed by falling back to residence_allocation_id if allocation_id
    is not set.
    """
    _inherit = 'dsl.sl.core.venue'

    current_loc_sl_id = fields.Many2one(
        'dsl.sl',
        string='Building (Current)',
        domain="[('sl_search_code', '=', 'SH')]",
        compute='_compute_hall_portal_current_loc',
        store=False,
        readonly=False,
    )
    current_loc_level_id = fields.Many2one(
        'dsl.level',
        string='Level (Current)',
        domain="[('sl_id', '=', current_loc_sl_id)]",
        compute='_compute_hall_portal_current_loc',
        store=False,
        readonly=False,
    )
    current_loc_room_id = fields.Many2one(
        'dsl.room',
        string='Room (Current)',
        domain="[('level_id', '=', current_loc_level_id)]",
        compute='_compute_hall_portal_current_loc',
        store=False,
        readonly=False,
    )

    @api.depends(
        'allocation_id',
        'allocation_id.sl_id',
        'allocation_id.level_id',
        'allocation_id.room_id',
    )
    def _compute_hall_portal_current_loc(self):
        """
        Populate current_loc_* from:
         1. Hall allocation_id (primary)
         2. residence_allocation_id (fallback when both modules are installed)
        """
        for rec in self:
            alloc = rec.allocation_id

            # Fallback: if hall alloc not set, try residence alloc
            if not alloc and 'residence_allocation_id' in rec._fields:
                alloc = rec.residence_allocation_id

            if alloc:
                rec.current_loc_sl_id    = alloc.sl_id
                rec.current_loc_level_id = alloc.level_id
                rec.current_loc_room_id  = alloc.room_id
            else:
                rec.current_loc_sl_id    = False
                rec.current_loc_level_id = False
                rec.current_loc_room_id  = False
