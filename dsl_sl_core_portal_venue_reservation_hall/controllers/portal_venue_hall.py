# -*- coding: utf-8 -*-
from odoo.http import request
from odoo.addons.dsl_sl_core_portal_venue_reservation.controllers.portal_venue import VenuePortalController


class VenuePortalHallController(VenuePortalController):
    """
    Hall extension of the venue portal controller.

    Overrides _post_venue_create hook: after a portal venue record is
    created, if the current user has a provost-approved Hall allocation
    (SL type search_code='SH'), writes student_id, allocation_id and
    sl_type_id onto the record.

    No templates, views, or other methods are touched.
    """

    def _get_hall_allocation(self):
        """Return (student, allocation) for current user's provost-approved Hall allocation."""
        user = request.env.user
        student = request.env['dsl.student'].sudo().search([
            '|',
            ('user_id', '=', user.id),
            ('partner_id', '=', user.partner_id.id),
        ], limit=1)
        if not student:
            return False, False
        alloc = request.env['dsl.sl.allocation.request'].sudo().search([
            ('student_id', '=', student.id),
            ('state', '=', 'provost_approved'),
            ('sl_id.sl_type_id.search_code', '=', 'SH'),
        ], limit=1)
        return student, alloc

    def _get_sl_domain(self):
        """
        When the logged-in user has a provost-approved Hall allocation,
        restrict the Building / Smart Living dropdown to SH-type buildings only.
        Falls back to base (no restriction) if the user has no hall allocation.
        """
        _student, alloc = self._get_hall_allocation()
        if alloc:
            return [('sl_type_id.search_code', '=', 'SH')]
        return super()._get_sl_domain()

    def _post_venue_create(self, venue):
        """
        After base creates the venue, patch with Hall student and allocation.
        Calls super() first so both hall + residence can coexist if needed.
        """
        super()._post_venue_create(venue)

        student, alloc = self._get_hall_allocation()
        if not alloc:
            return  # user has no hall allocation — nothing to patch
        else:
            sh_type = request.env['dsl.sl.type'].sudo().search(
                [('search_code', '=', 'SH')], limit=1
            )

            patch_vals = {
                'student_id': student.id,
                'allocation_id': alloc.id,
                'current_loc_sl_id': alloc.sl_id.id,
                'current_loc_level_id': alloc.level_id.id,
                'current_loc_room_id': alloc.room_id.id,
            }
            if sh_type:
                patch_vals['sl_type_id'] = sh_type.id

            venue.write(patch_vals)
