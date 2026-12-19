from datetime import datetime, date
import re
import pytz
import base64
import logging
from odoo import http, fields
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.account.controllers.portal import PortalAccount
from odoo.addons.account_payment.controllers.payment import PaymentPortal

_logger = logging.getLogger(__name__)

class SLPaymentPortal(PaymentPortal):
    @http.route('/invoice/transaction/<int:invoice_id>', type='json', auth='public')
    def invoice_transaction(self, invoice_id, access_token=None, **kwargs):
        if not access_token:
            # Fallback to fetching the access token for the requested invoice if not provided in the RPC call.
            # This fixes the RPC error when a logged-in user pays an invoice navigated to without a token in the URL.
            invoice = request.env['account.move'].sudo().browse(invoice_id)
            if invoice.exists():
                access_token = invoice.access_token
        return super().invoice_transaction(invoice_id, access_token=access_token, **kwargs)

class SlCorePortalController(PortalAccount):
    """
    Custom portal for sl_partner_type == 'user'.
    Intercepts /my and provides:
      - Home dashboard with invoice payment summary
      - Invoice list
      - My Profile (update name / phone / email)
      - Change Password
    All other partner types fall through to their own portal modules.
    """

    # ─────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────
    def _is_user_partner(self):
        """Return True for 'user' and 'student' — both access SL portal pages."""
        return request.env.user.partner_id.sl_partner_type in ('user', 'student')

    def _get_partner(self):
        return request.env.user.partner_id

    def _get_active_hall_alloc(self, student=None):
        """Retrieve active provost-approved hall allocation for the current student/user."""
        if 'dsl.sl.allocation.request' not in request.env:
            return False
        if student is None and 'dsl.student' in request.env:
            partner = self._get_partner()
            student = request.env['dsl.student'].sudo().search([
                '|', ('partner_id', '=', partner.id), ('user_id', '=', request.env.user.id)
            ], limit=1)
        domain = [('state', '=', 'provost_approved')]
        if student:
            domain.append(('student_id', '=', student.id))
        else:
            domain.append(('user_id', '=', request.env.user.id))
        return request.env['dsl.sl.allocation.request'].sudo().search(domain, order='id desc', limit=1)

    def _get_invoice_summary(self, partner):
        """Return posted out-invoices for this partner with totals."""
        try:
            env = request.env
        except Exception:
            env = partner.env
        invoices = env['account.move'].sudo().search([
            ('partner_id', '=', partner.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ], order='invoice_date desc')
        total_payable = sum(invoices.mapped('amount_total'))
        total_paid    = sum(m.amount_total - m.amount_residual for m in invoices)
        total_due     = sum(invoices.mapped('amount_residual'))
        return invoices, total_payable, total_paid, total_due

    def _resolve_student_gender(self, student):
        """
        Return the student's gender ('male' or 'female').
        If student.gender is blank, attempt to auto-detect from any existing/previous
        hall allocation (sl_id.sl_type in ('male', 'female')) and backfill student.gender.
        """
        if not student:
            return False
        if student.gender in ('male', 'female'):
            return student.gender

        env = student.env
        if 'dsl.sl.allocation.request' in env:
            prev_alloc = env['dsl.sl.allocation.request'].sudo().search([
                ('student_id', '=', student.id),
                ('sl_id.sl_type', 'in', ['male', 'female']),
            ], order='id desc', limit=1)
            if prev_alloc and prev_alloc.sl_id and prev_alloc.sl_id.sl_type in ('male', 'female'):
                inferred = prev_alloc.sl_id.sl_type
                try:
                    student.sudo().write({'gender': inferred})
                except Exception:
                    pass
                return inferred

        return student.gender or False

    def _get_student_dashboard_values(self, partner):
        try:
            env = request.env
        except Exception:
            env = partner.env
        invoices, total_payable, total_paid, total_due = self._get_invoice_summary(partner)

        # 1. Student Record
        student = env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1)

        # 2. Dynamic Greeting based on student's local timezone
        user = partner.user_ids[:1] or (hasattr(env, 'user') and env.user)
        tz = (user and user.tz) or 'Asia/Dhaka'
        try:
            now = datetime.now(pytz.timezone(tz))
        except Exception:
            now = datetime.now()
        hour = now.hour
        if hour < 12:
            greeting = "Good Morning"
        elif 12 <= hour < 17:
            greeting = "Good Afternoon"
        else:
            greeting = "Good Evening"

        # 3. Department & Student ID
        department_name = ""
        student_id_string = ""
        student_name = partner.name
        if student:
            student_name = student.name or partner.name
            student_id_string = student.student_id_string or student.code or ""
            if hasattr(student, 'department_id') and student.department_id:
                department_name = student.department_id.name
            elif hasattr(student, 'semester_id') and student.semester_id:
                department_name = student.semester_id.name

        # 4. Active Provost-Approved Hall Allocation
        active_alloc = None
        if 'dsl.sl.allocation.request' in env and student:
            active_alloc = env['dsl.sl.allocation.request'].sudo().search([
                ('student_id', '=', student.id),
                ('state', '=', 'provost_approved')
            ], limit=1, order='id desc')

        if active_alloc:
            room_name = active_alloc.room_id.name if active_alloc.room_id else "Allocated"
            hall_name = active_alloc.sl_id.name if active_alloc.sl_id else "Hall Allocated"
            floor_name = active_alloc.level_id.name if active_alloc.level_id else "Floor 1"
            building_name = active_alloc.sl_id.code or "Main Building"
            seat_display = f"Bed {active_alloc.id % (active_alloc.room_id.capacity or 4) + 1}" if (active_alloc.room_id and active_alloc.room_id.capacity > 1) else "Allocated"
            room_info = {
                'has_room': True,
                'alloc_id': active_alloc.id,
                'hall_id': active_alloc.sl_id.id if active_alloc.sl_id else False,
                'level_id': active_alloc.level_id.id if active_alloc.level_id else False,
                'room_id': active_alloc.room_id.id if active_alloc.room_id else False,
                'hall_name': hall_name,
                'building_name': building_name,
                'floor_name': floor_name,
                'room_name': room_name,
                'seat_name': seat_display,
                'status': "Active",
                'alloc_ref': active_alloc.name or "",
                'start_date': active_alloc.start_date.strftime('%d %b %Y') if active_alloc.start_date else "",
                'end_date': active_alloc.end_date.strftime('%d %b %Y') if active_alloc.end_date else "",
            }
        else:
            room_info = {
                'has_room': False,
                'alloc_id': False,
                'hall_id': False,
                'level_id': False,
                'room_id': False,
                'hall_name': "Not Allocated",
                'building_name': "",
                'floor_name': "",
                'room_name': "",
                'seat_name': "",
                'status': "Not Allocated",
                'alloc_ref': "",
                'start_date': "",
                'end_date': "",
            }

        # Check for pending Room Transfer Request
        pending_transfer = None
        if active_alloc and 'dsl.sl.room.transfer' in env:
            pending_transfer = env['dsl.sl.room.transfer'].sudo().search([
                ('allocation_id', '=', active_alloc.id),
                ('state', 'in', ['draft', 'submitted'])
            ], limit=1, order='id desc')

        # Load available halls and levels for transfer modal (filtered by student gender)
        all_halls = []
        if 'dsl.sl' in env:
            stu_gender = self._resolve_student_gender(student)
            hall_domain = [('sl_type_id.search_code', '=', 'SH')]
            if stu_gender in ('male', 'female'):
                hall_domain.append(('sl_type', 'in', [stu_gender, 'combine']))
            all_halls = env['dsl.sl'].sudo().search(hall_domain)
            if not all_halls:
                fallback_domain = [('sl_type', 'in', [stu_gender, 'combine'])] if stu_gender in ('male', 'female') else []
                all_halls = env['dsl.sl'].sudo().search(fallback_domain)

        current_hall_levels = []
        if active_alloc and active_alloc.sl_id and 'dsl.level' in env:
            current_hall_levels = env['dsl.level'].sudo().search([('sl_id', '=', active_alloc.sl_id.id)])

        transfer_types = env['dsl.room.transfer.type'].sudo().search([]) if 'dsl.room.transfer.type' in env else []


        # 5. Financial & Due Date
        unpaid_invoices = invoices.filtered(lambda inv: inv.amount_residual > 0)
        due_date_str = "All Cleared"
        if unpaid_invoices:
            with_dates = unpaid_invoices.filtered(lambda i: i.invoice_date_due)
            if with_dates:
                earliest_due = sorted(with_dates, key=lambda x: x.invoice_date_due)[0]
                due_date_str = earliest_due.invoice_date_due.strftime('Due %d %b')
            else:
                due_date_str = "Due Soon"

        # 6. Requests Counts (Complaints + Requisitions)
        complaints_count = 0
        active_complaints = 0
        if 'dsl.sl.core.complain' in env and student:
            complaints_count = env['dsl.sl.core.complain'].sudo().search_count([('student_id', '=', student.id)])
            active_complaints = env['dsl.sl.core.complain'].sudo().search_count([
                ('student_id', '=', student.id),
                ('state', 'in', ['new', 'in_progress', 'pending'])
            ])

        req_count = 0
        active_req = 0
        if 'dsl.sl.core.requisition' in env and student:
            req_count = env['dsl.sl.core.requisition'].sudo().search_count([('student_id', '=', student.id)])
            active_req = env['dsl.sl.core.requisition'].sudo().search_count([
                ('student_id', '=', student.id),
                ('state', 'not in', ['done', 'cancel', 'rejected', 'approved'])
            ])

        total_requests = complaints_count + req_count
        active_requests = active_complaints + active_req

        # 7. Recent Bills (formatted for display - purely real data)
        recent_bills = []
        for inv in invoices[:5]:
            recent_bills.append({
                'id': inv.id,
                'name': inv.name or f"Invoice #{inv.id}",
                'ref': inv.ref or (inv.invoice_origin or "Hall Bill"),
                'date': inv.invoice_date.strftime('%d %b %Y') if inv.invoice_date else "",
                'due_date': inv.invoice_date_due.strftime('%d %b %Y') if inv.invoice_date_due else "",
                'amount': inv.amount_total,
                'residual': inv.amount_residual,
                'is_paid': inv.amount_residual == 0,
            })

        # 8. Recent Notices (query published notices)
        recent_notices = []
        if 'dsl.sl.core.notice' in env:
            today = fields.Date.today()
            notices_rec = env['dsl.sl.core.notice'].sudo().search([
                ('is_published', '=', True),
                ('from_date', '<=', today),
                ('to_date', '>=', today),
            ], order='from_date desc, id desc', limit=4)
            if not notices_rec:
                notices_rec = env['dsl.sl.core.notice'].sudo().search([
                    ('is_published', '=', True),
                ], order='id desc', limit=4)

            for n in notices_rec:
                try:
                    if user and hasattr(n, '_get_target_users') and user not in n._get_target_users():
                        continue
                except Exception:
                    pass
                desc_text = re.sub(r'<[^>]+>', ' ', str(n.description or '')).strip()
                desc_text = re.sub(r'\s+', ' ', desc_text)
                date_val = n.from_date or n.create_date
                recent_notices.append({
                    'id': n.id,
                    'title': n.name,
                    'date': date_val.strftime('%d %b %Y') if date_val else "",
                    'summary': (desc_text[:90] + '…') if len(desc_text) > 90 else desc_text,
                })

        # 9. Recent Complaints (purely real data)
        recent_complaints = []
        if 'dsl.sl.core.complain' in env and student:
            complaints_records = env['dsl.sl.core.complain'].sudo().search([
                ('student_id', '=', student.id)
            ], order='create_date desc, id desc', limit=4)
            for c in complaints_records:
                category_name = c.complain_category_id.name if hasattr(c, 'complain_category_id') and c.complain_category_id else (c.name or "Complaint")
                recent_complaints.append({
                    'id': c.id,
                    'name': c.code or c.name,
                    'subject': c.name or category_name,
                    'category': category_name,
                    'date': c.create_date.strftime('%d %b %Y') if c.create_date else "",
                    'state': c.state or "new",
                })

        # 10. Emergency & Support: only the Support Mobile No of the student's level
        support_phone = ''
        if active_alloc and active_alloc.level_id:
            support_phone = (getattr(active_alloc.level_id, 'support_mobile', '') or '').strip()
        hall_contacts = [{
            'role': "Support Mobile No",
            'name': "",
            'phone': support_phone,
            'phone_link': f"tel:{support_phone}" if support_phone else "",
        }]

        # 11. Student Avatar Resolution
        from odoo.tools.image import image_data_uri
        avatar_data = None
        req_user = None
        try:
            req_user = request.env.user
        except Exception:
            req_user = None

        if student and student.picture:
            avatar_data = image_data_uri(student.picture)
        elif partner and partner.image_1920:
            avatar_data = image_data_uri(partner.image_1920)
        elif req_user and req_user.image_1920:
            avatar_data = image_data_uri(req_user.image_1920)
        elif req_user and req_user.avatar_128:
            avatar_data = image_data_uri(req_user.avatar_128)
        # 12. Dining Sessions (for Hall Timings card)
        dining_sessions = []
        if 'dsl.sl.dining.session' in env:
            session_domain = [('active', '=', True), ('state', 'not in', ['cancel'])]
            if active_alloc and active_alloc.sl_id:
                b_sessions = env['dsl.sl.dining.session'].sudo().search(
                    session_domain + ['|', ('building_id', '=', active_alloc.sl_id.id), ('building_id', '=', False)],
                    order='id asc'
                )
                if b_sessions:
                    dining_sessions = b_sessions
            if not dining_sessions:
                dining_sessions = env['dsl.sl.dining.session'].sudo().search(
                    session_domain,
                    order='id asc'
                )

        return {
            'partner': partner,
            'student': student,
            'student_name': student_name,
            'student_avatar_src': avatar_data,
            'avatar_data': avatar_data,
            'greeting': greeting,
            'department_name': department_name,
            'student_id_string': student_id_string,
            'room_info': room_info,
            'invoices': invoices[:5],
            'invoice_count': len(invoices),
            'total_payable': total_payable,
            'total_paid': total_paid,
            'total_due': total_due,
            'due_date_str': due_date_str,
            'total_requests': total_requests,
            'active_requests': active_requests,
            'recent_bills': recent_bills,
            'recent_notices': recent_notices,
            'recent_complaints': recent_complaints,
            'hall_contacts': hall_contacts,
            'all_halls': all_halls,
            'current_hall_levels': current_hall_levels,
            'transfer_types': transfer_types,
            'pending_transfer': pending_transfer,
            'today_date': date.today().strftime('%Y-%m-%d'),
            'transfer_success': bool(request.params.get('transfer_success')) if (hasattr(request, 'params') and request.params) else False,
            'transfer_ref': request.params.get('transfer_ref') if (hasattr(request, 'params') and request.params) else '',
            'dining_sessions': dining_sessions,
            'page_name': 'sl_user_home',
        }

    # ─────────────────────────────────────────────────────
    # /my  →  user dashboard
    # ─────────────────────────────────────────────────────
    @http.route(['/my', '/my/home'], type='http', auth='user', website=True)
    def home(self, **kwargs):
        sl_type = request.env.user.partner_id.sl_partner_type
        is_student = (
            sl_type == 'student'
            or bool(request.env['dsl.student'].sudo().search([('partner_id', '=', request.env.user.partner_id.id)], limit=1))
        )

        if is_student:
            partner = self._get_partner()
            values = self._get_student_dashboard_values(partner)
            return request.render('dsl_sl_core_portal.portal_student_home', values)

        if sl_type == 'user':
            partner = self._get_partner()
            invoices, total_payable, total_paid, total_due = self._get_invoice_summary(partner)
            return request.render('dsl_sl_core_portal.portal_user_home', {
                'partner':       partner,
                'invoices':      invoices[:5],
                'invoice_count': len(invoices),
                'total_payable': total_payable,
                'total_paid':    total_paid,
                'total_due':     total_due,
                'page_name':     'sl_user_home',
            })

        return super().home(**kwargs)

    # ─────────────────────────────────────────────────────
    # Invoice detail Context
    # ─────────────────────────────────────────────────────
    def _invoice_get_page_view_values(self, invoice, access_token, **kwargs):
        values = super()._invoice_get_page_view_values(invoice, access_token, **kwargs)
        if self._is_user_partner():
            values['partner'] = self._get_partner()
            values['page_name'] = 'sl_user_invoices'
        return values

    # ─────────────────────────────────────────────────────
    # Invoice list
    # ─────────────────────────────────────────────────────
    @http.route(['/my/invoices', '/my/invoices/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_invoices(self, page=1, date_begin=None, date_end=None, sortby=None, filterby=None, **kw):
        if not self._is_user_partner():
            return super().portal_my_invoices(page, date_begin, date_end, sortby, filterby, **kw)

        partner = self._get_partner()

        # Find linked student record
        student = False
        if 'dsl.student' in request.env and partner:
            student = request.env['dsl.student'].sudo().search([
                '|', ('partner_id', '=', partner.id), ('user_id.partner_id', '=', partner.id)
            ], limit=1)

        # Active or latest hall allocation
        active_alloc = self._get_active_hall_alloc(student=student)
        if not active_alloc and student and 'dsl.sl.allocation.request' in request.env:
            active_alloc = request.env['dsl.sl.allocation.request'].sudo().search([
                ('student_id', '=', student.id)
            ], order='id desc', limit=1)

        # Base query — all posted out-invoices and credit notes
        domain = [
            ('partner_id', '=', partner.id),
            ('move_type', 'in', ['out_invoice', 'out_refund']),
            ('state', '=', 'posted'),
        ]
        all_invoices = request.env['account.move'].sudo().search(domain, order='invoice_date desc')

        # Apply filter - support both ?filter= and ?filterby=
        active_filter = kw.get('filter') or filterby or 'all'
        if active_filter == 'paid':
            invoices = all_invoices.filtered(lambda m: m.amount_residual == 0)
        elif active_filter in ('due', 'unpaid', 'bill', 'bills'):
            invoices = all_invoices.filtered(lambda m: m.amount_residual > 0)
        else:
            active_filter = 'all'
            invoices = all_invoices

        # Student Ledger computation
        ledger_rows = []
        ledger_totals = {'debit': 0.0, 'credit': 0.0, 'due': 0.0}
        available_modes = []
        if student and hasattr(student, '_get_hall_ledger'):
            mode_filter = kw.get('mode') or kw.get('payment_mode')
            journal_ids = [int(mode_filter)] if (mode_filter and mode_filter.isdigit()) else None
            ledger_rows, ledger_totals = student._get_hall_ledger(journal_ids=journal_ids)
            available_modes = sorted(list({r['mode'] for r in ledger_rows if r.get('mode')}))

        # Totals computation: prefer ledger totals if ledger rows exist, otherwise invoice totals
        if ledger_rows:
            total_payable = ledger_totals.get('debit', 0.0)
            total_paid    = ledger_totals.get('credit', 0.0)
            total_due     = ledger_totals.get('due', 0.0)
        else:
            total_payable = sum(all_invoices.mapped('amount_total'))
            total_paid    = sum(m.amount_total - m.amount_residual for m in all_invoices)
            total_due     = sum(all_invoices.mapped('amount_residual'))
            ledger_totals = {
                'debit': total_payable,
                'credit': total_paid,
                'due': total_due,
            }

        # Tab resolution
        requested_tab = kw.get('tab')
        if requested_tab in ('invoices', 'invoice', 'bills'):
            active_tab = 'invoices'
        elif active_filter in ('due', 'unpaid', 'bill', 'bills', 'paid'):
            active_tab = 'invoices'
        elif requested_tab in ('ledger', 'statement'):
            active_tab = 'ledger'
        elif ledger_rows:
            active_tab = 'ledger'
        else:
            active_tab = 'invoices'

        values = {
            'partner':         partner,
            'student':         student,
            'active_alloc':    active_alloc,
            'ledger_rows':     ledger_rows,
            'ledger_totals':   ledger_totals,
            'available_modes': available_modes,
            'active_tab':      active_tab,
            'invoices':        invoices,
            'all_invoices':    all_invoices,
            'total_payable':   total_payable,
            'total_paid':      total_paid,
            'total_due':       total_due,
            'count_all':       len(all_invoices),
            'count_paid':      len(all_invoices.filtered(lambda m: m.amount_residual == 0)),
            'count_due':       len(all_invoices.filtered(lambda m: m.amount_residual > 0)),
            'current_filter':  active_filter,
            'page_name':       'sl_user_invoices',
        }
        return request.render('dsl_sl_core_portal.portal_user_invoices', values)


    # My Profile (GET)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/sl/profile'], type='http', auth='user', website=True)
    def sl_user_profile(self, **kwargs):
        if not self._is_user_partner():
            return request.redirect('/my')

        partner = self._get_partner()
        env = request.env
        student = env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if partner else False
        if student:
            self._resolve_student_gender(student)

        # Active Allocation info
        active_alloc = None
        if 'dsl.sl.allocation.request' in env and student:
            active_alloc = env['dsl.sl.allocation.request'].sudo().search([
                ('student_id', '=', student.id),
                ('state', '=', 'provost_approved')
            ], limit=1, order='id desc')

        # Department / Program
        department_name = ""
        if student:
            if hasattr(student, 'department_id') and student.department_id:
                department_name = student.department_id.name
            elif hasattr(student, 'semester_id') and student.semester_id:
                department_name = student.semester_id.name

        from odoo.tools.image import image_data_uri
        resolved_avatar_src = False
        if student and student.picture:
            resolved_avatar_src = image_data_uri(student.picture)
        elif partner and partner.image_1920:
            resolved_avatar_src = image_data_uri(partner.image_1920)
        elif request.env.user.image_1920:
            resolved_avatar_src = image_data_uri(request.env.user.image_1920)
        else:
            resolved_avatar_src = image_data_uri(request.env.user.avatar_128)

        # Generate QR code for Student Resident Digital Pass
        qr_code_data_uri = False
        try:
            import qrcode
            import io
            stu_id = (student.student_id_string or student.code) if student else str(partner.id if partner else 'RESIDENT')
            alloc_str = f"{active_alloc.sl_id.name} Rm {active_alloc.room_id.name}" if active_alloc else "DIU Hall"
            qr_text = f"DIU-RESIDENT-PASS|ID:{stu_id}|NAME:{partner.name if partner else ''}|ALLOC:{alloc_str}"
            qr = qrcode.QRCode(version=1, box_size=3, border=1)
            qr.add_data(qr_text)
            qr.make(fit=True)
            img = qr.make_image(fill_color='#071F3A', back_color='#FFFFFF')
            buf = io.BytesIO()
            img.save(buf, format='PNG')
            qr_code_data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode('utf-8')
        except Exception:
            qr_code_data_uri = False

        values = {
            'partner':             partner,
            'student':             student,
            'active_alloc':        active_alloc,
            'department_name':     department_name,
            'resolved_avatar_src': resolved_avatar_src,
            'qr_code_data_uri':    qr_code_data_uri,
            'page_name':           'sl_user_profile',
            'success':             kwargs.get('success', ''),
            'error':               kwargs.get('error', ''),
            'kwargs':              kwargs,
        }
        return request.render('dsl_sl_core_portal.portal_user_profile', values)

    # My Profile (POST — save)
    @http.route(['/my/sl/profile/save'], type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def sl_user_profile_save(self, **post):
        if not self._is_user_partner():
            return request.redirect('/my')

        partner = self._get_partner()
        name   = post.get('name', '').strip()
        phone  = post.get('phone', '').strip()
        mobile = post.get('mobile', '').strip()
        email  = post.get('email', '').strip()
        city   = post.get('city', '').strip()
        street = post.get('street', '').strip()

        if not name or not email:
            return request.redirect('/my/sl/profile?error=Name+and+email+are+required.')
        if not city:
            return request.redirect('/my/sl/profile?error=City+%2F+District+is+required.')

        try:
            partner_vals = {
                'name':   name,
                'phone':  phone,
                'mobile': mobile,
                'email':  email,
                'city':   city,
            }
            if 'street' in post:
                partner_vals['street'] = street

            # Handle Profile Photo Upload
            photo_file = request.httprequest.files.get('profile_photo')
            photo_b64 = False
            if photo_file and photo_file.filename:
                photo_data = photo_file.read()
                if photo_data:
                    photo_b64 = base64.b64encode(photo_data)
                    partner_vals['image_1920'] = photo_b64
                    if request.env.user.partner_id == partner:
                        request.env.user.sudo().write({'image_1920': photo_b64})

            partner.sudo().write(partner_vals)

            # Sync with dsl.student record if applicable
            student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1)
            if student:
                self._resolve_student_gender(student)
                student_vals = {
                    'phone':  phone,
                    'mobile': mobile,
                    'email':  email,
                }
                if photo_b64:
                    student_vals['picture'] = photo_b64
                # One-Time Gender Selection: only allow setting gender when it is currently blank
                if not student.gender and post.get('gender') in ('male', 'female'):
                    student_vals['gender'] = post.get('gender')
                if post.get('blood_group'):
                    student_vals['blood_group'] = post.get('blood_group')
                if 'street' in post:
                    student_vals['street'] = post.get('street', '').strip()
                if 'city' in post:
                    student_vals['city'] = post.get('city', '').strip()
                if 'medical_history' in post:
                    student_vals['medical_history'] = post.get('medical_history', '').strip()
                if 'urgent_medicine' in post:
                    student_vals['urgent_medicine'] = post.get('urgent_medicine', '').strip()
                if 'medical_allergies' in post:
                    student_vals['medical_allergies'] = post.get('medical_allergies', '').strip()
                if 'emergency_contact_name' in post:
                    student_vals['emergency_contact_name'] = post.get('emergency_contact_name', '').strip()
                if 'emergency_contact_phone' in post:
                    student_vals['emergency_contact_phone'] = post.get('emergency_contact_phone', '').strip()

                student.sudo().write(student_vals)

            # Sync user login/email
            if request.env.user.partner_id == partner and request.env.user.login != email:
                request.env.user.sudo().write({'login': email, 'email': email})

            return request.redirect('/my/sl/profile?success=1')
        except Exception as e:
            return request.redirect('/my/sl/profile?error=' + str(e)[:120])

    # ─────────────────────────────────────────────────────
    # Change Password (GET)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/sl/security'], type='http', auth='user', website=True)
    def sl_user_security(self, **kwargs):
        if not self._is_user_partner():
            return request.redirect('/my')

        partner = self._get_partner()
        values = {
            'partner':   partner,
            'page_name': 'sl_user_security',
            'success':   kwargs.get('success', ''),
            'error':     kwargs.get('error', ''),
        }
        return request.render('dsl_sl_core_portal.portal_user_security', values)

    # Change Password (POST — save)
    @http.route(['/my/sl/security/save'], type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def sl_user_security_save(self, **post):
        if not self._is_user_partner():
            return request.redirect('/my')

        old_pw  = post.get('old_password', '')
        new_pw  = post.get('new_password', '')
        conf_pw = post.get('confirm_password', '')

        if not old_pw:
            return request.redirect('/my/sl/security?error=Current+password+is+required.')
        if len(new_pw) < 6:
            return request.redirect('/my/sl/security?error=New+password+must+be+at+least+6+characters.')
        if new_pw != conf_pw:
            return request.redirect('/my/sl/security?error=Passwords+do+not+match.')

        try:
            db  = request.env.cr.dbname
            uid = request.env.user.id
            request.env['res.users'].sudo().check(db, uid, old_pw)
            request.env.user.sudo()._change_password(new_pw)
            return request.redirect('/my/sl/security?success=1')
        except Exception as e:
            err = str(e)
            if 'Wrong login/password' in err or 'Access Denied' in err:
                err = 'Current+password+is+incorrect.'
            return request.redirect('/my/sl/security?error=' + err[:120])

    # ─────────────────────────────────────────────────────
    # Tutorials & eLearning Hub
    # ─────────────────────────────────────────────────────
    @http.route(['/my/tutorials', '/my/sl/tutorials', '/tutorials'], type='http', auth='user', website=True)
    def sl_portal_tutorials(self, **kwargs):
        partner = self._get_partner()
        env = request.env
        student = env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if ('dsl.student' in env and partner) else False

        # Avatar resolution
        from odoo.tools.image import image_data_uri
        resolved_avatar_src = False
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = image_data_uri(student.picture)
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = image_data_uri(partner.image_1920)
        elif request.env.user.image_1920:
            resolved_avatar_src = image_data_uri(request.env.user.image_1920)
        elif request.env.user.avatar_128:
            resolved_avatar_src = image_data_uri(request.env.user.avatar_128)
        else:
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/avatar_128" if partner else "/web/static/img/placeholder.png"

        user_disp_name = (student and student.name) or (partner and partner.name) or request.env.user.name or "Resident"
        user_disp_id = (student and (student.student_id_string or student.code)) or (partner and partner.email) or "Student Resident"

        # Recent notices for notification bell in header
        recent_notices = []
        if 'dsl.sl.core.notice' in env:
            try:
                today = fields.Date.today()
                notices_rec = env['dsl.sl.core.notice'].sudo().search([
                    ('is_published', '=', True),
                    ('from_date', '<=', today),
                    ('to_date', '>=', today),
                ], order='from_date desc, id desc', limit=4)
                if not notices_rec:
                    notices_rec = env['dsl.sl.core.notice'].sudo().search([
                        ('is_published', '=', True),
                    ], order='id desc', limit=4)
                recent_notices = notices_rec
            except Exception:
                recent_notices = []

        # Check official Odoo website_slides (eLearning) integration
        has_slides = 'slide.channel' in env
        elearning_courses = []
        if has_slides:
            try:
                channel_model = env['slide.channel'].sudo()
                # Find published courses, or fallback to all courses
                courses = channel_model.search([('is_published', '=', True)], limit=12)
                if not courses:
                    courses = channel_model.search([], limit=12)

                for crs in courses:
                    is_member = False
                    completion = 0
                    try:
                        if partner and 'slide.channel.partner' in env:
                            cp = env['slide.channel.partner'].sudo().search([
                                ('channel_id', '=', crs.id),
                                ('partner_id', '=', partner.id)
                            ], limit=1)
                            if cp:
                                is_member = True
                                completion = int(cp.completion) if hasattr(cp, 'completion') else 0
                    except Exception:
                        pass

                    desc = ""
                    if getattr(crs, 'description_short', False):
                        desc = re.sub(r'<[^>]+>', ' ', str(crs.description_short)).strip()
                    elif getattr(crs, 'description', False):
                        desc = re.sub(r'<[^>]+>', ' ', str(crs.description)).strip()
                    if not desc:
                        desc = "Official orientation and training course for hall residents."
                    if len(desc) > 140:
                        desc = desc[:137] + "..."

                    url = getattr(crs, 'website_url', False) or f"/slides/{crs.id}"
                    has_image = bool(getattr(crs, 'image_1920', False) or getattr(crs, 'image_1024', False) or getattr(crs, 'image_512', False) or getattr(crs, 'image_128', False))
                    image_url = f"/web/image/slide.channel/{crs.id}/image_1024"

                    elearning_courses.append({
                        'id': crs.id,
                        'name': crs.name,
                        'description': desc,
                        'total_slides': getattr(crs, 'total_slides', 0) or (len(crs.slide_ids) if hasattr(crs, 'slide_ids') else 0),
                        'channel_url': url,
                        'image_url': image_url,
                        'has_image': has_image,
                        'is_member': is_member,
                        'completion': completion,
                    })
            except Exception:
                elearning_courses = []

        values = {
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'recent_notices':      recent_notices,
            'has_slides':          has_slides or bool(elearning_courses),
            'elearning_courses':   elearning_courses,
            'page_name':           'sl_user_tutorials',
        }
        return request.render('dsl_sl_core_portal.portal_user_tutorials', values)

    # ─────────────────────────────────────────────────────
    # Helpdesk Tickets List (/my/tickets, /my/ticket, /ticket/view)
    # ─────────────────────────────────────────────────────
    @http.route([
        '/my/tickets',
        '/my/tickets/page/<int:page>',
        '/my/ticket',
        '/my/ticket/page/<int:page>',
        '/ticket/view',
    ], type='http', auth='user', website=True)
    def portal_my_tickets(self, page=1, filter=None, filterby=None, search=None, **kw):
        partner = self._get_partner()
        active_filter = filter or filterby or kw.get('filter') or 'all'
        search_query = (search or kw.get('search') or '').strip()

        has_helpdesk = 'support.ticket' in request.env
        all_tickets = []
        categories = []
        teams = []

        if has_helpdesk:
            domain = ['|', '|', ('partner_id', '=', partner.id), ('user_id', '=', request.env.user.id), ('create_uid', '=', request.env.user.id)]
            all_tickets = request.env['support.ticket'].sudo().search(domain, order='date_create desc, id desc')
            if 'support.ticket.type' in request.env:
                categories = request.env['support.ticket.type'].sudo().search([])
            if 'support.team' in request.env:
                teams = request.env['support.team'].sudo().search([])

        def is_resolved(t):
            if getattr(t, 'is_ticket_closed', False):
                return True
            st = (t.stage_id.name or '').lower() if hasattr(t, 'stage_id') and t.stage_id else ''
            return st in ('resolved', 'closed', 'done', 'solution suggested')

        total_count = len(all_tickets)
        resolved_tickets = [t for t in all_tickets if is_resolved(t)]
        open_tickets = [t for t in all_tickets if not is_resolved(t)]
        resolved_count = len(resolved_tickets)
        open_count = len(open_tickets)

        def is_high_priority(t):
            p = str(getattr(t, 'priority', '1') or '1')
            return p in ('2', '3', '4', 'high')

        high_priority_count = len([t for t in all_tickets if is_high_priority(t)])

        if active_filter == 'open':
            tickets = open_tickets
        elif active_filter in ('resolved', 'closed'):
            tickets = resolved_tickets
        else:
            active_filter = 'all'
            tickets = all_tickets

        if search_query:
            q = search_query.lower()
            tickets = [t for t in tickets if (
                q in (t.name or '').lower()
                or (getattr(t, 'sequence', False) and q in t.sequence.lower())
                or q in (t.description or '').lower()
            )]

        student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if 'dsl.student' in request.env else False
        active_alloc = self._get_active_hall_alloc(student)
        has_hall_alloc = bool(active_alloc) if 'dsl.sl.allocation.request' in request.env else True
        user_disp_name = partner.name or request.env.user.name or 'Student'
        user_disp_id = (student.student_id_string or student.code) if student else ''
        resolved_avatar_src = ''
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = f"/web/image/dsl.student/{student.id}/picture"
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/image_1920"

        recent_notices = []
        if 'dsl.sl.notice' in request.env:
            try:
                notices = request.env['dsl.sl.notice'].sudo().search(
                    [('active', '=', True)], order='date desc, id desc', limit=5
                )
                for n in notices:
                    recent_notices.append({
                        'id': n.id,
                        'title': n.name,
                        'date': n.date.strftime('%d %b %Y') if n.date else '',
                        'summary': (n.description or '')[:90] + '...' if n.description and len(n.description) > 90 else (n.description or ''),
                    })
            except Exception:
                recent_notices = []

        ticket_rows = []
        for t in tickets:
            cat_name = ''
            try:
                if 'category_id' in t._fields and t.category_id:
                    cat_name = t.category_id.name or ''
            except Exception:
                pass
            if not cat_name:
                try:
                    if 'category' in t._fields and t.category:
                        cat_name = t.category[:1].name or ''
                except Exception:
                    pass

            team_name = ''
            try:
                if 'team_id' in t._fields and t.team_id:
                    team_name = t.team_id.name or ''
            except Exception:
                pass
            if not team_name:
                try:
                    if 'support_team_id' in t._fields and t.support_team_id:
                        team_name = t.support_team_id[:1].name or ''
                except Exception:
                    pass
            if not team_name:
                try:
                    if 'category_id' in t._fields and t.category_id and 'support_team_ids' in t.category_id._fields and t.category_id.support_team_ids:
                        team_name = t.category_id.support_team_ids[:1].name or ''
                except Exception:
                    pass

            date_str = ''
            time_str = ''
            dt = t.create_date or t.date_create
            if dt:
                try:
                    date_str = dt.strftime('%d %b %Y')
                except Exception:
                    date_str = str(dt)[:10]
            if t.create_date:
                try:
                    time_str = t.create_date.strftime('%I:%M %p')
                except Exception:
                    time_str = ''

            st_name = 'New'
            if getattr(t, 'is_ticket_closed', False):
                st_name = 'Closed'
            elif hasattr(t, 'stage_id') and t.stage_id and t.stage_id.name:
                st_name = t.stage_id.name

            ticket_rows.append({
                'id': t.id,
                'ref': t.sequence or t.name or f"#{t.id}",
                'name': t.name or 'Support Ticket',
                'category_name': cat_name,
                'team_name': team_name,
                'priority': str(getattr(t, 'priority', '1') or '1'),
                'date_str': date_str,
                'time_str': time_str,
                'stage_name': st_name,
                'is_closed': getattr(t, 'is_ticket_closed', False),
            })

        values = {
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'recent_notices':      recent_notices,
            'tickets':             tickets,
            'ticket_rows':         ticket_rows,
            'categories':          categories,
            'teams':               teams,
            'total_count':         total_count,
            'open_count':          open_count,
            'resolved_count':      resolved_count,
            'high_priority_count': high_priority_count,
            'active_filter':       active_filter,
            'search':              search_query,
            'page_name':           'ticket',
            'has_helpdesk':        has_helpdesk,
            'has_hall_alloc':      has_hall_alloc,
            'error_message':       kw.get('error', ''),
            'success_message':     kw.get('success') == '1',
            'ticket_ref':          kw.get('ticket_ref', ''),
        }
        return request.render('dsl_sl_core_portal.portal_user_tickets', values)

    # ─────────────────────────────────────────────────────
    # Helpdesk Ticket Detail (/my/tickets/<id>, /my/ticket/<id>, /ticket/view/detail/<id>)
    # ─────────────────────────────────────────────────────
    @http.route([
        '/my/tickets/<int:ticket_id>',
        '/my/ticket/<int:ticket_id>',
        '/my/tickets/<int:id>',
        '/my/ticket/<int:id>',
        '/ticket/view/detail/<int:ticket_id>',
        '/ticket/view/detail/<int:id>',
    ], type='http', auth='user', website=True)
    def portal_my_ticket_detail(self, ticket_id=None, id=None, **kw):
        partner = self._get_partner()
        tid = ticket_id or id or kw.get('ticket_id') or kw.get('id')
        if not tid or 'support.ticket' not in request.env:
            return request.redirect('/my/tickets')

        ticket = request.env['support.ticket'].sudo().browse(int(tid))
        if not ticket.exists():
            return request.redirect('/my/tickets')

        # Ownership / Access check
        is_owner = (
            ticket.partner_id.id == partner.id
            or ticket.user_id.id == request.env.user.id
            or ticket.create_uid.id == request.env.user.id
            or request.env.user.has_group('base.group_system')
        )
        if not is_owner:
            return request.redirect('/my/tickets')

        student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if 'dsl.student' in request.env else False
        active_alloc = self._get_active_hall_alloc(student)
        has_hall_alloc = bool(active_alloc) if 'dsl.sl.allocation.request' in request.env else True
        user_disp_name = partner.name or request.env.user.name or 'Student'
        user_disp_id = (student.student_id_string or student.code) if student else ''
        resolved_avatar_src = ''
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = f"/web/image/dsl.student/{student.id}/picture"
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/image_1920"

        recent_notices = []
        if 'dsl.sl.notice' in request.env:
            try:
                notices = request.env['dsl.sl.notice'].sudo().search(
                    [('active', '=', True)], order='date desc, id desc', limit=5
                )
                for n in notices:
                    recent_notices.append({
                        'id': n.id,
                        'title': n.name,
                        'date': n.date.strftime('%d %b %Y') if n.date else '',
                        'summary': (n.description or '')[:90] + '...' if n.description and len(n.description) > 90 else (n.description or ''),
                    })
            except Exception:
                recent_notices = []

        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'support.ticket'),
            ('res_id', '=', ticket.id)
        ])
        if not attachments and 'support_ticket_id' in request.env['ir.attachment']._fields:
            attachments = request.env['ir.attachment'].sudo().search([
                ('support_ticket_id', '=', ticket.id)
            ])

        cat_name = ''
        try:
            if 'category_id' in ticket._fields and ticket.category_id:
                cat_name = ticket.category_id.name or ''
        except Exception:
            pass
        if not cat_name:
            try:
                if 'category' in ticket._fields and ticket.category:
                    cat_name = ticket.category[:1].name or ''
            except Exception:
                pass

        team_name = ''
        try:
            if 'team_id' in ticket._fields and ticket.team_id:
                team_name = ticket.team_id.name or ''
        except Exception:
            pass
        if not team_name:
            try:
                if 'support_team_id' in ticket._fields and ticket.support_team_id:
                    team_name = ticket.support_team_id[:1].name or ''
            except Exception:
                pass
        if not team_name:
            try:
                if 'category_id' in ticket._fields and ticket.category_id and 'support_team_ids' in ticket.category_id._fields and ticket.category_id.support_team_ids:
                    team_name = ticket.category_id.support_team_ids[:1].name or ''
            except Exception:
                pass

        room_display = ''
        try:
            if 'room_no' in ticket._fields and ticket.room_no:
                room_display = str(ticket.room_no)
                if 'seat_no' in ticket._fields and ticket.seat_no:
                    room_display += f" ({ticket.seat_no})"
        except Exception:
            room_display = ''

        date_str = ''
        dt = ticket.create_date or ticket.date_create
        if dt:
            try:
                date_str = dt.strftime('%d %b %Y')
            except Exception:
                date_str = str(dt)[:10]

        st_name = 'New'
        if getattr(ticket, 'is_ticket_closed', False):
            st_name = 'Closed'
        elif hasattr(ticket, 'stage_id') and ticket.stage_id and ticket.stage_id.name:
            st_name = ticket.stage_id.name

        values = {
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'recent_notices':      recent_notices,
            'ticket':              ticket,
            'details':             ticket,
            'ticket_data_list':    ticket,
            'ticket_ref':          getattr(ticket, 'sequence', False) or ticket.name or f"#{ticket.id}",
            'attachments':         attachments,
            'category_name':       cat_name,
            'team_name':           team_name,
            'room_display':        room_display,
            'date_str':            date_str,
            'stage_name':          st_name,
            'page_name':           'ticket',
        }
        return request.render('dsl_sl_core_portal.portal_user_ticket_detail', values)

    # ─────────────────────────────────────────────────────
    # New Helpdesk Ticket Form Page (/my/ticket/new, /my/tickets/new, /support_ticket)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/ticket/new', '/my/tickets/new', '/support_ticket'], type='http', auth='user', website=True)
    def portal_ticket_new(self, **kw):
        partner = self._get_partner()
        student = request.env['dsl.student'].sudo().search([('partner_id', '=', partner.id)], limit=1) if 'dsl.student' in request.env else False
        active_alloc = self._get_active_hall_alloc(student)
        if 'dsl.sl.allocation.request' in request.env and not active_alloc:
            return request.redirect('/my/tickets?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+support+ticket.')

        user_disp_name = partner.name or request.env.user.name or 'Student'
        user_disp_id = (student.student_id_string or student.code) if student else ''
        resolved_avatar_src = ''
        if student and getattr(student, 'picture', False):
            resolved_avatar_src = f"/web/image/dsl.student/{student.id}/picture"
        elif partner and getattr(partner, 'image_1920', False):
            resolved_avatar_src = f"/web/image/res.partner/{partner.id}/image_1920"

        # Active Hall Allocation info (for student context)
        room_info = {'has_room': False}
        if active_alloc:
            room_info = {
                'has_room': True,
                'hall_name': active_alloc.sl_id.name if active_alloc.sl_id else '',
                'floor_name': active_alloc.level_id.name if active_alloc.level_id else '',
                'room_name': active_alloc.room_id.name if active_alloc.room_id else '',
                'seat_name': active_alloc.seat_id.name if hasattr(active_alloc, 'seat_id') and active_alloc.seat_id else '',
            }

        categories = []
        teams = []
        if 'support.ticket.type' in request.env:
            categories = request.env['support.ticket.type'].sudo().search([])
        if 'support.team' in request.env:
            teams = request.env['support.team'].sudo().search([])

        recent_notices = []
        if 'dsl.sl.notice' in request.env:
            try:
                notices = request.env['dsl.sl.notice'].sudo().search(
                    [('active', '=', True)], order='date desc, id desc', limit=5
                )
                for n in notices:
                    recent_notices.append({
                        'id': n.id,
                        'title': n.name,
                        'date': n.date.strftime('%d %b %Y') if n.date else '',
                        'summary': (n.description or '')[:90] + '...' if n.description and len(n.description) > 90 else (n.description or ''),
                    })
            except Exception:
                recent_notices = []

        values = {
            'partner':             partner,
            'student':             student,
            'user_disp_name':      user_disp_name,
            'user_disp_id':        user_disp_id,
            'resolved_avatar_src': resolved_avatar_src,
            'room_info':           room_info,
            'recent_notices':      recent_notices,
            'categories':          categories,
            'teams':               teams,
            'error_message':       kw.get('error', ''),
            'page_name':           'ticket_new',
        }
        return request.render('dsl_sl_core_portal.portal_user_ticket_new', values)

    # ─────────────────────────────────────────────────────
    # Submit Helpdesk Ticket (/my/ticket/create)
    # ─────────────────────────────────────────────────────
    @http.route(['/my/ticket/create'], type='http', auth='user', website=True, methods=['POST'])
    def portal_ticket_create(self, **post):
        partner = self._get_partner()
        subject = (post.get('subject') or post.get('name') or '').strip()
        description = (post.get('description') or '').strip()
        category_val = post.get('category_id') or post.get('category') or post.get('ticket_id')
        category_id = int(category_val) if category_val and str(category_val).isdigit() else False
        team_val = post.get('team_id') or post.get('support_team_id')
        team_id = int(team_val) if team_val and str(team_val).isdigit() else False
        priority = post.get('priority', '1')
        phone = post.get('phone') or partner.phone or partner.mobile or ''

        if not subject or not description:
            return request.redirect('/my/ticket/new?error=Please+provide+both+subject+and+description.')

        # Normalize priority for support.ticket ('0': Low, '1': Normal, '2': High)
        if priority in ('3', '4'):
            priority = '2'
        elif priority not in ('0', '1', '2'):
            priority = '1'

        student = False
        if 'dsl.student' in request.env:
            student = request.env['dsl.student'].sudo().search([
                '|', ('partner_id', '=', partner.id), ('user_id', '=', request.env.user.id)
            ], limit=1)

        active_alloc = self._get_active_hall_alloc(student)
        if 'dsl.sl.allocation.request' in request.env and not active_alloc:
            return request.redirect('/my/tickets?error=Access+Denied:+You+must+have+an+active+Provost-Approved+hall+allocation+to+submit+a+support+ticket.')

        room_info = {}
        if active_alloc:
            room_info = {
                'room_name': active_alloc.room_id.name if active_alloc.room_id else '',
                'seat_name': active_alloc.seat_id.name if hasattr(active_alloc, 'seat_id') and active_alloc.seat_id else '',
            }

        student_id_val = post.get('student_id') or (student.student_id_string if student and hasattr(student, 'student_id_string') else (student.code if student else ''))
        room_no_val = post.get('room_no') or room_info.get('room_name', '')
        seat_no_val = post.get('seat_no') or room_info.get('seat_name', '')

        ticket_ref = ''
        if 'support.ticket' in request.env:
            ticket_model = request.env['support.ticket']
            vals = {
                'name': subject,
                'description': description,
                'email_from': partner.email or '',
                'phone': phone,
                'priority': priority,
                'partner_id': partner.id,
                'date_create': fields.Date.today(),
            }

            if 'support.stage' in request.env:
                lowest_stage = request.env['support.stage'].sudo().search([], order='sequence asc, id asc', limit=1)
                if lowest_stage:
                    vals['stage_id'] = lowest_stage.id

            if category_id:
                if 'category_id' in ticket_model._fields:
                    vals['category_id'] = category_id
                if 'category' in ticket_model._fields:
                    vals['category'] = [(6, 0, [category_id])]

            if not team_id and category_id and 'support.team' in request.env:
                if 'support_ticket_type_ids' in request.env['support.team']._fields:
                    matched_team = request.env['support.team'].sudo().search([('support_ticket_type_ids', '=', category_id)], limit=1)
                    if matched_team:
                        team_id = matched_team.id
                if not team_id and 'support.ticket.type' in request.env:
                    cat_obj = request.env['support.ticket.type'].sudo().browse(category_id)
                    if cat_obj.exists() and 'support_team_ids' in cat_obj._fields and cat_obj.support_team_ids:
                        team_id = cat_obj.support_team_ids[:1].id
                if not team_id:
                    first_team = request.env['support.team'].sudo().search([], limit=1)
                    if first_team:
                        team_id = first_team.id

            if team_id:
                if 'team_id' in ticket_model._fields:
                    vals['team_id'] = team_id
                if 'support_team_id' in ticket_model._fields:
                    try:
                        f_type = ticket_model._fields['support_team_id'].type
                        if f_type in ('one2many', 'many2many'):
                            vals['support_team_id'] = [(6, 0, [team_id])]
                        elif f_type == 'many2one':
                            vals['support_team_id'] = team_id
                    except Exception as e:
                        _logger.warning("Could not set support_team_id in vals: %s", e)

                support_team_obj = request.env['support.team'].sudo().browse(team_id)
                if support_team_obj.exists():
                    if 'user_id' in ticket_model._fields and support_team_obj.user_id:
                        vals['user_id'] = support_team_obj.user_id.id
                    if 'team_leader_id' in ticket_model._fields and support_team_obj.team_leader:
                        vals['team_leader_id'] = support_team_obj.team_leader.id

            if student_id_val and 'student_id' in ticket_model._fields:
                vals['student_id'] = str(student_id_val)
            if room_no_val and 'room_no' in ticket_model._fields:
                vals['room_no'] = str(room_no_val)
            if seat_no_val and 'seat_no' in ticket_model._fields:
                vals['seat_no'] = str(seat_no_val)

            ticket = ticket_model.sudo().create(vals)

            # Ensure category and team are confirmed in backend model records
            write_vals = {}
            if category_id:
                if 'category_id' in ticket_model._fields and not ticket.category_id:
                    write_vals['category_id'] = category_id
                if 'category' in ticket_model._fields and not ticket.category:
                    write_vals['category'] = [(6, 0, [category_id])]
            if team_id:
                if 'team_id' in ticket_model._fields and not ticket.team_id:
                    write_vals['team_id'] = team_id
                if 'support_team_id' in ticket_model._fields and not ticket.support_team_id:
                    try:
                        f_type = ticket_model._fields['support_team_id'].type
                        if f_type in ('one2many', 'many2many'):
                            write_vals['support_team_id'] = [(6, 0, [team_id])]
                        elif f_type == 'many2one':
                            write_vals['support_team_id'] = team_id
                    except Exception:
                        pass
            if write_vals:
                try:
                    ticket.sudo().write(write_vals)
                except Exception as e:
                    _logger.warning("Could not sync write_vals to ticket #%s: %s", ticket.id, e)

            ticket_ref = ticket.sequence or ticket.name or f"#{ticket.id}"

            # Attachments
            attachments = request.httprequest.files.getlist('attachment') or request.httprequest.files.getlist('ticket_attachment')
            if not attachments:
                single = request.httprequest.files.get('attachment') or request.httprequest.files.get('ticket_attachment') or request.httprequest.files.get('upload')
                if single:
                    attachments = [single]

            for att in attachments:
                if att and getattr(att, 'filename', None):
                    try:
                        file_content = att.read()
                        if file_content:
                            att_vals = {
                                'name': att.filename,
                                'res_model': 'support.ticket',
                                'res_id': ticket.id,
                                'type': 'binary',
                                'datas': base64.b64encode(file_content).decode('utf-8'),
                                'public': True,
                            }
                            if 'support_ticket_id' in request.env['ir.attachment']._fields:
                                att_vals['support_ticket_id'] = ticket.id
                            request.env['ir.attachment'].sudo().create(att_vals)
                    except Exception as e:
                        _logger.warning("Could not attach uploaded file to ticket #%s: %s", ticket.id, e)

            # Post submission message to chatter
            try:
                ticket.sudo().message_post(
                    body=f"Support ticket {ticket_ref} submitted via Student Resident Portal.",
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=partner.id,
                )
            except Exception:
                pass

            # Email notification if template exists
            template = request.env.ref('bi_website_support_ticket.email_template_support_ticket', raise_if_not_found=False)
            if template:
                try:
                    template.sudo().send_mail(ticket.id, force_send=False)
                except Exception as e:
                    _logger.warning("Failed to send support ticket email: %s", e)
        else:
            ticket_ref = 'TIC-NEW'

        return request.redirect(f'/my/tickets?success=1&ticket_ref={ticket_ref}')


