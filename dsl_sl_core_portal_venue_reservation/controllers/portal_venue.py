# -*- coding: utf-8 -*-
import pytz
from datetime import datetime
from odoo import http, fields
from odoo.http import request
from odoo.addons.dsl_sl_core_portal.controllers.portal import SlCorePortalController

_RESERVED_STATES = ('draft', 'submit', 'verify', 'approve', 'allocate')


class VenuePortalController(SlCorePortalController):
    """
    Portal routes for venue reservations.
    GET  /my/sl/venues            — my bookings list
    GET  /my/sl/venue/new         — new booking form
    POST /my/sl/venue/submit      — submit new booking
    GET  /my/sl/venue/<id>        — booking detail
    POST /my/sl/venue/<id>/cancel — cancel booking
    JSON /my/sl/venue/get_levels  — AJAX: levels with venue rooms for selected SL
    JSON /my/sl/venue/get_rooms   — AJAX: venue rooms for selected level
    """

    # ─────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────
    def _get_my_venues(self):
        return request.env['dsl.sl.core.venue'].sudo().search([
            ('user_id', '=', request.env.user.id),
        ], order='id desc')

    def _parse_local_dt(self, dt_str):
        """
        Parse a datetime-local input string (user's browser/local time) and
        convert it to a UTC naive datetime for storage in Odoo.

        The HTML <input type="datetime-local"> always submits the user's LOCAL
        time (e.g. '2026-01-31T13:40').  Odoo stores datetimes in UTC and adds
        the user's tz offset when displaying — so we must subtract the offset
        here, otherwise the stored value is off by the full UTC offset.
        """
        if not dt_str:
            return None
        user_tz_name = request.env.user.tz or 'UTC'
        user_tz = pytz.timezone(user_tz_name)
        # Accept both 'YYYY-MM-DDTHH:MM' and 'YYYY-MM-DD HH:MM' (with or without seconds)
        dt_str_clean = dt_str.replace('T', ' ')[:16]   # keep 'YYYY-MM-DD HH:MM'
        naive_dt = datetime.strptime(dt_str_clean, '%Y-%m-%d %H:%M')
        local_dt = user_tz.localize(naive_dt)
        utc_dt = local_dt.astimezone(pytz.utc).replace(tzinfo=None)
        return utc_dt

    def _get_sl_domain(self):
        """
        Hook: return an extra Odoo domain list to filter dsl.sl records in the
        building/smart-living dropdown.  Sub-modules override this to restrict
        to SH (Hall) or UR (Residence) type buildings based on the current user's
        allocation.  Base implementation returns an empty list (no restriction).
        """
        return []

    def _get_venue_sls(self):
        """SL buildings that have at least one is_venue room, filtered by _get_sl_domain()."""
        venue_rooms = request.env['dsl.room'].sudo().search([('is_venue', '=', True)])
        sl_ids = venue_rooms.mapped('sl_id').ids
        domain = [('id', 'in', sl_ids)] + self._get_sl_domain()
        return request.env['dsl.sl'].sudo().search(domain)

    def _get_venue_levels(self, sl_id):
        """Levels under an SL that have at least one is_venue room."""
        rooms = request.env['dsl.room'].sudo().search([
            ('sl_id', '=', sl_id),
            ('is_venue', '=', True),
        ])
        level_ids = rooms.mapped('level_id').ids
        return request.env['dsl.level'].sudo().search([('id', 'in', level_ids)])

    def _get_venue_rooms(self, sl_id, level_id=None):
        """is_venue rooms for an SL (and optionally a level)."""
        domain = [('sl_id', '=', sl_id), ('is_venue', '=', True)]
        if level_id:
            domain.append(('level_id', '=', level_id))
        return request.env['dsl.room'].sudo().search(domain)

    def _is_room_available(self, room_id, start_dt, end_dt, exclude_id=None):
        """
        Return True if the room has no reserved booking overlapping [start_dt, end_dt].
        Rejected and cancelled bookings are NOT counted as reserved.
        """
        domain = [
            ('room_id', '=', room_id),
            ('state', 'in', list(_RESERVED_STATES)),
            ('start_datetime', '<', end_dt),
            ('end_datetime', '>', start_dt),
        ]
        if exclude_id:
            domain.append(('id', '!=', exclude_id))
        count = request.env['dsl.sl.core.venue'].sudo().search_count(domain)
        return count == 0

    # ─────────────────────────────────────────────────────────────────
    # Dashboard — inject venue count
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my', '/my/home'], type='http', auth='user', website=True)
    def home(self, **kwargs):
        response = super().home(**kwargs)
        if hasattr(response, 'qcontext') and response.qcontext is not None:
            if request.env.user.partner_id.sl_partner_type:
                try:
                    venues = self._get_my_venues()
                    response.qcontext['venue_count'] = len(venues)
                    response.qcontext['venues_recent'] = venues[:3]
                except Exception:
                    response.qcontext['venue_count'] = 0
                    response.qcontext['venues_recent'] = []
        return response

    # ─────────────────────────────────────────────────────────────────
    # AJAX — get levels for a selected SL
    # ─────────────────────────────────────────────────────────────────
    @http.route('/my/sl/venue/get_levels', type='json', auth='user', website=True)
    def venue_get_levels(self, sl_id=None, **kwargs):
        if not sl_id:
            return []
        levels = self._get_venue_levels(int(sl_id))
        return [{'id': l.id, 'name': l.name} for l in levels]

    # ─────────────────────────────────────────────────────────────────
    # AJAX — get rooms for a selected level
    # ─────────────────────────────────────────────────────────────────
    @http.route('/my/sl/venue/get_rooms', type='json', auth='user', website=True)
    def venue_get_rooms(self, sl_id=None, level_id=None, **kwargs):
        if not sl_id:
            return []
        rooms = self._get_venue_rooms(int(sl_id), int(level_id) if level_id else None)
        return [{'id': r.id, 'name': r.name} for r in rooms]

    # ─────────────────────────────────────────────────────────────────
    # AJAX — get room info (images + note) for preview panel
    # ─────────────────────────────────────────────────────────────────
    @http.route('/my/sl/venue/get_room_info', type='json', auth='user', website=True)
    def venue_get_room_info(self, room_id=None, **kwargs):
        if not room_id:
            return {}
        room = request.env['dsl.room'].sudo().browse(int(room_id))
        if not room.exists() or not room.is_venue:
            return {}

        import base64

        def _img_url(attachment_id):
            return f'/web/image/dsl.room/{room.id}/picture' if attachment_id else None

        # Cover picture URL
        cover_url = f'/web/image/dsl.room/{room.id}/picture' if room.picture else None

        # Gallery images — use dsl.room.image model
        gallery = []
        for img in room.image_ids:
            gallery.append({
                'url': f'/web/image/dsl.room.image/{img.id}/image',
                'caption': img.name or '',
            })

        return {
            'name':     room.name,
            'note':     room.note or '',
            'capacity': room.capacity or 0,
            'cover':    cover_url,
            'gallery':  gallery,
        }

    # ─────────────────────────────────────────────────────────────────
    # My Venues — list
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/venues'], type='http', auth='user', website=True)
    def venue_list(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        venues = self._get_my_venues()
        return request.render('dsl_sl_core_portal_venue_reservation.portal_venue_list', {
            'venues': venues,
            'venue_count': len(venues),
            'page_name': 'sl_venues',
            'partner': request.env.user.partner_id,
        })

    # ─────────────────────────────────────────────────────────────────
    # New Booking — GET
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/venue/new'], type='http', auth='user', website=True)
    def venue_new(self, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')
        sls = self._get_venue_sls()
        return request.render('dsl_sl_core_portal_venue_reservation.portal_venue_new', {
            'sls': sls,
            'page_name': 'sl_venues',
            'partner': request.env.user.partner_id,
            'error': kwargs.get('error', ''),
        })

    # ─────────────────────────────────────────────────────────────────
    # New Booking — POST (submit)
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/venue/submit'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def venue_submit(self, **post):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        sl_id       = int(post.get('sl_id') or 0)
        level_id    = int(post.get('level_id') or 0)
        room_id     = int(post.get('room_id') or 0)
        start_str   = (post.get('start_datetime') or '').strip()
        end_str     = (post.get('end_datetime') or '').strip()
        purpose     = (post.get('purpose') or '').strip()
        note        = (post.get('note') or '').strip()

        def _err(msg):
            return request.redirect(f'/my/sl/venue/new?error={msg}')

        if not sl_id or not room_id or not start_str or not end_str or not purpose:
            return _err('Please+fill+all+required+fields.')

        try:
            start_dt = self._parse_local_dt(start_str)
            end_dt   = self._parse_local_dt(end_str)
            if start_dt is None or end_dt is None:
                raise ValueError('empty')
        except Exception:
            return _err('Invalid+date+format.')

        if end_dt <= start_dt:
            return _err('End+date+must+be+after+start+date.')

        # Verify room is a venue room
        room = request.env['dsl.room'].sudo().browse(room_id)
        if not room.exists() or not room.is_venue:
            return _err('Selected+room+is+not+a+venue+room.')

        # Overlap check — reject and cancel are NOT reserved
        if not self._is_room_available(room_id, start_dt, end_dt):
            return _err('Room+is+already+booked+for+the+selected+date+and+time+range.')

        sl = request.env['dsl.sl'].sudo().browse(sl_id)
        vals = {
            'user_id':          request.env.user.id,
            'sl_id':            sl_id,
            'level_id':         level_id or False,
            'room_id':          room_id,
            'start_datetime':   start_dt,
            'end_datetime':     end_dt,
            'note':             f'Purpose: {purpose}\n{note}' if note else f'Purpose: {purpose}',
            'apply_from':       'online',
            'state':            'submit',
        }

        try:
            venue = request.env['dsl.sl.core.venue'].sudo().create(vals)
            self._post_venue_create(venue)
            return request.redirect(f'/my/sl/venue/{venue.id}?success=1')
        except Exception as e:
            return _err(str(e)[:120].replace(' ', '+'))

    def _post_venue_create(self, venue):
        """
        Hook called right after a portal venue record is created.
        Override in sub-modules (hall, residence) to write extra fields
        such as student_id, allocation_id, sl_type_id.
        Base implementation does nothing.
        """
        pass

    # ─────────────────────────────────────────────────────────────────
    # Venue Detail
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/venue/<int:venue_id>'], type='http', auth='user', website=True)
    def venue_detail(self, venue_id, success=None, error=None, **kwargs):
        if not request.env.user.partner_id.sl_partner_type:
            return request.redirect('/my')

        venue = request.env['dsl.sl.core.venue'].sudo().browse(venue_id)
        if not venue.exists() or venue.user_id.id != request.env.user.id:
            return request.redirect('/my/sl/venues')

        can_cancel = venue.state in ('draft', 'submit')

        return request.render('dsl_sl_core_portal_venue_reservation.portal_venue_detail', {
            'venue': venue,
            'can_cancel': can_cancel,
            'page_name': 'sl_venues',
            'partner': request.env.user.partner_id,
            'success': kwargs.get('success', success or ''),
            'error': kwargs.get('error', error or ''),
        })

    # ─────────────────────────────────────────────────────────────────
    # Cancel Booking
    # ─────────────────────────────────────────────────────────────────
    @http.route(['/my/sl/venue/<int:venue_id>/cancel'], type='http', auth='user',
                website=True, methods=['POST'], csrf=True)
    def venue_cancel(self, venue_id, **post):
        venue = request.env['dsl.sl.core.venue'].sudo().browse(venue_id)
        if venue.exists() and venue.user_id.id == request.env.user.id \
                and venue.state in ('draft', 'submit'):
            venue.write({'state': 'cancel'})
        return request.redirect(f'/my/sl/venue/{venue_id}')
