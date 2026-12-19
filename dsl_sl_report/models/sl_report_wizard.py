# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlReportWizard(models.TransientModel):
    _name = 'dsl.sl.report.wizard'
    _description = 'Smart Living Report Wizard'

    report_type = fields.Selection([
        ('availability', 'Smart Living Availability Report'),
        ('payment', 'Smart Living Payment Summary'),
        ('collection', 'Smart Living Collection Report'),
    ], string='Report Type', required=True, default='availability')

    from_date = fields.Date(string='From Date', required=True, default=fields.Date.context_today)
    to_date = fields.Date(string='To Date', required=True, default=fields.Date.context_today)

    student_ids = fields.Many2many('dsl.student', string='Students')
    sl_ids = fields.Many2many('dsl.sl', string='Smart Livings')
    level_ids = fields.Many2many('dsl.level', string='Levels')
    room_ids = fields.Many2many('dsl.room', string='Rooms')

    booking_type = fields.Selection([
        ('all', 'All'),
        ('normal', 'Normal'),
        ('special', 'Special'),
        ('guest', 'Guest'),
        ('foreign', 'Foreign'),
        ('re_admission', 'Re-admission'),
    ], string='Booking Type', default='all')

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for rec in self:
            if rec.from_date and rec.to_date and rec.to_date < rec.from_date:
                raise UserError("'To Date' cannot be before 'From Date'.")

    # ─────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────
    def _build_alloc_domain(self):
        """Base allocation domain from Smart Living/Level/Room/Student/BookingType filters."""
        domain = []
        if self.student_ids:
            domain.append(('student_id', 'in', self.student_ids.ids))
        if self.sl_ids:
            domain.append(('sl_id', 'in', self.sl_ids.ids))
        if self.level_ids:
            domain.append(('level_id', 'in', self.level_ids.ids))
        if self.room_ids:
            domain.append(('room_id', 'in', self.room_ids.ids))
        if self.booking_type and self.booking_type != 'all':
            domain.append(('booking_type', '=', self.booking_type))
        return domain

    def _get_payments_in_range(self, allocations):
        """
        Return account.payment records whose date is within [from_date, to_date]
        and are reconciled with invoices linked to the given allocations (or their renewals).
        Returns list of (payment, student) tuples.
        """
        from_date = self.from_date
        to_date = self.to_date

        # Collect all invoice moves for these allocations + renewals
        renew_ids = allocations.mapped('renew_ids').ids
        invoice_domain = [
            ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'),
            '|',
            ('sl_allocation_id', 'in', allocations.ids),
            ('sl_allocation_renew_id', 'in', renew_ids),
        ]
        invoices = self.env['account.move'].search(invoice_domain)

        seen_payment_ids = set()
        result = []

        for move in invoices:
            # Determine linked student
            if move.sl_allocation_id:
                student = move.sl_allocation_id.student_id
                alloc = move.sl_allocation_id
            elif move.sl_allocation_renew_id:
                student = move.sl_allocation_renew_id.allocation_id.student_id
                alloc = move.sl_allocation_renew_id.allocation_id
            else:
                continue

            if hasattr(move, '_get_reconciled_payments'):
                payments = move._get_reconciled_payments()
                for p in payments:
                    if p.id in seen_payment_ids:
                        continue
                    # Filter by payment date
                    if from_date and p.date < from_date:
                        continue
                    if to_date and p.date > to_date:
                        continue
                    seen_payment_ids.add(p.id)
                    result.append((p, student, alloc))

        return result

    # ─────────────────────────────────────────────────────────────
    # Availability
    # ─────────────────────────────────────────────────────────────
    def _compute_availability(self):
        from_date = self.from_date
        to_date = self.to_date

        room_domain = [('active', '=', True)]
        if self.sl_ids:
            room_domain.append(('sl_id', 'in', self.sl_ids.ids))
        if self.level_ids:
            room_domain.append(('level_id', 'in', self.level_ids.ids))
        if self.room_ids:
            room_domain.append(('id', 'in', self.room_ids.ids))

        rooms = self.env['dsl.room'].search(room_domain, order='sl_id, level_id, name')

        report_docs = []
        total_capacity = total_allocated = total_available = 0

        for r in rooms:
            alloc_domain = [
                ('room_id', '=', r.id),
                ('state', 'in', ['submitted', 'sl_recommended', 'accounts_recommended', 'provost_approved']),
            ]
            if from_date and to_date:
                alloc_domain += [
                    '|',
                    '&', ('start_date', '=', False), ('end_date', '=', False),
                    '&',
                    '|', ('end_date', '=', False), ('end_date', '>=', from_date),
                    '|', ('start_date', '=', False), ('start_date', '<=', to_date),
                ]
            elif from_date:
                alloc_domain += ['|', ('end_date', '=', False), ('end_date', '>=', from_date)]
            elif to_date:
                alloc_domain += ['|', ('start_date', '=', False), ('start_date', '<=', to_date)]

            allocations = self.env['dsl.sl.allocation.request'].search(alloc_domain)
            unique_students = set(allocations.mapped('student_id.id'))
            allocated_count = len(unique_students)
            capacity = r.capacity or 0
            available = max(capacity - allocated_count, 0)

            total_capacity += capacity
            total_allocated += allocated_count
            total_available += available

            report_docs.append({
                'sl_name': r.sl_id.name or '',
                'level_room': '{} / {}'.format(r.level_id.name or '', r.name or ''),
                'capacity': capacity,
                'allocated': allocated_count,
                'available': available,
            })

        return report_docs, {'capacity': total_capacity, 'allocated': total_allocated, 'available': total_available}

    # ─────────────────────────────────────────────────────────────
    # Payment Summary — date filtered by account.payment.date
    # ─────────────────────────────────────────────────────────────
    def _compute_payment_summary(self):
        alloc_domain = self._build_alloc_domain()
        allocations = self.env['dsl.sl.allocation.request'].search(alloc_domain)

        # Find which allocations have at least one payment in date range
        payment_tuples = self._get_payments_in_range(allocations)

        # Group totals by allocation
        alloc_paid = {}   # alloc.id -> total paid in range
        alloc_map = {}    # alloc.id -> alloc record

        for p, student, alloc in payment_tuples:
            alloc_paid[alloc.id] = alloc_paid.get(alloc.id, 0.0) + p.amount
            alloc_map[alloc.id] = alloc

        report_docs = []
        total_payable = total_paid = total_due = 0.0

        for alloc_id, alloc in alloc_map.items():
            paid_in_range = alloc_paid[alloc_id]
            payable = alloc.total_payable
            due = alloc.total_due

            total_payable += payable
            total_paid += paid_in_range
            total_due += due

            report_docs.append({
                'student_name': alloc.student_id.name or '',
                'student_id': alloc.student_id_string or '',
                'reg_no': alloc.student_registration_no or '',
                'payable': payable,
                'paid': paid_in_range,
                'due': due,
            })

        # Sort by student name
        report_docs.sort(key=lambda x: x['student_name'])

        return report_docs, {'payable': total_payable, 'paid': total_paid, 'due': total_due}

    # ─────────────────────────────────────────────────────────────
    # Collection — directly from account.payment.date
    # ─────────────────────────────────────────────────────────────
    def _compute_collection(self):
        alloc_domain = self._build_alloc_domain()
        allocations = self.env['dsl.sl.allocation.request'].search(alloc_domain)

        payment_tuples = self._get_payments_in_range(allocations)

        report_docs = []
        total_amount = 0.0

        for p, student, alloc in payment_tuples:
            amount = p.amount
            total_amount += amount
            report_docs.append({
                'student_name': student.name if student else '',
                'student_id': student.student_id_string if student else '',
                'reg_no': student.student_registration_no if student else '',
                'payment_medium': p.journal_id.name or '',
                'amount': amount,
                'date': p.date,
            })

        # Sort by payment date
        report_docs.sort(key=lambda x: x['date'] or fields.Date.today())

        return report_docs, {'amount': total_amount}

    # ─────────────────────────────────────────────────────────────
    # Main action
    # ─────────────────────────────────────────────────────────────
    def action_print_report(self):
        self.ensure_one()

        report_type = self.report_type

        if report_type == 'availability':
            report_docs, totals = self._compute_availability()
        elif report_type == 'payment':
            report_docs, totals = self._compute_payment_summary()
        elif report_type == 'collection':
            report_docs, totals = self._compute_collection()
        else:
            report_docs, totals = [], {}

        filter_summary = {
            'from_date': fields.Date.to_string(self.from_date) if self.from_date else 'All',
            'to_date': fields.Date.to_string(self.to_date) if self.to_date else 'All',
            'Smart Livings': ', '.join(self.sl_ids.mapped('name')) if self.sl_ids else 'All',
            'levels': ', '.join(self.level_ids.mapped('name')) if self.level_ids else 'All',
            'rooms': ', '.join(self.room_ids.mapped('name')) if self.room_ids else 'All',
            'students': ', '.join(self.student_ids.mapped('name')) if self.student_ids else 'All',
            'booking_type': dict(self._fields['booking_type'].selection).get(self.booking_type, 'All'),
        }

        data = {
            'report_type': report_type,
            'report_docs': report_docs,
            'totals': totals,
            'filters': filter_summary,
        }

        return self.env.ref('dsl_sl_report.action_report_sl_management').report_action(self, data=data)

    # ─────────────────────────────────────────────────────────────
    # Excel Download
    # ─────────────────────────────────────────────────────────────
    def action_download_excel(self):
        self.ensure_one()
        import io
        import base64
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, numbers
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise UserError("openpyxl library is required for Excel export. Please install it.")

        report_type = self.report_type

        if report_type == 'availability':
            report_docs, totals = self._compute_availability()
        elif report_type == 'payment':
            report_docs, totals = self._compute_payment_summary()
        elif report_type == 'collection':
            report_docs, totals = self._compute_collection()
        else:
            report_docs, totals = [], {}

        filter_summary = {
            'from_date': fields.Date.to_string(self.from_date) if self.from_date else 'All',
            'to_date': fields.Date.to_string(self.to_date) if self.to_date else 'All',
            'Smart Livings': ', '.join(self.sl_ids.mapped('name')) if self.sl_ids else 'All',
            'levels': ', '.join(self.level_ids.mapped('name')) if self.level_ids else 'All',
            'rooms': ', '.join(self.room_ids.mapped('name')) if self.room_ids else 'All',
            'students': ', '.join(self.student_ids.mapped('name')) if self.student_ids else 'All',
            'booking_type': dict(self._fields['booking_type'].selection).get(self.booking_type, 'All'),
        }

        # ── Styles ──
        HEADER_BG = '1F5C99'
        TOTAL_BG  = 'E8F0FE'
        FILTER_BG = 'F0F4FF'
        HDR_FONT  = Font(name='Calibri', bold=True, color='FFFFFF', size=11)
        TTL_FONT  = Font(name='Calibri', bold=True, color='1F5C99', size=11)
        FLT_FONT  = Font(name='Calibri', bold=True, color='1F5C99', size=10)
        BODY_FONT = Font(name='Calibri', size=10)
        CELL_ALIGN_CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True)
        CELL_ALIGN_LEFT   = Alignment(horizontal='left',   vertical='center', wrap_text=True)
        CELL_ALIGN_RIGHT  = Alignment(horizontal='right',  vertical='center', wrap_text=True)
        thin = Side(style='thin', color='CCCCCC')
        BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

        def set_header(cell, value):
            cell.value = value
            cell.font = HDR_FONT
            cell.fill = PatternFill('solid', fgColor=HEADER_BG)
            cell.alignment = CELL_ALIGN_CENTER
            cell.border = BORDER

        def set_body(cell, value, align='left', bold=False, color=None):
            cell.value = value
            cell.font = Font(name='Calibri', size=10, bold=bold, color=color or '000000')
            cell.alignment = CELL_ALIGN_LEFT if align == 'left' else (CELL_ALIGN_RIGHT if align == 'right' else CELL_ALIGN_CENTER)
            cell.border = BORDER

        def set_total(cell, value, align='right', color='1F5C99'):
            cell.value = value
            cell.font = Font(name='Calibri', bold=True, size=11, color=color)
            cell.fill = PatternFill('solid', fgColor=TOTAL_BG)
            cell.alignment = CELL_ALIGN_RIGHT if align == 'right' else CELL_ALIGN_CENTER
            cell.border = BORDER

        wb = Workbook()
        ws = wb.active

        # ── Report-specific sheet setup ──
        if report_type == 'availability':
            ws.title = 'Smart Living Availability'
            title = 'Smart Living Availability Report'

            # Filter rows
            ws.merge_cells('A1:F1')
            tc = ws['A1']
            tc.value = title
            tc.font = Font(name='Calibri', bold=True, size=14, color='1F5C99')
            tc.alignment = CELL_ALIGN_CENTER
            tc.fill = PatternFill('solid', fgColor=FILTER_BG)

            ws.merge_cells('A2:C2')
            ws['A2'].value = 'Date Range: {} → {}'.format(filter_summary['from_date'], filter_summary['to_date'])
            ws['A2'].font = FLT_FONT
            ws.merge_cells('D2:F2')
            ws['D2'].value = 'Smart Livings: {}'.format(filter_summary['Smart Livings'])
            ws['D2'].font = FLT_FONT

            ws.merge_cells('A3:C3')
            ws['A3'].value = 'Levels: {}'.format(filter_summary['levels'])
            ws['A3'].font = FLT_FONT
            ws.merge_cells('D3:F3')
            ws['D3'].value = 'Rooms: {}'.format(filter_summary['rooms'])
            ws['D3'].font = FLT_FONT

            # Header row
            headers = ['SL', 'Smart Living', 'Level / Room', 'Capacity', 'Allocated', 'Available']
            col_widths = [6, 28, 28, 12, 12, 12]
            for i, h in enumerate(headers, 1):
                set_header(ws.cell(row=4, column=i), h)
                ws.column_dimensions[get_column_letter(i)].width = col_widths[i - 1]

            # Data rows
            for idx, row in enumerate(report_docs, 1):
                r = 4 + idx
                set_body(ws.cell(row=r, column=1), idx, 'center')
                set_body(ws.cell(row=r, column=2), row.get('sl_name', ''))
                set_body(ws.cell(row=r, column=3), row.get('level_room', ''))
                set_body(ws.cell(row=r, column=4), row.get('capacity', 0), 'center')
                set_body(ws.cell(row=r, column=5), row.get('allocated', 0), 'center', color='E6A817')
                set_body(ws.cell(row=r, column=6), row.get('available', 0), 'center', color='28A745')

            # Total row
            tr = 4 + len(report_docs) + 1
            ws.merge_cells('A{}:C{}'.format(tr, tr))
            set_total(ws.cell(row=tr, column=1), 'Total:', 'right')
            set_total(ws.cell(row=tr, column=4), totals.get('capacity', 0), 'center')
            set_total(ws.cell(row=tr, column=5), totals.get('allocated', 0), 'center')
            set_total(ws.cell(row=tr, column=6), totals.get('available', 0), 'center')
            ws.row_dimensions[tr].height = 20
            filename = 'sl_availability_report.xlsx'

        elif report_type == 'payment':
            ws.title = 'Smart Living Payment Summary'
            title = 'Smart Living Payment Summary'

            ws.merge_cells('A1:G1')
            ws['A1'].value = title
            ws['A1'].font = Font(name='Calibri', bold=True, size=14, color='1F5C99')
            ws['A1'].alignment = CELL_ALIGN_CENTER
            ws['A1'].fill = PatternFill('solid', fgColor=FILTER_BG)

            ws.merge_cells('A2:D2')
            ws['A2'].value = 'Date Range: {} → {}'.format(filter_summary['from_date'], filter_summary['to_date'])
            ws['A2'].font = FLT_FONT
            ws.merge_cells('E2:G2')
            ws['E2'].value = 'Students: {}'.format(filter_summary['students'])
            ws['E2'].font = FLT_FONT

            ws.merge_cells('A3:D3')
            ws['A3'].value = 'Smart Livings: {}  |  Levels: {}'.format(filter_summary['Smart Livings'], filter_summary['levels'])
            ws['A3'].font = FLT_FONT
            ws.merge_cells('E3:G3')
            ws['E3'].value = 'Rooms: {}  |  Booking Type: {}'.format(filter_summary['rooms'], filter_summary['booking_type'])
            ws['E3'].font = FLT_FONT

            headers = ['SL', 'Student', 'Student ID', 'Reg No', 'Payable (৳)', 'Paid (৳)', 'Due (৳)']
            col_widths = [6, 30, 16, 16, 16, 16, 16]
            for i, h in enumerate(headers, 1):
                set_header(ws.cell(row=4, column=i), h)
                ws.column_dimensions[get_column_letter(i)].width = col_widths[i - 1]

            for idx, row in enumerate(report_docs, 1):
                r = 4 + idx
                set_body(ws.cell(row=r, column=1), idx, 'center')
                set_body(ws.cell(row=r, column=2), row.get('student_name', ''))
                set_body(ws.cell(row=r, column=3), row.get('student_id', ''), 'center')
                set_body(ws.cell(row=r, column=4), row.get('reg_no', ''), 'center')
                set_body(ws.cell(row=r, column=5), row.get('payable', 0.0), 'right')
                set_body(ws.cell(row=r, column=6), row.get('paid', 0.0), 'right', color='28A745')
                set_body(ws.cell(row=r, column=7), row.get('due', 0.0), 'right', color='C00000')
                ws.cell(row=r, column=5).number_format = '#,##0.00'
                ws.cell(row=r, column=6).number_format = '#,##0.00'
                ws.cell(row=r, column=7).number_format = '#,##0.00'

            tr = 4 + len(report_docs) + 1
            ws.merge_cells('A{}:D{}'.format(tr, tr))
            set_total(ws.cell(row=tr, column=1), 'Total:', 'right')
            set_total(ws.cell(row=tr, column=5), totals.get('payable', 0.0))
            set_total(ws.cell(row=tr, column=6), totals.get('paid', 0.0), color='28A745')
            set_total(ws.cell(row=tr, column=7), totals.get('due', 0.0), color='C00000')
            for c in [5, 6, 7]:
                ws.cell(row=tr, column=c).number_format = '#,##0.00'
            filename = 'sl_payment_summary.xlsx'

        elif report_type == 'collection':
            ws.title = 'Smart Living Collection'
            title = 'Smart Living Collection Report'

            ws.merge_cells('A1:F1')
            ws['A1'].value = title
            ws['A1'].font = Font(name='Calibri', bold=True, size=14, color='1F5C99')
            ws['A1'].alignment = CELL_ALIGN_CENTER
            ws['A1'].fill = PatternFill('solid', fgColor=FILTER_BG)

            ws.merge_cells('A2:C2')
            ws['A2'].value = 'Date Range: {} → {}'.format(filter_summary['from_date'], filter_summary['to_date'])
            ws['A2'].font = FLT_FONT
            ws.merge_cells('D2:F2')
            ws['D2'].value = 'Students: {}'.format(filter_summary['students'])
            ws['D2'].font = FLT_FONT

            ws.merge_cells('A3:F3')
            ws['A3'].value = 'Smart Livings: {}  |  Levels: {}  |  Rooms: {}'.format(
                filter_summary['Smart Livings'], filter_summary['levels'], filter_summary['rooms'])
            ws['A3'].font = FLT_FONT

            headers = ['SL', 'Student', 'Student ID', 'Reg No', 'Payment Medium', 'Amount (৳)']
            col_widths = [6, 30, 16, 16, 20, 16]
            for i, h in enumerate(headers, 1):
                set_header(ws.cell(row=4, column=i), h)
                ws.column_dimensions[get_column_letter(i)].width = col_widths[i - 1]

            for idx, row in enumerate(report_docs, 1):
                r = 4 + idx
                set_body(ws.cell(row=r, column=1), idx, 'center')
                set_body(ws.cell(row=r, column=2), row.get('student_name', ''))
                set_body(ws.cell(row=r, column=3), row.get('student_id', ''), 'center')
                set_body(ws.cell(row=r, column=4), row.get('reg_no', ''), 'center')
                set_body(ws.cell(row=r, column=5), row.get('payment_medium', ''), 'center')
                set_body(ws.cell(row=r, column=6), row.get('amount', 0.0), 'right', color='28A745')
                ws.cell(row=r, column=6).number_format = '#,##0.00'

            tr = 4 + len(report_docs) + 1
            ws.merge_cells('A{}:E{}'.format(tr, tr))
            set_total(ws.cell(row=tr, column=1), 'Total:', 'right')
            set_total(ws.cell(row=tr, column=6), totals.get('amount', 0.0), color='1F5C99')
            ws.cell(row=tr, column=6).number_format = '#,##0.00'
            filename = 'sl_collection_report.xlsx'
        else:
            filename = 'sl_report.xlsx'

        # ── Freeze header rows ──
        ws.freeze_panes = 'A5'

        # ── Save to bytes ──
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        xlsx_data = base64.b64encode(buf.read()).decode()

        # ── Store as ir.attachment and return URL ──
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': xlsx_data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'res_model': self._name,
            'res_id': self.id,
        })

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/{}?download=true'.format(attachment.id),
            'target': 'new',
        }

