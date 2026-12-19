# -*- coding: utf-8 -*-
from markupsafe import Markup
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools import html_escape


class DslStudentLedgerMixin(models.Model):
    _inherit = 'dsl.student'

    @api.model
    def _ledger_semester_label(self, move):
        """e.g. 'Spring (Bi-semester)'."""
        if not move.semester_id:
            return ''
        label = move.semester_id.name or ''
        sem_type = move.semester_type_id or move.semester_id.semester_type_id
        if sem_type and sem_type.name:
            label = '%s (%s)' % (label, sem_type.name)
        return label

    def _get_hall_ledger(self, journal_ids=None):
        """Return (rows, totals) computed only from posted account.move records.

        Every receivable journal item of the student's partner is one ledger entry:
        - invoice  : Debit, one row per invoice product line (payment head)
        - payment / credit note / other entry : Credit (or Debit) with journal as mode

        rows  : list of dict(date, mode, head, debit, credit)
        totals: dict(debit, credit, due)
        """
        self.ensure_one()
        rows = []
        partner = self.partner_id or self.user_id.partner_id
        if not partner:
            return rows, {'debit': 0.0, 'credit': 0.0, 'due': 0.0}
        partners = (partner | partner.commercial_partner_id)

        receivable_lines = self.env['account.move.line'].sudo().search([
            ('partner_id', 'in', partners.ids),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
        ])
        moves = receivable_lines.mapped('move_id')
        for move in moves.sorted(lambda m: (m.invoice_date or m.date, m.id)):
            move_lines = receivable_lines.filtered(lambda l: l.move_id == move)
            date = move.invoice_date or move.date
            if move.move_type == 'out_invoice':
                if journal_ids:
                    continue  # payment mode filter: show only payment rows

                prod_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
                for line in prod_lines:
                    rows.append({
                        'date': date,
                        'mode': '',
                        'semester': self._ledger_semester_label(move),
                        'year': move.semester_year or '',
                        'head': line.name or (line.product_id.display_name if line.product_id else move.name),
                        'debit': line.price_total,
                        'credit': 0.0,
                        'sort': 0,
                    })
                continue
            if move.move_type == 'out_refund':
                if journal_ids:
                    continue  # payment mode filter: show only payment rows

                ref_move = move if move.semester_id else (move.reversed_entry_id or move)
                prod_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
                for line in prod_lines:
                    rows.append({
                        'date': date,
                        'mode': 'Credit Note',
                        'semester': self._ledger_semester_label(ref_move),
                        'year': move.semester_year or (ref_move.semester_year if ref_move else '') or '',
                        'head': line.name or (line.product_id.display_name if line.product_id else move.name),
                        'debit': -line.price_total,
                        'credit': 0.0,
                        'sort': 0,
                    })
                continue
            if journal_ids and move.journal_id.id not in journal_ids:
                continue
            payment = getattr(move, 'origin_payment_id', False) or getattr(move, 'payment_id', False)
            is_outbound_payment = bool(
                (payment and payment.payment_type == 'outbound')
                or getattr(payment, 'hall_billing_refund_id', False)
            )
            for line in move_lines:
                # semester of the invoice(s) this payment is reconciled with
                inv_moves = (line.matched_debit_ids.debit_move_id.move_id |
                             line.matched_credit_ids.credit_move_id.move_id) - move
                inv_moves = inv_moves.filtered(lambda m: m.semester_id) or move
                semesters = ', '.join(dict.fromkeys(
                    self._ledger_semester_label(m) for m in inv_moves if m.semester_id))
                years = ', '.join(dict.fromkeys(m.semester_year for m in inv_moves if m.semester_year))
                if is_outbound_payment and line.debit > 0:
                    head_label = move.ref or move.name or ''
                    if not head_label.lower().startswith('refund'):
                        head_label = 'Refund: %s' % head_label
                    rows.append({
                        'date': line.date,
                        'mode': move.journal_id.name or '',
                        'semester': semesters,
                        'year': years,
                        'head': head_label,
                        'debit': 0.0,
                        'credit': -line.debit,
                        'sort': 1,
                    })
                else:
                    rows.append({
                        'date': line.date,
                        'mode': move.journal_id.name or '',
                        'semester': semesters,
                        'year': years,
                        'head': move.ref or move.name or '',
                        'debit': line.debit,
                        'credit': line.credit,
                        'sort': 1,
                    })
        rows.sort(key=lambda r: (r['date'] or fields.Date.today(), r['sort']))
        for r in rows:
            d = r.get('date')
            r['date_str'] = d.strftime('%d/%m/%Y') if (d and hasattr(d, 'strftime')) else (str(d) if d else '')
        debit = sum(r['debit'] for r in rows)
        credit = sum(r['credit'] for r in rows)
        return rows, {'debit': debit, 'credit': credit, 'due': debit - credit}

    def _can_view_ledger_table(self):
        """Return False for users whose only hall role is Hall Officer."""
        user = self.env.user
        if (
            self.env.is_superuser()
            or user.has_group('dsl_hall_core.group_hall_admin')
            or user.has_group('dsl_hall_core.group_accounts_officer')
            or user.has_group('dsl_hall_core.group_hall_provost')
        ):
            return True
        if user.has_group('dsl_hall_core.group_hall_officer'):
            return False
        return True

    def _get_hall_ledger_html(self, journal_ids=None):
        """Styled HTML ledger: summary cards + payment history table."""
        self.ensure_one()
        rows, totals = self._get_hall_ledger(journal_ids)
        fmt = '{:,.2f}'.format

        def card(label, value, color, bg):
            return (
                '<div style="flex:1;min-width:160px;padding:12px 16px;border-radius:10px;'
                'background:%s;border-left:4px solid %s;">'
                '<div style="font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:#64748b;">%s</div>'
                '<div style="font-size:20px;font-weight:700;color:%s;">%s</div></div>'
            ) % (bg, color, label, color, fmt(value))

        th = ('padding:10px 12px;background:#1e293b;color:#fff;font-size:12px;font-weight:600;'
              'text-transform:uppercase;letter-spacing:.5px;text-align:%s;')
        td = 'padding:9px 12px;border-bottom:1px solid #e2e8f0;font-size:13px;color:#1e293b;text-align:%s;'
        out = [
            '<div style="font-family:inherit;">',
            '<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px;">',
            card('Payable', totals['debit'], '#2563eb', '#eff6ff'),
            card('Paid', totals['credit'], '#16a34a', '#f0fdf4'),
            card('Due', totals['due'], '#dc2626' if totals['due'] > 0.005 else '#16a34a',
                 '#fef2f2' if totals['due'] > 0.005 else '#f0fdf4'),
            '</div>',
        ]
        if not self._can_view_ledger_table():
            out.append('</div>')
            return Markup(''.join(out))

        out.extend([
            '<table style="width:100%;border-collapse:separate;border-spacing:0;border-radius:10px;'
            'overflow:hidden;box-shadow:0 1px 4px rgba(0,0,0,.12);">',
            '<thead><tr>',
            '<th style="%s">Date</th>' % (th % 'left'),
            '<th style="%s">Payment Mode</th>' % (th % 'left'),
            '<th style="%s">Semester</th>' % (th % 'left'),
            '<th style="%s">Year</th>' % (th % 'left'),
            '<th style="%s">Payment Head</th>' % (th % 'left'),
            '<th style="%s">Debit</th>' % (th % 'right'),
            '<th style="%s">Credit</th>' % (th % 'right'),
            '</tr></thead><tbody>',
        ])
        if not rows:
            out.append('<tr><td colspan="7" style="%s">No transactions found.</td></tr>' % (td % 'center'))
        for i, r in enumerate(rows):
            bg = '#ffffff' if i % 2 == 0 else '#f8fafc'
            date_str = r['date'].strftime('%d/%m/%Y') if r['date'] else ''
            debit_color = '#d97706' if r['debit'] < 0 else '#2563eb'
            credit_color = '#dc2626' if r['credit'] < 0 else '#16a34a'
            debit = ('<span style="color:%s;font-weight:600;">%s</span>' % (debit_color, fmt(r['debit']))
                     if r['debit'] else '<span style="color:#94a3b8;">0.00</span>')
            credit = ('<span style="color:%s;font-weight:600;">%s</span>' % (credit_color, fmt(r['credit']))
                      if r['credit'] else '<span style="color:#94a3b8;">0.00</span>')
            mode_bg = '#fef3c7' if r['mode'] == 'Credit Note' else '#e0f2fe'
            mode_fg = '#b45309' if r['mode'] == 'Credit Note' else '#0369a1'
            mode = ('<span style="background:%s;color:%s;padding:2px 8px;border-radius:10px;'
                    'font-size:12px;">%s</span>' % (mode_bg, mode_fg, html_escape(r['mode']))) if r['mode'] else ''
            out.append(
                '<tr style="background:%s;"><td style="%s">%s</td><td style="%s">%s</td>'
                '<td style="%s">%s</td><td style="%s">%s</td><td style="%s">%s</td>'
                '<td style="%s">%s</td><td style="%s">%s</td></tr>' % (
                    bg,
                    td % 'left', html_escape(date_str),
                    td % 'left', mode,
                    td % 'left', html_escape(r.get('semester', '')),
                    td % 'left', html_escape(r.get('year', '')),
                    td % 'left', html_escape(r['head']),
                    td % 'right', debit,
                    td % 'right', credit,
                ))
        total_td = 'padding:10px 12px;background:#e2e8f0;font-weight:700;color:#0f172a;text-align:right;'
        out.append(
            '<tr><td colspan="5" style="%s">Total</td><td style="%s">%s</td><td style="%s">%s</td></tr>' % (
                total_td, total_td, fmt(totals['debit']), total_td, fmt(totals['credit'])))
        out.append('</tbody></table></div>')
        return Markup(''.join(out))


