# -*- coding: utf-8 -*-
"""Grounded tool registry for the Daffodil Hall AI assistant.

This module exposes a provider-NEUTRAL list of tool schemas (OpenAI-style
``function`` dicts) and a ``dispatch(name, args)`` method that maps a tool name
to a Python callable. Each callable builds a SAFE Odoo domain from validated,
whitelisted arguments and returns a small JSON-serialisable dict/list.

Domain: a university residence-hall management system (the ``dsl_sl_*`` /
``dsl_hall_core`` modules) — students, halls/buildings, rooms, allocations,
complaints, requisitions, venue reservations, university-residence allocations —
plus standard Odoo HR (attendance / leave / employee) and generic
sales / invoices.

Security / grounding rules enforced here:
  * Read-only: every tool only ``search``/``read_group``/``search_count``.
  * The model never emits raw domains/SQL/eval — it only picks a tool + typed
    args; this code translates args -> domain using fixed field maps + enums.
  * Runs as the requesting user (``self.env``), never ``sudo()`` on data reads.
  * Scoped to ``self.env.company`` whenever the model has a ``company_id``.
  * Row volume is capped before it leaves the ORM (lists capped at 20).
  * State lists/counts are read LIVE — the model is told which states exist via
    ``get_pipeline_stages`` so it never assumes a state that isn't configured.

Stored Selection values below must match the module source EXACTLY (see
``docs/data_dictionary.md``).
"""
import logging
from datetime import datetime, timedelta, date

import pytz

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Whitelisted enum values (stored Selection values — must match module source)
# ---------------------------------------------------------------------------
# dsl.student
STUDENT_GENDER = ['male', 'female', 'other']
BLOOD_GROUP = ['a+', 'a-', 'b+', 'b-', 'ab+', 'ab-', 'o+', 'o-']

# dsl.sl (Building / Hall) gender type
SL_GENDER_TYPE = ['male', 'female', 'combine']

# dsl.sl.allocation.request (Hall allocation — THE hub)
ALLOC_STATE = ['requested', 'submitted', 'sl_recommended',
               'accounts_recommended', 'provost_approved', 'cancelled',
               'deallocated']
# A currently-housed student = allocation in this state.
ALLOC_HOUSED_STATE = 'provost_approved'
# Not yet fully approved (awaiting some step), i.e. in the approval pipeline.
ALLOC_PENDING_STATES = ['requested', 'submitted', 'sl_recommended',
                        'accounts_recommended']
ALLOC_BOOKING_TYPE = ['normal', 'special', 'guest', 'foreign', 're_admission']
REQUEST_TYPE = ['direct', 'online']
PAYMENT_STATUS = ['unpaid', 'partial', 'paid']

# dsl.sl.complain / dsl.sl.requisition (identical workflow)
SERVICE_STATE = ['new', 'in_progress', 'pending', 'completed', 'cancelled']
SERVICE_OPEN_STATES = ['new', 'in_progress', 'pending']

# dsl.sl.venue (venue reservation)
VENUE_STATE = ['draft', 'submit', 'verify', 'approve', 'allocate', 'reject',
               'cancel']
VENUE_OPEN_STATES = ['submit', 'verify', 'approve']
VENUE_APPLY_FROM = ['direct', 'online']

# dsl.residence.allocation (university-residence allocation)
RESIDENCE_STATE = ['requested', 'submitted', 'recommended', 'approved',
                   'reject', 'cancelled', 'deallocated']
RESIDENCE_HOUSED_STATE = 'approved'
RESIDENCE_TYPE = ['student', 'faculty', 'admin', 'staff', 'guest']
RESIDENCE_BOOKING_TYPE = ['normal', 'guest', 'special']

# hr.leave.state ('validate' = Approved, 'confirm' = To Approve)
LEAVE_STATE = ['draft', 'confirm', 'validate1', 'validate', 'refuse']
LEAVE_PENDING_STATES = ['confirm', 'validate1']
# hr.employee ranking sorts (list mode only).
EMPLOYEE_SORT = ['most_late', 'least_late', 'most_leave', 'highest_balance',
                 'lowest_balance']

# account.move (generic customer invoices)
MOVE_STATE = ['draft', 'posted', 'cancel']
MOVE_PAYMENT_STATE = ['not_paid', 'in_payment', 'paid', 'partial', 'reversed']
# sale.order.state
SALE_STATE = ['draft', 'sent', 'sale', 'cancel']

# get_pipeline_stages: which selection workflow to enumerate live.
PIPELINE_WHICH = ['allocations', 'residence_allocations', 'complaints',
                  'requisitions', 'venues']

# 'aggregate' returns sum/avg of a whitelisted numeric measure (see _aggregate).
MODES = ['count', 'list', 'group', 'aggregate']
AGG_OPS = ['sum', 'avg']

# Backward compatible period tokens.
PERIODS = ['today', 'yesterday', 'this_week', 'last_week', 'this_month',
           'last_month', 'this_year', 'last_year', 'last_7_days',
           'last_30_days', 'last_90_days']
SORT_OPTIONS = ['newest', 'oldest']

# get_action_items: whitelisted sections, per-section example cap.
ACTION_SECTIONS = [
    'open_complaints', 'pending_requisitions', 'allocations_pending_approval',
    'unpaid_allocations', 'venues_pending_approval', 'leaves_pending_approval',
]
ACTION_EXAMPLE_CAP = 5

LIST_CAP = 20