class DslStudentLedger(models.TransientModel):
    _name = 'dsl.student.ledger'
    _description = 'Student Ledger'

    student_id = fields.Many2one('dsl.student', string='Student')
    student_id_string = fields.Char(related='student_id.student_id_string', string='Student ID')
    student_registration_no = fields.Char(related='student_id.student_registration_no', string='Registration No')
    student_phone = fields.Char(related='student_id.phone', string='Phone')
    student_email = fields.Char(related='student_id.email', string='Email')
    # Student academic information
    student_semester_type_id = fields.Many2one(related='student_id.semester_type_id', string='Semester Type')
    student_semester_id = fields.Many2one(related='student_id.semester_id', string='Semester')
    student_semester_year = fields.Selection(related='student_id.semester_year', string='Semester Year')
    student_department_id = fields.Many2one(related='student_id.department_id', string='Department')
    student_subject_ids = fields.Many2many(related='student_id.subject_ids', string='Subject')
    # Current hall info (latest approved allocation)
    allocation_id = fields.Many2one('dsl.sl.allocation.request', string='Allocation', compute='_compute_allocation_info')
    sl_id = fields.Many2one('dsl.sl', string='Hall', compute='_compute_allocation_info')
    level_id = fields.Many2one('dsl.level', string='Level', compute='_compute_allocation_info')
    room_id = fields.Many2one('dsl.room', string='Room', compute='_compute_allocation_info')
    journal_ids = fields.Many2many(
        'account.journal', 'dsl_student_ledger_journal_rel', 'ledger_id', 'journal_id',
        string='Payment Mode', domain="[('type', 'in', ('bank', 'cash'))]",
        help='Leave empty to show all transactions.')
    payable_amount = fields.Float(string='Payable Amount', compute='_compute_ledger')
    paid_amount = fields.Float(string='Paid Amount', compute='_compute_ledger')
    due_amount = fields.Float(string='Due Amount', compute='_compute_ledger')
    ledger_html = fields.Html(string='Payment History', compute='_compute_ledger', sanitize=False)

    @api.depends('student_id')
    def _compute_allocation_info(self):
        Allocation = self.env['dsl.sl.allocation.request']
        for rec in self:
            alloc = Allocation.browse()
            if rec.student_id:
                alloc = Allocation.search([
                    ('student_id', '=', rec.student_id.id),
                    ('state', '=', 'provost_approved'),
                ], order='id desc', limit=1)
            rec.allocation_id = alloc
            rec.sl_id = alloc.sl_id
            rec.level_id = alloc.level_id
            rec.room_id = alloc.room_id

    @api.depends('student_id', 'journal_ids')
    def _compute_ledger(self):
        for rec in self:
            if rec.student_id:
                jids = rec.journal_ids.ids
                _rows, totals = rec.student_id._get_hall_ledger(jids)
                rec.payable_amount = totals['debit']
                rec.paid_amount = totals['credit']
                rec.due_amount = totals['due']
                rec.ledger_html = rec.student_id._get_hall_ledger_html(jids)
            else:
                rec.payable_amount = rec.paid_amount = rec.due_amount = 0.0
                rec.ledger_html = False

    def action_print_ledger(self):
        self.ensure_one()
        if not self.student_id:
            raise UserError(_("Please select a student first."))
        return self.env.ref('dsl_hall_core.action_report_dsl_student_ledger').report_action(self)


class DslStudentLedgerReport(models.AbstractModel):
    _name = 'report.dsl_hall_core.report_dsl_student_ledger'
    _description = 'Student Ledger Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        active_model = self.env.context.get('active_model')
        docs = self.env['dsl.student.ledger'].browse()
        if active_model and active_model in self.env:
            docs = self.env[active_model].browse(docids)
        elif docids:
            for m in ('dsl.student.ledger', 'dsl.sl.allocation.request', 'dsl.sl.allocation.renew', 'dsl.sl.allocation.cancel', 'dsl.student'):
                recs = self.env[m].browse(docids)
                if recs.exists():
                    docs = recs
                    break

        ledger_data_by_doc = {}
        report_docs = []
        for doc in docs:
            journal_ids = None
            if doc._name == 'dsl.student.ledger':
                student = doc.student_id
                allocation = doc.allocation_id
                sl = doc.sl_id
                level = doc.level_id
                room = doc.room_id
                journal_ids = doc.journal_ids.ids
            elif doc._name == 'dsl.sl.allocation.request':
                student = doc.student_id
                allocation = doc
                sl = doc.sl_id
                level = doc.level_id
                room = doc.room_id
            elif doc._name == 'dsl.sl.allocation.renew':
                student = doc.student_id
                allocation = doc.allocation_id
                sl = doc.sl_id or (doc.allocation_id.sl_id if doc.allocation_id else False)
                level = doc.level_id or (doc.allocation_id.level_id if doc.allocation_id else False)
                room = doc.room_id or (doc.allocation_id.room_id if doc.allocation_id else False)
            elif doc._name == 'dsl.sl.allocation.cancel':
                student = doc.student_id
                allocation = doc.allocation_id
                sl = doc.sl_id or (doc.allocation_id.sl_id if doc.allocation_id else False)
                level = doc.level_id or (doc.allocation_id.level_id if doc.allocation_id else False)
                room = doc.room_id or (doc.allocation_id.room_id if doc.allocation_id else False)
            elif doc._name == 'dsl.student':
                student = doc
                allocation = doc.hall_allocation_ids.filtered(lambda a: a.state == 'provost_approved')[:1] or doc.hall_allocation_ids[:1]
                sl = allocation.sl_id if allocation else False
                level = allocation.level_id if allocation else False
                room = allocation.room_id if allocation else False
            else:
                student = getattr(doc, 'student_id', False)
                allocation = getattr(doc, 'allocation_id', False)
                sl = getattr(doc, 'sl_id', False)
                level = getattr(doc, 'level_id', False)
                room = getattr(doc, 'room_id', False)

            if student:
                if not allocation:
                    allocation = self.env['dsl.sl.allocation.request'].search([
                        ('student_id', '=', student.id),
                        ('state', '=', 'provost_approved'),
                    ], order='id desc', limit=1)
                if not sl and allocation:
                    sl = allocation.sl_id
                if not level and allocation:
                    level = allocation.level_id
                if not room and allocation:
                    room = allocation.room_id

                rows, totals = student._get_hall_ledger(journal_ids=journal_ids)
            else:
                rows, totals = [], {'debit': 0.0, 'credit': 0.0, 'due': 0.0}

            fmt = '{:,.2f}'.format
            totals['debit_str'] = fmt(totals['debit'])
            totals['credit_str'] = fmt(totals['credit'])
            totals['due_str'] = fmt(totals['due'])
            totals['is_due'] = totals['due'] > 0.005
            for r in rows:
                d = r.get('date')
                r['date_str'] = d.strftime('%d/%m/%Y') if (d and hasattr(d, 'strftime')) else (str(d) if d else '')
                r['debit_str'] = fmt(r.get('debit') or 0.0)
                r['credit_str'] = fmt(r.get('credit') or 0.0)

            info = {
                'source': doc,
                'student': student,
                'allocation': allocation,
                'sl': sl,
                'level': level,
                'room': room,
                'rows': rows,
                'totals': totals,
            }
            report_docs.append(info)
            ledger_data_by_doc[doc.id] = info

        return {
            'doc_ids': docids,
            'doc_model': docs._name if docs else 'dsl.student.ledger',
            'docs': docs,
            'ledger_data': ledger_data_by_doc,
            'report_docs': report_docs,
        }