class AITools(models.AbstractModel):
    """Provider-neutral grounded tool registry + dispatcher.

    Implemented as an AbstractModel so tools execute with ``self.env`` — i.e.
    as the requesting user, honouring record rules.
    """
    _name = 'ai.tools'
    _description = 'AI Assistant Grounded Tool Registry'

    # ------------------------------------------------------------------ #
    #  PUBLIC API
    # ------------------------------------------------------------------ #
    @api.model
    def get_tool_schemas(self):
        """Return the neutral tool schema list (OpenAI ``function`` dicts)."""
        return self._tool_schemas()

    @api.model
    def dispatch(self, name, args):
        """Execute a whitelisted tool. ``args`` is a plain dict from the LLM.

        Returns a small JSON-serialisable dict. Never raises to the caller —
        errors are normalised into a ``{'error': ...}`` payload so the LLM can
        phrase a graceful answer.
        """
        args = dict(args or {})
        handler = self._DISPATCH.get(name)
        if not handler:
            return {'error': _("Unknown tool '%s'.") % name}
        try:
            return getattr(self, handler)(args)
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to chat
            _logger.exception("ai.tools dispatch failed for %s: %s", name, exc)
            return {'error': _("The query could not be completed.")}

    # name -> bound method
    _DISPATCH = {
        'query_students': '_tool_query_students',
        'query_allocations': '_tool_query_allocations',
        'query_rooms': '_tool_query_rooms',
        'query_complaints': '_tool_query_complaints',
        'query_requisitions': '_tool_query_requisitions',
        'query_venue_reservations': '_tool_query_venue_reservations',
        'query_residence_allocations': '_tool_query_residence_allocations',
        'query_guardians': '_tool_query_guardians',
        'get_pipeline_stages': '_tool_get_pipeline_stages',
        'get_dashboard_summary': '_tool_get_dashboard_summary',
        'get_entity_details': '_tool_get_entity_details',
        'get_action_items': '_tool_get_action_items',
        'query_attendance': '_tool_query_attendance',
        'query_leaves': '_tool_query_leaves',
        'query_employees': '_tool_query_employees',
        'query_sales': '_tool_query_sales',
        'query_invoices': '_tool_query_invoices',
    }

    # ------------------------------------------------------------------ #
    #  SHARED HELPERS
    # ------------------------------------------------------------------ #
    def _company_domain(self, Model):
        """Scope to the current company when the model supports it."""
        if 'company_id' in Model._fields:
            return ['|', ('company_id', '=', self.env.company.id),
                    ('company_id', '=', False)]
        return []

    def _to_utc(self, naive_local):
        """Convert a naive *user-local* datetime into the naive UTC datetime the
        ORM compares against for stored Datetime fields (Odoo stores UTC)."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return tz.localize(naive_local).astimezone(pytz.utc).replace(tzinfo=None)

    def _local_dt(self, naive_utc):
        """Format a stored (naive UTC) Datetime as a user-LOCAL string for
        display. Returns None for falsy input."""
        if not naive_utc:
            return None
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        local = pytz.utc.localize(
            fields.Datetime.to_datetime(naive_utc)).astimezone(tz)
        return local.strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _period_range(period):
        """Translate a whitelisted period token into (start, end) datetimes.

        ``end`` is the EXCLUSIVE upper bound, or ``None`` for open-ended.
        """
        if period not in PERIODS:
            return None, None
        today = date.today()

        def dt(d):
            return datetime.combine(d, datetime.min.time())

        if period == 'today':
            return dt(today), None
        if period == 'yesterday':
            return dt(today - timedelta(days=1)), dt(today)
        if period == 'this_week':
            return dt(today - timedelta(days=today.weekday())), None
        if period == 'last_week':
            start = today - timedelta(days=today.weekday() + 7)
            return dt(start), dt(start + timedelta(days=7))
        if period == 'this_month':
            return dt(today.replace(day=1)), None
        if period == 'last_month':
            first_this = today.replace(day=1)
            start = (first_this - timedelta(days=1)).replace(day=1)
            return dt(start), dt(first_this)
        if period == 'this_year':
            return dt(today.replace(month=1, day=1)), None
        if period == 'last_year':
            return dt(date(today.year - 1, 1, 1)), dt(date(today.year, 1, 1))
        if period == 'last_7_days':
            return dt(today - timedelta(days=7)), None
        if period == 'last_30_days':
            return dt(today - timedelta(days=30)), None
        if period == 'last_90_days':
            return dt(today - timedelta(days=90)), None
        return None, None

    @staticmethod
    def _safe_date(value):
        """Parse a 'YYYY-MM-DD' string into a date, or None if unparseable."""
        if not value:
            return None
        try:
            return fields.Date.from_string(value)
        except Exception:  # noqa: BLE001
            return None

    def _date_domain(self, args, field='create_date', is_datetime=True):
        """Build a date domain from optional period + explicit date_from/to.

        Returns ``(domain, notes)``. Explicit ``date_from``/``date_to``
        ('YYYY-MM-DD' strings) WIN over ``period`` when given. ``date_to`` is
        treated inclusively (covers the whole day).

        ``is_datetime=True`` means the target ``field`` is a stored *Datetime*
        (stored UTC) so day boundaries built as naive user-local midnights are
        converted to naive UTC. Set ``is_datetime=False`` for *Date* fields.
        """
        notes = []
        raw_from = args.get('date_from')
        raw_to = args.get('date_to')
        d_from = self._safe_date(raw_from)
        d_to = self._safe_date(raw_to)
        if raw_from and not d_from:
            notes.append(_("Ignored unparseable date_from '%s'.") % raw_from)
        if raw_to and not d_to:
            notes.append(_("Ignored unparseable date_to '%s'.") % raw_to)

        def bound(naive_local):
            if is_datetime:
                return self._to_utc(naive_local)
            return naive_local.date()

        domain = []
        if d_from or d_to:  # explicit range wins over period
            if d_from:
                domain.append((field, '>=', bound(
                    datetime.combine(d_from, datetime.min.time()))))
            if d_to:
                domain.append((field, '<', bound(
                    datetime.combine(d_to + timedelta(days=1),
                                     datetime.min.time()))))
            return domain, notes

        period = self._pick(args.get('period'), PERIODS)
        if period:
            start, end = self._period_range(period)
            if start:
                domain.append((field, '>=', bound(start)))
            if end:
                domain.append((field, '<', bound(end)))
        return domain, notes

    @staticmethod
    def _pick(value, allowed):
        """Return value only if it is in the whitelist, else None."""
        return value if value in allowed else None

    def _codes(self, raw, allowed, notes, label):
        """Normalise a code arg (str OR list) into validated codes.

        Unknown codes are dropped with a note. Returns a list (possibly empty).
        """
        if raw in (None, '', False):
            return []
        values = raw if isinstance(raw, (list, tuple)) else [raw]
        out = []
        for v in values:
            code = self._pick(v, allowed)
            if code:
                if code not in out:
                    out.append(code)
            elif v:
                notes.append(_("Ignored unknown %s '%s'.") % (label, v))
        return out

    def _apply_codes(self, domain, field, raw, allowed, notes, label):
        """Add a single/multi code filter to ``domain`` from a str/list arg."""
        codes = self._codes(raw, allowed, notes, label)
        if len(codes) == 1:
            domain.append((field, '=', codes[0]))
        elif codes:
            domain.append((field, 'in', codes))

    @staticmethod
    def _sort_order(sort, field='create_date'):
        """Map a sort token to an ORM order string (or None for default)."""
        if sort == 'newest':
            return '%s desc' % field
        if sort == 'oldest':
            return '%s asc' % field
        return None

    def _resolve(self, model, name, domain=None, limit=200):
        """Generic ilike name resolver -> ids ([] if nothing matches)."""
        if not name:
            return []
        dom = [('name', 'ilike', name)] + (domain or [])
        return self.env[model].search(dom, limit=limit).ids

    def _resolve_res_country_ids(self, name):
        return self._resolve('res.country', name, limit=50)

    def _resolve_user_ids(self, name):
        return self._resolve('res.users', name, limit=50)

    def _resolve_employee_ids(self, name):
        return self._resolve('hr.employee', name, limit=50)

    def _resolve_department_ids(self, name):
        return self._resolve('hr.department', name, limit=50)

    def _resolve_leave_type_ids(self, name):
        return self._resolve('hr.leave.type', name, limit=50)

    def _resolve_hall_ids(self, name):
        return self._resolve('dsl.sl', name, limit=100)

    def _resolve_room_ids(self, name):
        return self._resolve('dsl.room', name, limit=200)

    def _resolve_room_type_ids(self, name):
        return self._resolve('dsl.room.type', name, limit=100)

    def _resolve_semester_ids(self, name):
        return self._resolve('dsl.semester', name, limit=50)

    def _resolve_semester_type_ids(self, name):
        return self._resolve('dsl.semester.type', name, limit=50)

    def _resolve_complain_category_ids(self, name):
        return self._resolve('dsl.sl.complain.category', name, limit=50)

    def _resolve_relationship_ids(self, name):
        return self._resolve('dsl.sl.relationship', name, limit=50)

    def _resolve_partner_ids(self, name):
        return self._resolve('res.partner', name, limit=50)

    def _resolve_student_ids(self, name):
        """Match a student on display name OR the human Student ID string."""
        if not name:
            return []
        return self.env['dsl.student'].search(
            ['|', ('name', 'ilike', name),
             ('student_id_string', 'ilike', name)], limit=200).ids

    def _housed_student_ids(self):
        """Ids of students with a currently-approved hall allocation."""
        allocs = self.env['dsl.sl.allocation.request'].search(
            [('state', '=', ALLOC_HOUSED_STATE)])
        return allocs.mapped('student_id').ids

    def _group_count(self, Model, domain, field):
        """Return [{'key': str, 'count': int}] grouped by ``field``.

        Uses ``read_group`` for stored scalar/relational fields; falls back to a
        Python tally for many2many/one2many AND for non-stored computed/related
        fields (which ``read_group`` cannot group).
        """
        fdef = Model._fields.get(field)
        if fdef is None:
            return []
        is_stored = getattr(fdef, 'store', True)
        if fdef.type in ('many2many', 'one2many') or not is_stored:
            rows = {}
            is_x2many = fdef.type in ('many2many', 'one2many')
            sel = None
            if fdef.type == 'selection':
                try:
                    sel = dict(fdef._description_selection(self.env))
                except Exception:  # noqa: BLE001
                    sel = None
            for rec in Model.search(domain):
                vals = rec[field]
                if is_x2many:
                    if not vals:
                        rows['(none)'] = rows.get('(none)', 0) + 1
                    else:
                        for v in vals:
                            key = v.display_name or '(unnamed)'
                            rows[key] = rows.get(key, 0) + 1
                elif fdef.type == 'many2one':
                    key = vals.display_name if vals else '(none)'
                    rows[key] = rows.get(key, 0) + 1
                else:
                    if vals in (False, None, ''):
                        key = '(none)'
                    elif sel:
                        key = sel.get(vals, vals)
                    else:
                        key = vals
                    rows[key] = rows.get(key, 0) + 1
            out = [{'key': k, 'count': c} for k, c in rows.items()]
            out.sort(key=lambda d: d['count'], reverse=True)
            return out
        data = Model.read_group(domain, [field], [field], lazy=False)
        sel = None
        if fdef.type == 'selection':
            try:
                sel = dict(fdef._description_selection(self.env))
            except Exception:  # noqa: BLE001
                sel = None
        out = []
        for d in data:
            raw = d.get(field)
            if isinstance(raw, (list, tuple)):  # many2one -> (id, name)
                key = raw[1] if len(raw) > 1 else str(raw[0])
            elif raw in (False, None):
                key = '(none)'
            elif sel:
                key = sel.get(raw, raw)
            else:
                key = raw
            out.append({'key': key,
                        'count': d.get('__count', d.get(field + '_count', 0))})
        out.sort(key=lambda x: x['count'], reverse=True)
        return out

    def _aggregate(self, Model, domain, measure, op):
        """Sum/avg a whitelisted numeric measure over ``domain`` in Python.

        Python mapping (not read_group) so it also works for computed,
        non-stored monetary fields. ``op`` is 'sum' or 'avg'.
        """
        recs = Model.search(domain)
        vals = [v for v in recs.mapped(measure) if isinstance(v, (int, float))]
        if op == 'avg':
            value = (sum(vals) / len(vals)) if vals else 0.0
        else:
            value = sum(vals)
        return {'measure': measure, 'op': op, 'count': len(recs),
                'value': round(value, 2)}

    def _finish(self, Model, domain, mode, group_by, group_map, formatter,
                label, order=None, measure=None, agg_measures=None,
                agg_op='sum'):
        """Common count/list/group/aggregate execution + compact return shape."""
        mode = self._pick(mode, MODES) or 'count'
        if mode == 'aggregate':
            allowed = list(agg_measures or [])
            if not measure or measure not in allowed:
                return {'note': (_("measure must be one of: %s")
                                 % ", ".join(allowed)) if allowed else
                        _("Aggregation is not supported for this query.")}
            op = self._pick(agg_op, AGG_OPS) or 'sum'
            agg = self._aggregate(Model, domain, measure, op)
            return {
                'summary': _("%s of %s over %d %s")
                % (op, measure, agg['count'], label),
                'measure': measure, 'op': op,
                'value': agg['value'], 'count': agg['count'],
            }
        if mode == 'group' or group_by:
            if not group_by or group_by not in group_map:
                return {'note': _("group_by must be one of: %s")
                        % ", ".join(sorted(group_map))}
            field = group_map[group_by]
            groups = self._group_count(Model, domain, field)
            result = {
                'summary': _("%s grouped by %s") % (label, group_by),
                'count': Model.search_count(domain),
                'rows': groups,
            }
            fdef = Model._fields.get(field)
            if fdef is not None and fdef.type in ('many2many', 'one2many'):
                note = _("Breakdown is non-exclusive: a record can appear "
                         "under several groups, so the rows may sum to more "
                         "than count.")
                result['note'] = note
            return result
        total = Model.search_count(domain)
        if mode == 'list':
            cap = self._list_cap()
            recs = Model.search(domain, limit=cap, order=order)
            out = {
                'summary': _("%d %s") % (total, label),
                'count': total,
                'rows': [formatter(r) for r in recs],
            }
            if total > cap:
                out['note'] = _("Showing %d of %d; +%d more.") % (
                    cap, total, total - cap)
            return out
        return {'summary': _("%d %s") % (total, label),
                'count': total, 'rows': []}

    def _list_cap(self):
        """Row cap for list mode: raised by the export path via context,
        otherwise the normal chat cap."""
        return self.env.context.get('ai_export_limit') or LIST_CAP

    @staticmethod
    def _with_notes(res, notes):
        """Prepend accumulated notes to a result dict's note."""
        if notes:
            res['note'] = " ".join(notes + ([res['note']] if res.get('note')
                                             else []))
        return res

    @staticmethod
    def _sel_label(rec, fname):
        """Human-readable label of a Selection value (None if unset)."""
        val = rec[fname]
        if not val:
            return None
        try:
            return dict(
                rec._fields[fname]._description_selection(rec.env)
            ).get(val, val)
        except Exception:  # noqa: BLE001 - defensive
            return val

    # ------------------------------------------------------------------ #
    #  TOOL: query_students
    # ------------------------------------------------------------------ #
    def _tool_query_students(self, args):
        Student = self.env['dsl.student']
        domain = list(self._company_domain(Student))
        notes = []

        gender = self._pick(args.get('gender'), STUDENT_GENDER)
        if gender:
            domain.append(('gender', '=', gender))

        blood = self._pick(args.get('blood_group'), BLOOD_GROUP)
        if blood:
            domain.append(('blood_group', '=', blood))

        if args.get('semester_year'):
            domain.append(('semester_year', '=', str(args['semester_year'])))

        if args.get('semester'):
            ids = self._resolve_semester_ids(args['semester'])
            if ids:
                domain.append(('semester_id', 'in', ids))
            else:
                notes.append(_("No semester matched '%s'.") % args['semester'])

        if args.get('semester_type'):
            ids = self._resolve_semester_type_ids(args['semester_type'])
            if ids:
                domain.append(('semester_type_id', 'in', ids))
            else:
                notes.append(_("No semester type matched '%s'.")
                             % args['semester_type'])

        if args.get('country'):
            ids = self._resolve_res_country_ids(args['country'])
            if ids:
                domain.append(('country_id', 'in', ids))
            else:
                notes.append(_("No country matched '%s'.") % args['country'])

        if args.get('name'):
            domain.append(('name', 'ilike', str(args['name'])))

        if args.get('student_id'):
            domain.append(('student_id_string', 'ilike',
                           str(args['student_id'])))

        # Currently housed = has a provost-approved hall allocation.
        housed = args.get('housed')
        if housed in (True, False):
            ids = self._housed_student_ids()
            domain.append(('id', 'in' if housed else 'not in', ids))

        date_dom, date_notes = self._date_domain(args, 'create_date')
        domain += date_dom
        notes += date_notes

        group_map = {
            'gender': 'gender', 'blood_group': 'blood_group',
            'semester': 'semester_id', 'semester_type': 'semester_type_id',
            'semester_year': 'semester_year', 'country': 'country_id',
        }
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS))

        # has_dues uses a computed (non-stored) field -> python filter path.
        has_dues = args.get('has_dues')
        mode = self._pick(args.get('mode'), MODES) or 'count'
        if has_dues in (True, False) and mode in ('count', 'list'):
            recs = Student.search(domain).filtered(
                lambda s: (s.total_due > 0) if has_dues else (s.total_due <= 0))
            label = _("students with dues") if has_dues else \
                _("students with no dues")
            total = len(recs)
            out = {'summary': _("%d %s") % (total, label), 'count': total,
                   'rows': []}
            if mode == 'list':
                cap = self._list_cap()
                out['rows'] = [self._student_row(s) for s in recs[:cap]]
                if total > cap:
                    out['note'] = _("Showing %d of %d; +%d more.") % (
                        cap, total, total - cap)
            return self._with_notes(out, notes)

        res = self._finish(Student, domain, args.get('mode'),
                           args.get('group_by'), group_map, self._student_row,
                           _("students"), order=order,
                           measure=args.get('measure'),
                           agg_measures=['total_payable', 'total_paid',
                                         'total_due'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    @staticmethod
    def _student_row(r):
        return {
            'name': r.name,
            'student_id': r.student_id_string or None,
            'code': r.code or None,
            'gender': r.gender or None,
            'semester': r.semester_id.display_name if r.semester_id else None,
            'semester_year': r.semester_year or None,
            'total_due': r.total_due or 0.0,
        }

    # ------------------------------------------------------------------ #
    #  TOOL: query_allocations (dsl.sl.allocation.request — the hub)
    # ------------------------------------------------------------------ #
    def _tool_query_allocations(self, args):
        Alloc = self.env['dsl.sl.allocation.request']
        domain = list(self._company_domain(Alloc))
        notes = []

        self._apply_codes(domain, 'state', args.get('state'), ALLOC_STATE,
                          notes, 'allocation state')
        self._apply_codes(domain, 'booking_type', args.get('booking_type'),
                          ALLOC_BOOKING_TYPE, notes, 'booking type')

        request_type = self._pick(args.get('request_type'), REQUEST_TYPE)
        if request_type:
            domain.append(('request_type', '=', request_type))

        payment = self._pick(args.get('payment_status'), PAYMENT_STATUS)
        if payment:
            domain.append(('payment_status', '=', payment))

        # Convenience: housed=True -> only provost-approved allocations.
        if args.get('housed') is True:
            domain.append(('state', '=', ALLOC_HOUSED_STATE))

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('sl_id', 'in', ids))
            else:
                notes.append(_("No hall matched '%s'.") % args['hall'])

        if args.get('room'):
            ids = self._resolve_room_ids(args['room'])
            if ids:
                domain.append(('room_id', 'in', ids))
            else:
                notes.append(_("No room matched '%s'.") % args['room'])

        if args.get('semester'):
            ids = self._resolve_semester_ids(args['semester'])
            if ids:
                domain.append(('semester_id', 'in', ids))
            else:
                notes.append(_("No semester matched '%s'.") % args['semester'])

        if args.get('student'):
            ids = self._resolve_student_ids(args['student'])
            if ids:
                domain.append(('student_id', 'in', ids))
            else:
                notes.append(_("No student matched '%s'.") % args['student'])

        if args.get('semester_year'):
            domain.append(('semester_year', '=', str(args['semester_year'])))

        # date_field: created (Datetime) / start / end (Date).
        date_field_map = {'created': 'create_date', 'start': 'start_date',
                          'end': 'end_date'}
        date_field = date_field_map.get(args.get('date_field'), 'create_date')
        date_dom, date_notes = self._date_domain(
            args, date_field, is_datetime=(date_field == 'create_date'))
        domain += date_dom
        notes += date_notes

        group_map = {
            'state': 'state', 'booking_type': 'booking_type',
            'request_type': 'request_type', 'payment_status': 'payment_status',
            'hall': 'sl_id', 'room': 'room_id', 'semester': 'semester_id',
            'semester_type': 'semester_type_id',
        }
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS))

        def fmt(r):
            return {
                'reference': r.name,
                'student': r.student_id.name or None,
                'hall': r.sl_id.name if r.sl_id else None,
                'room': r.room_id.name if r.room_id else None,
                'state': self._sel_label(r, 'state'),
                'booking_type': r.booking_type or None,
                'payment_status': r.payment_status or None,
                'total_due': r.total_due or 0.0,
                'start_date': str(r.start_date) if r.start_date else None,
                'end_date': str(r.end_date) if r.end_date else None,
            }

        res = self._finish(Alloc, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("hall allocations"), order=order,
                           measure=args.get('measure'),
                           agg_measures=['total_payable', 'total_paid',
                                         'total_due', 'registration_cost',
                                         'rent_cost'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_rooms (dsl.room)
    # ------------------------------------------------------------------ #
    def _tool_query_rooms(self, args):
        Room = self.env['dsl.room']
        domain = list(self._company_domain(Room))
        notes = []

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('sl_id', 'in', ids))
            else:
                notes.append(_("No hall matched '%s'.") % args['hall'])

        if args.get('room_type'):
            ids = self._resolve_room_type_ids(args['room_type'])
            if ids:
                domain.append(('room_type_id', 'in', ids))
            else:
                notes.append(_("No room type matched '%s'.")
                             % args['room_type'])

        if args.get('is_venue') in (True, False):
            domain.append(('is_venue', '=', args['is_venue']))

        group_map = {'hall': 'sl_id', 'room_type': 'room_type_id',
                     'level': 'level_id'}
        mode = self._pick(args.get('mode'), MODES) or 'count'

        def fmt(r):
            return {
                'name': r.name,
                'hall': r.sl_id.name if r.sl_id else None,
                'room_type': r.room_type_id.name if r.room_type_id else None,
                'capacity': r.capacity or 0,
                'allocated': r.total_allocated or 0,
                'available': r.available_count or 0,
            }

        # available=True -> rooms with a free bed (non-stored computed field,
        # so narrow in Python then pin the domain by id).
        available = args.get('available')
        if available in (True, False) and mode in ('count', 'list'):
            recs = Room.search(domain).filtered(
                lambda r: (r.available_count > 0) if available
                else (r.available_count <= 0))
            label = _("rooms with free space") if available else _("full rooms")
            total = len(recs)
            out = {'summary': _("%d %s") % (total, label), 'count': total,
                   'rows': []}
            if mode == 'list':
                cap = self._list_cap()
                out['rows'] = [fmt(r) for r in recs[:cap]]
                if total > cap:
                    out['note'] = _("Showing %d of %d; +%d more.") % (
                        cap, total, total - cap)
            return self._with_notes(out, notes)

        res = self._finish(Room, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt, _("rooms"),
                           measure=args.get('measure'),
                           agg_measures=['capacity', 'total_allocated',
                                         'available_count'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_complaints (dsl.sl.complain)
    # ------------------------------------------------------------------ #
    def _tool_query_complaints(self, args):
        Complain = self.env['dsl.sl.complain']
        domain = list(self._company_domain(Complain))
        notes = []

        self._apply_codes(domain, 'state', args.get('state'), SERVICE_STATE,
                          notes, 'complaint state')
        if args.get('open') is True:
            domain.append(('state', 'in', SERVICE_OPEN_STATES))

        if args.get('category'):
            ids = self._resolve_complain_category_ids(args['category'])
            if ids:
                domain.append(('complain_category_id', 'in', ids))
            else:
                notes.append(_("No complaint category matched '%s'.")
                             % args['category'])

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('sl_id', 'in', ids))
            else:
                notes.append(_("No hall matched '%s'.") % args['hall'])

        if args.get('student'):
            ids = self._resolve_student_ids(args['student'])
            if ids:
                domain.append(('student_id', 'in', ids))
            else:
                notes.append(_("No student matched '%s'.") % args['student'])

        date_dom, date_notes = self._date_domain(args, 'complain_date',
                                                  is_datetime=False)
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'category': 'complain_category_id',
                     'hall': 'sl_id'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'complain_date')

        def fmt(r):
            return {
                'title': r.name,
                'category': (r.complain_category_id.name
                             if r.complain_category_id else None),
                'student': r.student_id.name if r.student_id else None,
                'hall': r.sl_id.name if r.sl_id else None,
                'room': r.room_id.name if r.room_id else None,
                'state': self._sel_label(r, 'state'),
                'complain_date': str(r.complain_date) if r.complain_date
                else None,
            }

        res = self._finish(Complain, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("complaints"), order=order)
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_requisitions (dsl.sl.requisition)
    # ------------------------------------------------------------------ #
    def _tool_query_requisitions(self, args):
        Req = self.env['dsl.sl.requisition']
        domain = list(self._company_domain(Req))
        notes = []

        self._apply_codes(domain, 'state', args.get('state'), SERVICE_STATE,
                          notes, 'requisition state')
        if args.get('open') is True:
            domain.append(('state', 'in', SERVICE_OPEN_STATES))

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('sl_id', 'in', ids))
            else:
                notes.append(_("No hall matched '%s'.") % args['hall'])

        if args.get('student'):
            ids = self._resolve_student_ids(args['student'])
            if ids:
                domain.append(('student_id', 'in', ids))
            else:
                notes.append(_("No student matched '%s'.") % args['student'])

        date_dom, date_notes = self._date_domain(args, 'requisition_date',
                                                  is_datetime=False)
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'hall': 'sl_id'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'requisition_date')

        def fmt(r):
            return {
                'title': r.name,
                'student': r.student_id.name if r.student_id else None,
                'hall': r.sl_id.name if r.sl_id else None,
                'room': r.room_id.name if r.room_id else None,
                'state': self._sel_label(r, 'state'),
                'requisition_date': (str(r.requisition_date)
                                     if r.requisition_date else None),
            }

        res = self._finish(Req, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("requisitions"), order=order)
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_venue_reservations (dsl.sl.venue)
    # ------------------------------------------------------------------ #
    def _tool_query_venue_reservations(self, args):
        Venue = self.env['dsl.sl.venue']
        domain = list(self._company_domain(Venue))
        notes = []

        self._apply_codes(domain, 'state', args.get('state'), VENUE_STATE,
                          notes, 'venue state')
        if args.get('open') is True:
            domain.append(('state', 'in', VENUE_OPEN_STATES))

        apply_from = self._pick(args.get('apply_from'), VENUE_APPLY_FROM)
        if apply_from:
            domain.append(('apply_from', '=', apply_from))

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('hall_id', 'in', ids))
            else:
                notes.append(_("No hall matched '%s'.") % args['hall'])

        if args.get('student'):
            ids = self._resolve_student_ids(args['student'])
            if ids:
                domain.append(('student_id', 'in', ids))
            else:
                notes.append(_("No student matched '%s'.") % args['student'])

        # start_datetime is a Datetime field -> timezone-aware bounds.
        date_dom, date_notes = self._date_domain(args, 'start_datetime',
                                                  is_datetime=True)
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'hall': 'hall_id',
                     'apply_from': 'apply_from'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'start_datetime')

        def fmt(r):
            return {
                'reference': r.name,
                'student': r.student_id.name if r.student_id else None,
                'hall': r.hall_id.name if r.hall_id else None,
                'room': r.room_id.name if r.room_id else None,
                'state': self._sel_label(r, 'state'),
                'start': self._local_dt(r.start_datetime),
                'end': self._local_dt(r.end_datetime),
            }

        res = self._finish(Venue, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("venue reservations"), order=order)
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_residence_allocations (dsl.residence.allocation)
    # ------------------------------------------------------------------ #
    def _tool_query_residence_allocations(self, args):
        Res = self.env['dsl.residence.allocation']
        domain = list(self._company_domain(Res))
        notes = []

        self._apply_codes(domain, 'state', args.get('state'), RESIDENCE_STATE,
                          notes, 'residence state')
        if args.get('housed') is True:
            domain.append(('state', '=', RESIDENCE_HOUSED_STATE))

        rtype = self._pick(args.get('residence_type'), RESIDENCE_TYPE)
        if rtype:
            domain.append(('residence_type', '=', rtype))

        booking = self._pick(args.get('booking_type'), RESIDENCE_BOOKING_TYPE)
        if booking:
            domain.append(('booking_type', '=', booking))

        payment = self._pick(args.get('payment_status'), PAYMENT_STATUS)
        if payment:
            domain.append(('payment_status', '=', payment))

        if args.get('hall'):
            ids = self._resolve_hall_ids(args['hall'])
            if ids:
                domain.append(('sl_id', 'in', ids))
            else:
                notes.append(_("No building matched '%s'.") % args['hall'])

        date_dom, date_notes = self._date_domain(args, 'create_date')
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'residence_type': 'residence_type',
                     'booking_type': 'booking_type', 'hall': 'sl_id',
                     'payment_status': 'payment_status'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS))

        def fmt(r):
            return {
                'reference': r.name,
                'resident': (r.student_id.name if r.student_id
                             else (r.user_id.name if r.user_id else None)),
                'residence_type': r.residence_type or None,
                'building': r.sl_id.name if r.sl_id else None,
                'room': r.room_id.name if r.room_id else None,
                'state': self._sel_label(r, 'state'),
                'payment_status': r.payment_status or None,
                'total_due': r.total_due or 0.0,
            }

        res = self._finish(Res, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("residence allocations"), order=order,
                           measure=args.get('measure'),
                           agg_measures=['total_payable', 'total_paid',
                                         'total_due'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_guardians (dsl.sl.guardian)
    # ------------------------------------------------------------------ #
    def _tool_query_guardians(self, args):
        Guardian = self.env['dsl.sl.guardian']
        domain = list(self._company_domain(Guardian))
        notes = []

        if args.get('relationship'):
            ids = self._resolve_relationship_ids(args['relationship'])
            if ids:
                domain.append(('relationship_id', 'in', ids))
            else:
                notes.append(_("No relationship matched '%s'.")
                             % args['relationship'])

        if args.get('name'):
            domain.append(('name', 'ilike', str(args['name'])))

        group_map = {'relationship': 'relationship_id'}

        def fmt(r):
            return {
                'name': r.name,
                'relationship': (r.relationship_id.name
                                 if r.relationship_id else None),
                'mobile': r.mobile or None,
                'email': r.email or None,
                'students': r.student_ids.mapped('name'),
            }

        res = self._finish(Guardian, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("guardians"))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: get_pipeline_stages (live states for a workflow)
    # ------------------------------------------------------------------ #
    def _tool_get_pipeline_stages(self, args):
        which = self._pick(args.get('which'), PIPELINE_WHICH)
        if not which:
            return {'note': _("which must be one of: %s")
                    % ", ".join(PIPELINE_WHICH)}
        model_map = {
            'allocations': 'dsl.sl.allocation.request',
            'residence_allocations': 'dsl.residence.allocation',
            'complaints': 'dsl.sl.complain',
            'requisitions': 'dsl.sl.requisition',
            'venues': 'dsl.sl.venue',
        }
        model = model_map[which]
        return {'which': which, 'stages': self._state_counts(model)}

    def _state_counts(self, model):
        """Live count of records per Selection value of the model's ``state``."""
        Model = self.env[model]
        base = self._company_domain(Model)
        try:
            selection = dict(
                Model._fields['state']._description_selection(self.env))
        except Exception:  # noqa: BLE001
            return []
        return [{
            'name': label,
            'code': code,
            'count': Model.search_count(base + [('state', '=', code)]),
        } for code, label in selection.items()]

    # ------------------------------------------------------------------ #
    #  TOOL: get_dashboard_summary
    # ------------------------------------------------------------------ #
    def _tool_get_dashboard_summary(self, args):
        period = self._pick(args.get('period'), PERIODS)
        Student = self.env['dsl.student']
        Alloc = self.env['dsl.sl.allocation.request']
        Room = self.env['dsl.room']
        Complain = self.env['dsl.sl.complain']
        Req = self.env['dsl.sl.requisition']
        Venue = self.env['dsl.sl.venue']

        date_dom, _n = self._date_domain(args, 'create_date')
        alloc_base = self._company_domain(Alloc) + date_dom

        alloc_by_state = self._state_counts('dsl.sl.allocation.request')

        rooms = Room.search(self._company_domain(Room))
        total_capacity = sum(rooms.mapped('capacity'))
        total_allocated = sum(rooms.mapped('total_allocated'))
        total_available = sum(rooms.mapped('available_count'))

        return {
            'period': period or 'all_time',
            'total_students': Student.search_count(
                self._company_domain(Student)),
            'housed_students': len(self._housed_student_ids()),
            'total_allocations': Alloc.search_count(alloc_base),
            'allocations_by_state': alloc_by_state,
            'rooms_total': len(rooms),
            'beds_capacity': total_capacity,
            'beds_allocated': total_allocated,
            'beds_available': total_available,
            'open_complaints': Complain.search_count(
                self._company_domain(Complain)
                + [('state', 'in', SERVICE_OPEN_STATES)]),
            'open_requisitions': Req.search_count(
                self._company_domain(Req)
                + [('state', 'in', SERVICE_OPEN_STATES)]),
            'pending_venue_reservations': Venue.search_count(
                self._company_domain(Venue)
                + [('state', 'in', VENUE_OPEN_STATES)]),
        }

    # ------------------------------------------------------------------ #
    #  TOOL: get_entity_details
    # ------------------------------------------------------------------ #
    def _tool_get_entity_details(self, args):
        name = (args.get('name') or '').strip()
        if not name:
            return {'note': _("Provide a name to look up.")}
        etype = args.get('entity_type')
        order = ['student', 'room', 'hall', 'guardian', 'employee', 'partner']
        if etype in order:
            order = [etype]
        for kind in order:
            res = self._lookup_entity(kind, name)
            if res:
                return res
        return {'note': _("No student, room, hall, guardian, employee or "
                          "contact named '%s' was found.") % name}

    def _lookup_entity(self, kind, name):
        if kind == 'student':
            recs = self.env['dsl.student'].search(
                ['|', ('name', 'ilike', name),
                 ('student_id_string', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('student', recs)
            return self._student_detail(recs)
        if kind == 'room':
            recs = self.env['dsl.room'].search(
                [('name', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('room', recs)
            return self._room_detail(recs)
        if kind == 'hall':
            recs = self.env['dsl.sl'].search([('name', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('hall', recs)
            return self._hall_detail(recs)
        if kind == 'guardian':
            recs = self.env['dsl.sl.guardian'].search(
                [('name', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('guardian', recs)
            return self._guardian_detail(recs)
        if kind == 'employee':
            recs = self.env['hr.employee'].search(
                [('name', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('employee', recs)
            return self._employee_detail(recs)
        if kind == 'partner':
            recs = self.env['res.partner'].search(
                [('name', 'ilike', name)], limit=6)
            if not recs:
                return None
            if len(recs) > 1:
                return self._candidates('partner', recs)
            r = recs
            return {'entity_type': 'partner', 'name': r.name,
                    'phone': r.phone or None, 'mobile': r.mobile or None,
                    'email': r.email or None}
        return None

    @staticmethod
    def _candidates(kind, recs):
        return {
            'disambiguation': True,
            'entity_type': kind,
            'note': _("Multiple %s records match — ask the user which one.")
            % kind,
            'candidates': [{'name': r.display_name} for r in recs],
        }

    def _student_detail(self, s):
        alloc = self.env['dsl.sl.allocation.request'].search(
            [('student_id', '=', s.id), ('state', '=', ALLOC_HOUSED_STATE)],
            limit=1, order='create_date desc')
        return {
            'entity_type': 'student',
            'name': s.name,
            'student_id': s.student_id_string or None,
            'code': s.code or None,
            'gender': s.gender or None,
            'blood_group': s.blood_group or None,
            'date_of_birth': str(s.date_of_birth) if s.date_of_birth else None,
            'mobile': s.mobile or None,
            'phone': s.phone or None,
            'email': s.email or None,
            'semester': s.semester_id.display_name if s.semester_id else None,
            'semester_year': s.semester_year or None,
            'guardians': s.guardian_ids.mapped('name'),
            'current_hall': alloc.sl_id.name if alloc and alloc.sl_id else None,
            'current_room': (alloc.room_id.name if alloc and alloc.room_id
                             else None),
            'housed': bool(alloc),
            'total_payable': s.total_payable or 0.0,
            'total_paid': s.total_paid or 0.0,
            'total_due': s.total_due or 0.0,
        }

    def _room_detail(self, r):
        return {
            'entity_type': 'room',
            'name': r.name,
            'hall': r.sl_id.name if r.sl_id else None,
            'level': r.level_id.name if r.level_id else None,
            'room_type': r.room_type_id.name if r.room_type_id else None,
            'capacity': r.capacity or 0,
            'allocated': r.total_allocated or 0,
            'available': r.available_count or 0,
            'is_venue': bool(r.is_venue),
        }

    def _hall_detail(self, h):
        return {
            'entity_type': 'hall',
            'name': h.name,
            'code': h.code or None,
            'gender_type': self._sel_label(h, 'sl_type'),
            'levels': h.level_count or 0,
            'rooms': h.room_count or 0,
            'capacity': h.capacity or 0,
            'allocated': h.total_allocated or 0,
            'available': h.available_count or 0,
            'officers': h.responsible_sl_officer_ids.mapped('name'),
            'provosts': h.responsible_provost_ids.mapped('name'),
        }

    def _guardian_detail(self, g):
        return {
            'entity_type': 'guardian',
            'name': g.name,
            'relationship': g.relationship_id.name if g.relationship_id
            else None,
            'mobile': g.mobile or None,
            'email': g.email or None,
            'students': g.student_ids.mapped('name'),
        }

    def _employee_detail(self, e):
        recent_leaves = self.env['hr.leave'].search(
            [('employee_id', '=', e.id)], limit=5, order='date_from desc')
        recent_att = self.env['hr.attendance'].search(
            [('employee_id', '=', e.id)], limit=5, order='check_in desc')
        return {
            'entity_type': 'employee',
            'name': e.name,
            'department': e.department_id.name if e.department_id else None,
            'job_title': e.job_title or None,
            'work_email': e.work_email or None,
            'remaining_leaves': e.remaining_leaves or 0.0,
            'leaves_taken': e.leaves_count or 0.0,
            'recent_leaves': [{
                'leave_type': (l.holiday_status_id.name
                               if l.holiday_status_id else None),
                'date_from': str(l.date_from) if l.date_from else None,
                'number_of_days': l.number_of_days or 0.0,
                'state': self._sel_label(l, 'state'),
            } for l in recent_leaves],
            'recent_attendance': [{
                'check_in': self._local_dt(a.check_in),
                'check_out': self._local_dt(a.check_out),
                'worked_hours': a.worked_hours or 0.0,
            } for a in recent_att],
        }

    # ------------------------------------------------------------------ #
    #  TOOL: get_action_items ("what needs attention?")
    # ------------------------------------------------------------------ #
    def _tool_get_action_items(self, args):
        """One grounded, prioritized snapshot of everything needing attention.

        Every count comes from a live ORM query run AS THE REQUESTING USER (no
        sudo). Each section is guarded independently so a missing optional
        module degrades to a note instead of crashing the whole advisor.
        """
        notes = []
        cap = ACTION_EXAMPLE_CAP

        raw_sections = args.get('sections')
        if raw_sections:
            values = (raw_sections if isinstance(raw_sections, (list, tuple))
                      else [raw_sections])
            wanted = [s for s in values if s in ACTION_SECTIONS]
            bad = [s for s in values if s not in ACTION_SECTIONS]
            if bad:
                notes.append(_("Ignored unknown section(s): %s.")
                             % ", ".join(str(b) for b in bad))
            if not wanted:
                wanted = list(ACTION_SECTIONS)
        else:
            wanted = list(ACTION_SECTIONS)

        sections = {}

        def section(key, model, domain, formatter, order=None):
            try:
                Model = self.env[model]
                dom = self._company_domain(Model) + domain
                total = Model.search_count(dom)
                recs = Model.search(dom, limit=cap, order=order)
                sections[key] = {'count': total,
                                 'examples': [formatter(r) for r in recs]}
            except Exception as exc:  # noqa: BLE001
                _logger.warning("action section %s failed: %s", key, exc)
                sections[key] = {'count': 0, 'examples': [],
                                 'note': _("Unavailable.")}

        if 'open_complaints' in wanted:
            section('open_complaints', 'dsl.sl.complain',
                    [('state', 'in', SERVICE_OPEN_STATES)],
                    lambda r: {'title': r.name,
                               'student': r.student_id.name
                               if r.student_id else None,
                               'state': self._sel_label(r, 'state')},
                    order='complain_date asc')

        if 'pending_requisitions' in wanted:
            section('pending_requisitions', 'dsl.sl.requisition',
                    [('state', 'in', SERVICE_OPEN_STATES)],
                    lambda r: {'title': r.name,
                               'student': r.student_id.name
                               if r.student_id else None,
                               'state': self._sel_label(r, 'state')},
                    order='requisition_date asc')

        if 'allocations_pending_approval' in wanted:
            section('allocations_pending_approval',
                    'dsl.sl.allocation.request',
                    [('state', 'in', ALLOC_PENDING_STATES)],
                    lambda r: {'reference': r.name,
                               'student': r.student_id.name
                               if r.student_id else None,
                               'state': self._sel_label(r, 'state')},
                    order='create_date asc')

        if 'unpaid_allocations' in wanted:
            try:
                Alloc = self.env['dsl.sl.allocation.request']
                dom = (self._company_domain(Alloc)
                       + [('state', '=', ALLOC_HOUSED_STATE),
                          ('payment_status', 'in', ['unpaid', 'partial'])])
                recs = Alloc.search(dom)
                outstanding = sum(recs.mapped('total_due'))
                sections['unpaid_allocations'] = {
                    'count': len(recs),
                    'outstanding_total': round(outstanding, 2),
                    'examples': [{'reference': r.name,
                                  'student': r.student_id.name
                                  if r.student_id else None,
                                  'total_due': r.total_due or 0.0}
                                 for r in recs[:cap]],
                }
            except Exception as exc:  # noqa: BLE001
                _logger.warning("unpaid_allocations failed: %s", exc)
                sections['unpaid_allocations'] = {'count': 0, 'examples': []}

        if 'venues_pending_approval' in wanted:
            section('venues_pending_approval', 'dsl.sl.venue',
                    [('state', 'in', VENUE_OPEN_STATES)],
                    lambda r: {'reference': r.name,
                               'student': r.student_id.name
                               if r.student_id else None,
                               'state': self._sel_label(r, 'state')},
                    order='start_datetime asc')

        if 'leaves_pending_approval' in wanted:
            section('leaves_pending_approval', 'hr.leave',
                    [('state', 'in', LEAVE_PENDING_STATES)],
                    lambda r: {'employee': r.employee_id.name
                               if r.employee_id else None,
                               'leave_type': r.holiday_status_id.name
                               if r.holiday_status_id else None,
                               'number_of_days': r.number_of_days or 0.0},
                    order='date_from asc')

        result = {'sections': sections}
        if notes:
            result['note'] = " ".join(notes)
        return result

    # ------------------------------------------------------------------ #
    #  TOOL: query_attendance (hr.attendance)
    # ------------------------------------------------------------------ #
    def _tool_query_attendance(self, args):
        Att = self.env['hr.attendance']
        domain = list(self._company_domain(Att))
        notes = []

        if args.get('employee'):
            ids = self._resolve_employee_ids(args['employee'])
            if ids:
                domain.append(('employee_id', 'in', ids))
            else:
                notes.append(_("No employee matched '%s'.") % args['employee'])

        if args.get('department'):
            ids = self._resolve_department_ids(args['department'])
            if ids:
                domain.append(('department_id', 'in', ids))
            else:
                notes.append(_("No department matched '%s'.")
                             % args['department'])

        # is_late comes from an optional module -> guard.
        has_is_late = 'is_late' in Att._fields
        has_late_min = 'late_minutes' in Att._fields
        has_overtime = 'overtime_hours' in Att._fields
        if args.get('is_late') is True and has_is_late:
            domain.append(('is_late', '=', True))
        elif args.get('is_late') is False and has_is_late:
            domain.append(('is_late', '=', False))
        elif args.get('is_late') in (True, False) and not has_is_late:
            notes.append(_("Late tracking is not installed; is_late ignored."))

        date_dom, date_notes = self._date_domain(args, 'check_in',
                                                  is_datetime=True)
        domain += date_dom
        notes += date_notes

        group_map = {'employee': 'employee_id', 'department': 'department_id'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'check_in')

        agg_measures = ['worked_hours']
        if has_late_min:
            agg_measures.append('late_minutes')
        if has_overtime:
            agg_measures.append('overtime_hours')

        def fmt(r):
            row = {
                'employee': r.employee_id.name if r.employee_id else None,
                'department': (r.department_id.name
                               if r.department_id else None),
                'check_in': self._local_dt(r.check_in),
                'check_out': self._local_dt(r.check_out),
                'worked_hours': r.worked_hours or 0.0,
            }
            if has_is_late:
                row['is_late'] = bool(r.is_late)
            if has_late_min:
                row['late_minutes'] = r.late_minutes or 0.0
            return row

        res = self._finish(Att, domain, args.get('mode'), args.get('group_by'),
                           group_map, fmt, _("attendance records"),
                           order=order, measure=args.get('measure'),
                           agg_measures=agg_measures, agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_leaves (hr.leave)
    # ------------------------------------------------------------------ #
    def _tool_query_leaves(self, args):
        Leave = self.env['hr.leave']
        domain = list(self._company_domain(Leave))
        notes = []

        if args.get('employee'):
            ids = self._resolve_employee_ids(args['employee'])
            if ids:
                domain.append(('employee_id', 'in', ids))
            else:
                notes.append(_("No employee matched '%s'.") % args['employee'])

        if args.get('department'):
            ids = self._resolve_department_ids(args['department'])
            if ids:
                domain.append(('employee_id.department_id', 'in', ids))
            else:
                notes.append(_("No department matched '%s'.")
                             % args['department'])

        if args.get('leave_type'):
            ids = self._resolve_leave_type_ids(args['leave_type'])
            if ids:
                domain.append(('holiday_status_id', 'in', ids))
            else:
                notes.append(_("No leave type matched '%s'.")
                             % args['leave_type'])

        state = self._pick(args.get('state'), LEAVE_STATE)
        if state:
            domain.append(('state', '=', state))

        date_dom, date_notes = self._date_domain(args, 'date_from',
                                                  is_datetime=True)
        domain += date_dom
        notes += date_notes

        group_map = {'employee': 'employee_id',
                     'leave_type': 'holiday_status_id', 'state': 'state'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'date_from')

        def fmt(r):
            return {
                'employee': r.employee_id.name if r.employee_id else None,
                'leave_type': (r.holiday_status_id.name
                               if r.holiday_status_id else None),
                'date_from': str(r.date_from) if r.date_from else None,
                'date_to': str(r.date_to) if r.date_to else None,
                'number_of_days': r.number_of_days or 0.0,
                'state': self._sel_label(r, 'state'),
            }

        res = self._finish(Leave, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt, _("leaves"),
                           order=order, measure=args.get('measure'),
                           agg_measures=['number_of_days', 'number_of_hours'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_employees (hr.employee) — punctuality + leave balance
    # ------------------------------------------------------------------ #
    def _tool_query_employees(self, args):
        Emp = self.env['hr.employee']
        domain = list(self._company_domain(Emp))
        notes = []

        if args.get('department'):
            ids = self._resolve_department_ids(args['department'])
            if ids:
                domain.append(('department_id', 'in', ids))
            else:
                notes.append(_("No department matched '%s'.")
                             % args['department'])

        if args.get('name'):
            domain.append(('name', 'ilike', str(args['name'])))

        has_late_count = 'late_check_in_count' in Emp._fields
        has_att_state = 'attendance_state' in Emp._fields

        group_map = {'department': 'department_id'}

        # Ranking sorts (list mode only). remaining_leaves / leaves_count are
        # NON-STORED computed fields, so we sort the recordset in Python.
        sort = args.get('sort')
        sort_key = {
            'most_leave': ('leaves_count', True),
            'highest_balance': ('remaining_leaves', True),
            'lowest_balance': ('remaining_leaves', False),
        }
        if has_late_count:
            sort_key['most_late'] = ('late_check_in_count', True)
            sort_key['least_late'] = ('late_check_in_count', False)
        elif sort in ('most_late', 'least_late'):
            notes.append(_("Late tracking is not installed; sort ignored."))
            sort = None

        def fmt(r):
            row = {
                'name': r.name,
                'department': (r.department_id.name
                               if r.department_id else None),
                'remaining_leaves': r.remaining_leaves or 0.0,
                'leaves_count': r.leaves_count or 0.0,
            }
            if has_late_count:
                row['late_check_in_count'] = r.late_check_in_count or 0
            if has_att_state:
                row['attendance_state'] = r.attendance_state or None
            return row

        agg_measures = ['remaining_leaves', 'leaves_count']
        if has_late_count:
            agg_measures.append('late_check_in_count')

        mode = self._pick(args.get('mode'), MODES) or 'count'
        skey = sort_key.get(sort)
        if skey and mode == 'list' and not args.get('group_by'):
            field, reverse = skey
            recs = Emp.search(domain)
            total = len(recs)
            recs = recs.sorted(key=lambda r: (r[field] or 0), reverse=reverse)
            cap = self._list_cap()
            out = {'summary': _("%d employees") % total, 'count': total,
                   'rows': [fmt(r) for r in recs[:cap]]}
            if total > cap:
                out['note'] = _("Showing %d of %d; +%d more.") % (
                    cap, total, total - cap)
            return self._with_notes(out, notes)

        res = self._finish(Emp, domain, args.get('mode'), args.get('group_by'),
                           group_map, fmt, _("employees"),
                           measure=args.get('measure'),
                           agg_measures=agg_measures, agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_sales (sale.order — generic)
    # ------------------------------------------------------------------ #
    def _tool_query_sales(self, args):
        Sale = self.env['sale.order']
        domain = list(self._company_domain(Sale))
        notes = []

        state = self._pick(args.get('state'), SALE_STATE)
        if state:
            domain.append(('state', '=', state))

        if args.get('customer'):
            ids = self._resolve_partner_ids(args['customer'])
            if ids:
                domain.append(('partner_id', 'in', ids))
            else:
                notes.append(_("No customer matched '%s'.") % args['customer'])

        date_dom, date_notes = self._date_domain(args, 'date_order',
                                                  is_datetime=True)
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'customer': 'partner_id'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'date_order')

        def fmt(r):
            return {
                'name': r.name,
                'customer': r.partner_id.name if r.partner_id else None,
                'state': self._sel_label(r, 'state'),
                'amount_total': r.amount_total or 0.0,
                'date_order': self._local_dt(r.date_order),
            }

        res = self._finish(Sale, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("sales orders"), order=order,
                           measure=args.get('measure'),
                           agg_measures=['amount_total', 'amount_untaxed'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL: query_invoices (account.move — customer invoices, generic)
    # ------------------------------------------------------------------ #
    def _tool_query_invoices(self, args):
        Move = self.env['account.move']
        domain = [('move_type', '=', 'out_invoice')] + \
            self._company_domain(Move)
        notes = []

        state = self._pick(args.get('state'), MOVE_STATE)
        if state:
            domain.append(('state', '=', state))

        payment = self._pick(args.get('payment_state'), MOVE_PAYMENT_STATE)
        if payment:
            domain.append(('payment_state', '=', payment))

        if args.get('unpaid') is True:
            domain += [('state', '=', 'posted'),
                       ('payment_state', 'in', ['not_paid', 'partial'])]

        if args.get('customer'):
            ids = self._resolve_partner_ids(args['customer'])
            if ids:
                domain.append(('partner_id', 'in', ids))
            else:
                notes.append(_("No customer matched '%s'.") % args['customer'])

        date_dom, date_notes = self._date_domain(args, 'invoice_date',
                                                  is_datetime=False)
        domain += date_dom
        notes += date_notes

        group_map = {'state': 'state', 'payment_state': 'payment_state',
                     'customer': 'partner_id'}
        order = self._sort_order(self._pick(args.get('sort'), SORT_OPTIONS),
                                 'invoice_date')

        def fmt(r):
            return {
                'name': r.name,
                'customer': r.partner_id.name if r.partner_id else None,
                'state': self._sel_label(r, 'state'),
                'payment_state': self._sel_label(r, 'payment_state'),
                'amount_total': r.amount_total or 0.0,
                'amount_residual': r.amount_residual or 0.0,
                'invoice_date': str(r.invoice_date) if r.invoice_date
                else None,
            }

        res = self._finish(Move, domain, args.get('mode'),
                           args.get('group_by'), group_map, fmt,
                           _("customer invoices"), order=order,
                           measure=args.get('measure'),
                           agg_measures=['amount_total', 'amount_residual',
                                         'amount_tax'],
                           agg_op=args.get('agg_op'))
        return self._with_notes(res, notes)

    # ------------------------------------------------------------------ #
    #  TOOL SCHEMAS (provider-neutral, OpenAI-style function dicts)
    # ------------------------------------------------------------------ #
    def _tool_schemas(self):
        mode_prop = {'type': 'string', 'enum': MODES,
                     'description': "count = how many; list = enumerate rows "
                                    "(capped at 20); group = breakdown by "
                                    "group_by; aggregate = sum/avg of a numeric "
                                    "'measure' (only where a measure enum is "
                                    "offered)."}
        agg_op_prop = {'type': 'string', 'enum': AGG_OPS,
                       'description': "Aggregation operator for mode=aggregate "
                                      "(default sum)."}
        period_prop = {'type': 'string', 'enum': PERIODS,
                       'description': "Optional named time window."}
        date_from_prop = {'type': 'string',
                          'description': "Explicit range start 'YYYY-MM-DD'. "
                                         "Overrides period if set."}
        date_to_prop = {'type': 'string',
                        'description': "Explicit range end 'YYYY-MM-DD' "
                                       "(inclusive). Overrides period if set."}
        sort_prop = {'type': 'string', 'enum': SORT_OPTIONS,
                     'description': "List order (newest/oldest)."}

        def state_oneof(enum):
            return {'description': "One state code, or a LIST for several (OR).",
                    'oneOf': [
                        {'type': 'string', 'enum': enum},
                        {'type': 'array',
                         'items': {'type': 'string', 'enum': enum}}]}

        return [
            {'type': 'function', 'function': {
                'name': 'query_students',
                'description': "Count, list, group or aggregate hall students "
                               "(dsl.student). housed=true limits to students "
                               "with a currently-approved hall allocation. "
                               "has_dues filters by outstanding fees.",
                'parameters': {'type': 'object', 'properties': {
                    'gender': {'type': 'string', 'enum': STUDENT_GENDER},
                    'blood_group': {'type': 'string', 'enum': BLOOD_GROUP},
                    'semester': {'type': 'string',
                                 'description': "Semester name lookup."},
                    'semester_type': {'type': 'string',
                                      'description': "Semester type name "
                                                     "lookup."},
                    'semester_year': {'type': 'string',
                                      'description': "e.g. '2026'."},
                    'country': {'type': 'string',
                                'description': "Home country name (res.country)."},
                    'name': {'type': 'string',
                             'description': "Student name filter (ilike)."},
                    'student_id': {'type': 'string',
                                   'description': "Human Student ID lookup."},
                    'housed': {'type': 'boolean',
                               'description': "True = currently allocated a "
                                              "hall bed (provost-approved)."},
                    'has_dues': {'type': 'boolean',
                                 'description': "True = has outstanding fees."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string', 'enum': [
                        'gender', 'blood_group', 'semester', 'semester_type',
                        'semester_year', 'country']},
                    'measure': {'type': 'string',
                                'enum': ['total_payable', 'total_paid',
                                         'total_due']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_allocations',
                'description': "Count, list, group or aggregate hall allocation "
                               "requests (dsl.sl.allocation.request) — the "
                               "central record linking a student to a hall/room. "
                               "A currently-housed student = state "
                               "'provost_approved' (or housed=true). States: "
                               + ", ".join(ALLOC_STATE) + ".",
                'parameters': {'type': 'object', 'properties': {
                    'state': state_oneof(ALLOC_STATE),
                    'booking_type': state_oneof(ALLOC_BOOKING_TYPE),
                    'request_type': {'type': 'string', 'enum': REQUEST_TYPE},
                    'payment_status': {'type': 'string', 'enum': PAYMENT_STATUS},
                    'housed': {'type': 'boolean',
                               'description': "True = only provost-approved "
                                              "(currently housed) allocations."},
                    'hall': {'type': 'string',
                             'description': "Hall/building name lookup."},
                    'room': {'type': 'string',
                             'description': "Room name/number lookup."},
                    'student': {'type': 'string',
                                'description': "Student name or ID lookup."},
                    'semester': {'type': 'string',
                                 'description': "Semester name lookup."},
                    'semester_year': {'type': 'string'},
                    'date_field': {'type': 'string',
                                   'enum': ['created', 'start', 'end'],
                                   'description': "Which date period/date_from/"
                                                  "date_to apply to (default "
                                                  "created)."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string', 'enum': [
                        'state', 'booking_type', 'request_type',
                        'payment_status', 'hall', 'room', 'semester',
                        'semester_type']},
                    'measure': {'type': 'string',
                                'enum': ['total_payable', 'total_paid',
                                         'total_due', 'registration_cost',
                                         'rent_cost']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_rooms',
                'description': "Count, list, group or aggregate rooms "
                               "(dsl.room). available=true limits to rooms with "
                               "a free bed; aggregate capacity / total_allocated "
                               "/ available_count for occupancy totals.",
                'parameters': {'type': 'object', 'properties': {
                    'hall': {'type': 'string',
                             'description': "Hall/building name lookup."},
                    'room_type': {'type': 'string',
                                  'description': "Room type name lookup."},
                    'available': {'type': 'boolean',
                                  'description': "True = has at least one free "
                                                 "bed."},
                    'is_venue': {'type': 'boolean',
                                 'description': "True = venue/event room."},
                    'group_by': {'type': 'string',
                                 'enum': ['hall', 'room_type', 'level']},
                    'measure': {'type': 'string',
                                'enum': ['capacity', 'total_allocated',
                                         'available_count']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_complaints',
                'description': "Count, list or group student complaints "
                               "(dsl.sl.complain). open=true = states "
                               + ", ".join(SERVICE_OPEN_STATES) + ". period / "
                               "date_from / date_to apply to complain_date.",
                'parameters': {'type': 'object', 'properties': {
                    'state': state_oneof(SERVICE_STATE),
                    'open': {'type': 'boolean',
                             'description': "True = not yet completed/cancelled."},
                    'category': {'type': 'string',
                                 'description': "Complaint category name."},
                    'hall': {'type': 'string',
                             'description': "Hall/building name lookup."},
                    'student': {'type': 'string',
                                'description': "Student name or ID lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['state', 'category', 'hall']},
                    'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_requisitions',
                'description': "Count, list or group student requisitions "
                               "(dsl.sl.requisition). open=true = states "
                               + ", ".join(SERVICE_OPEN_STATES) + ". period / "
                               "date_from / date_to apply to requisition_date.",
                'parameters': {'type': 'object', 'properties': {
                    'state': state_oneof(SERVICE_STATE),
                    'open': {'type': 'boolean',
                             'description': "True = not yet completed/cancelled."},
                    'hall': {'type': 'string',
                             'description': "Hall/building name lookup."},
                    'student': {'type': 'string',
                                'description': "Student name or ID lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string', 'enum': ['state', 'hall']},
                    'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_venue_reservations',
                'description': "Count, list or group venue reservations "
                               "(dsl.sl.venue). open=true = states "
                               + ", ".join(VENUE_OPEN_STATES) + " (awaiting a "
                               "decision). period / date_from / date_to apply "
                               "to start_datetime.",
                'parameters': {'type': 'object', 'properties': {
                    'state': state_oneof(VENUE_STATE),
                    'open': {'type': 'boolean',
                             'description': "True = submitted/verified/approved "
                                            "but not finalised."},
                    'apply_from': {'type': 'string', 'enum': VENUE_APPLY_FROM},
                    'hall': {'type': 'string',
                             'description': "Hall/building name lookup."},
                    'student': {'type': 'string',
                                'description': "Student name or ID lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['state', 'hall', 'apply_from']},
                    'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_residence_allocations',
                'description': "Count, list, group or aggregate UNIVERSITY "
                               "RESIDENCE allocations (dsl.residence.allocation) "
                               "— distinct from hall allocations, for faculty/"
                               "staff/guest/student residents. Housed = state "
                               "'approved' (NOT provost_approved). States: "
                               + ", ".join(RESIDENCE_STATE) + ".",
                'parameters': {'type': 'object', 'properties': {
                    'state': state_oneof(RESIDENCE_STATE),
                    'housed': {'type': 'boolean',
                               'description': "True = only approved (currently "
                                              "housed) residence allocations."},
                    'residence_type': {'type': 'string',
                                       'enum': RESIDENCE_TYPE},
                    'booking_type': {'type': 'string',
                                     'enum': RESIDENCE_BOOKING_TYPE},
                    'payment_status': {'type': 'string', 'enum': PAYMENT_STATUS},
                    'hall': {'type': 'string',
                             'description': "Residence building name lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string', 'enum': [
                        'state', 'residence_type', 'booking_type', 'hall',
                        'payment_status']},
                    'measure': {'type': 'string',
                                'enum': ['total_payable', 'total_paid',
                                         'total_due']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_guardians',
                'description': "Count, list or group student guardians "
                               "(dsl.sl.guardian).",
                'parameters': {'type': 'object', 'properties': {
                    'relationship': {'type': 'string',
                                     'description': "Relationship name lookup "
                                                    "(e.g. father, mother)."},
                    'name': {'type': 'string',
                             'description': "Guardian name filter (ilike)."},
                    'group_by': {'type': 'string', 'enum': ['relationship']},
                    'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'get_pipeline_stages',
                'description': "Return the live state list (name, code, count) "
                               "for a workflow so you never assume a state that "
                               "is not configured. Use when unsure which states "
                               "exist.",
                'parameters': {'type': 'object', 'properties': {
                    'which': {'type': 'string', 'enum': PIPELINE_WHICH},
                }, 'required': ['which']},
            }},
            {'type': 'function', 'function': {
                'name': 'get_dashboard_summary',
                'description': "High-level snapshot: total & housed students, "
                               "allocations by state, bed capacity / allocated / "
                               "available, and open complaints, requisitions and "
                               "pending venue reservations.",
                'parameters': {'type': 'object', 'properties': {
                    'period': period_prop,
                    'date_from': date_from_prop, 'date_to': date_to_prop,
                }},
            }},
            {'type': 'function', 'function': {
                'name': 'get_entity_details',
                'description': "Look up the full profile of a named student, "
                               "room, hall/building, guardian, employee or "
                               "contact. Student includes current hall/room, "
                               "housed status, guardians and outstanding fees; "
                               "employee includes leave balance, recent leaves "
                               "and attendance. If several match, returns "
                               "candidates to disambiguate.",
                'parameters': {'type': 'object', 'properties': {
                    'name': {'type': 'string'},
                    'entity_type': {'type': 'string', 'enum': [
                        'student', 'room', 'hall', 'guardian', 'employee',
                        'partner']},
                }, 'required': ['name']},
            }},
            {'type': 'function', 'function': {
                'name': 'get_action_items',
                'description': "One grounded 'what needs attention?' snapshot "
                               "with live counts + up to 5 examples each: open "
                               "complaints, pending requisitions, allocations "
                               "awaiting approval, unpaid housed allocations "
                               "(with outstanding total), venue reservations "
                               "awaiting a decision, and leaves pending "
                               "approval. Rank by urgency — never invent a "
                               "number.",
                'parameters': {'type': 'object', 'properties': {
                    'sections': {'type': 'array',
                                 'items': {'type': 'string',
                                           'enum': ACTION_SECTIONS},
                                 'description': "Optional whitelist of sections; "
                                                "omit for all."},
                }},
            }},
            {'type': 'function', 'function': {
                'name': 'query_attendance',
                'description': "Count, list, group or aggregate employee "
                               "attendance (hr.attendance). period / date_from / "
                               "date_to apply to check_in.",
                'parameters': {'type': 'object', 'properties': {
                    'employee': {'type': 'string',
                                 'description': "Employee name lookup."},
                    'department': {'type': 'string',
                                   'description': "Department name lookup."},
                    'is_late': {'type': 'boolean',
                                'description': "Filter late arrivals (only if "
                                               "late tracking is installed)."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['employee', 'department']},
                    'measure': {'type': 'string',
                                'enum': ['worked_hours', 'late_minutes',
                                         'overtime_hours']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_leaves',
                'description': "Count, list, group or aggregate employee leaves "
                               "(hr.leave). state 'validate'=Approved, "
                               "'confirm'=To Approve. period / date_from / "
                               "date_to apply to date_from. For who-takes-leave-"
                               "most, group_by=employee.",
                'parameters': {'type': 'object', 'properties': {
                    'employee': {'type': 'string',
                                 'description': "Employee name lookup."},
                    'department': {'type': 'string',
                                   'description': "Department name lookup."},
                    'leave_type': {'type': 'string',
                                   'description': "Leave type name lookup."},
                    'state': {'type': 'string', 'enum': LEAVE_STATE},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['employee', 'leave_type', 'state']},
                    'measure': {'type': 'string',
                                'enum': ['number_of_days', 'number_of_hours']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_employees',
                'description': "Count, list, group or aggregate employees "
                               "(hr.employee) for punctuality and leave-BALANCE "
                               "questions. remaining_leaves = balance. Use sort "
                               "to rank: most_late/least_late, highest_balance/"
                               "lowest_balance/most_leave. For leave FREQUENCY "
                               "use query_leaves grouped by employee instead.",
                'parameters': {'type': 'object', 'properties': {
                    'department': {'type': 'string',
                                   'description': "Department name lookup."},
                    'name': {'type': 'string',
                             'description': "Employee name filter (ilike)."},
                    'sort': {'type': 'string', 'enum': EMPLOYEE_SORT,
                             'description': "Ranking order (list mode only)."},
                    'group_by': {'type': 'string', 'enum': ['department']},
                    'measure': {'type': 'string',
                                'enum': ['remaining_leaves', 'leaves_count',
                                         'late_check_in_count']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_sales',
                'description': "Count, list, group or aggregate sales orders "
                               "(sale.order). period / date_from / date_to apply "
                               "to date_order.",
                'parameters': {'type': 'object', 'properties': {
                    'state': {'type': 'string', 'enum': SALE_STATE},
                    'customer': {'type': 'string',
                                 'description': "Customer name lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['state', 'customer']},
                    'measure': {'type': 'string',
                                'enum': ['amount_total', 'amount_untaxed']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
            {'type': 'function', 'function': {
                'name': 'query_invoices',
                'description': "Count, list, group or aggregate customer "
                               "invoices (account.move, out_invoice). unpaid="
                               "true = posted and not fully paid. "
                               "amount_residual is the outstanding amount. "
                               "period / date_from / date_to apply to "
                               "invoice_date.",
                'parameters': {'type': 'object', 'properties': {
                    'state': {'type': 'string', 'enum': MOVE_STATE},
                    'payment_state': {'type': 'string',
                                      'enum': MOVE_PAYMENT_STATE},
                    'unpaid': {'type': 'boolean',
                               'description': "True = posted and not fully paid."},
                    'customer': {'type': 'string',
                                 'description': "Customer name lookup."},
                    'period': period_prop, 'date_from': date_from_prop,
                    'date_to': date_to_prop, 'sort': sort_prop,
                    'group_by': {'type': 'string',
                                 'enum': ['state', 'payment_state', 'customer']},
                    'measure': {'type': 'string',
                                'enum': ['amount_total', 'amount_residual',
                                         'amount_tax']},
                    'agg_op': agg_op_prop, 'mode': mode_prop,
                }, 'required': ['mode']},
            }},
        ]
