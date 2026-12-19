# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class EventRegistration(models.Model):
    _inherit = 'event.registration'

    # ── Room the attendee registered from ────────────────────────────
    sl_room_id = fields.Many2one(
        'dsl.room',
        string='Registered From Room',
        readonly=True,
    )

    # ── Guests ────────────────────────────────────────────────────────
    sl_guest_ids = fields.One2many(
        'event.sl.guest',
        'registration_id',
        string='Guests',
    )
    sl_guest_count = fields.Integer(
        string='Guest Count',
        compute='_compute_sl_guest_count',
        store=True,
    )

    @api.depends('sl_guest_ids')
    def _compute_sl_guest_count(self):
        for reg in self:
            reg.sl_guest_count = len(reg.sl_guest_ids)

    @api.constrains('sl_guest_ids')
    def _check_sl_guest_limit(self):
        """Block saving if the number of guests exceeds the event's guest_capacity.
        Only active when event_type == 'restricted'.
        """
        for reg in self:
            event = reg.event_id
            # Guest feature only applies to restricted-type events
            if not event or getattr(event, 'event_type', None) != 'restricted':
                if reg.sl_guest_ids:
                    raise ValidationError(
                        f'Guest registration is not available for "{event.name if event else "this event"}". '
                        f'Guests can only be added to events with restricted registration type.'
                    )
                continue
            if not event.is_allow_guest:
                if reg.sl_guest_ids:
                    raise ValidationError(
                        f'Guest registration is not allowed for "{event.name}".'
                    )
                continue
            max_guests = event.guest_capacity or 0
            if len(reg.sl_guest_ids) > max_guests:
                raise ValidationError(
                    f'You can add a maximum of {max_guests} guest(s) '
                    f'for "{event.name}". '
                    f'You currently have {len(reg.sl_guest_ids)}.'
                )


    # ── Invoice link ─────────────────────────────────────────────────
    sl_invoice_id = fields.Many2one(
        'account.move',
        string='Payment Invoice',
        readonly=True,
        ondelete='set null',
    )

    # ── Refund / credit note link ─────────────────────────────────────
    sl_refund_id = fields.Many2one(
        'account.move',
        string='Refund Invoice',
        readonly=True,
        ondelete='set null',
        help='Credit note generated when a paid registration is cancelled.',
    )

    # ── Computed stored — auto-syncs with invoice payment_state ──────
    sl_payment_state = fields.Selection([
        ('not_required', 'Not Required'),
        ('pending',      'Pending Payment'),
        ('paid',         'Paid'),
    ], string='Payment Status',
       compute='_compute_sl_payment_state',
       store=True,
       tracking=True)

    @api.depends('sl_invoice_id', 'sl_invoice_id.payment_state')
    def _compute_sl_payment_state(self):
        for reg in self:
            if not reg.sl_invoice_id:
                reg.sl_payment_state = 'not_required'
            elif reg.sl_invoice_id.payment_state in ('paid', 'in_payment'):
                reg.sl_payment_state = 'paid'
            else:
                reg.sl_payment_state = 'pending'

    # ── Open invoice smart button ─────────────────────────────────────
    def action_open_sl_invoice(self):
        """Smart button: open the linked payment invoice."""
        self.ensure_one()
        if not self.sl_invoice_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.sl_invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ── Registration access enforcement ─────────────────────────────
    @api.constrains('partner_id', 'event_id')
    def _check_sl_allowed(self):
        """
        Enforce guest-list restriction on every save (create and write).
        Only active when the event's event_type == 'restricted'.

        Skipped entirely when event.is_allow_guest is True — in that case
        attendees may register with name only (no partner check required).

        Two cases blocked when allowed_partner_ids is non-empty and guests
        are NOT allowed:
          1. No partner selected (attendee name only) — require 'Booked By'.
          2. A partner is selected but is NOT on the guest list.
        """
        for reg in self:
            event = reg.event_id
            # Only enforce on restricted-type events
            if not event:
                continue
            if getattr(event, 'event_type', None) != 'restricted':
                continue  # open/public event — no restriction

            # When guests are allowed, name-only registration is permitted
            # but total registrations must not exceed guest_capacity
            if event.is_allow_guest:
                max_guests = event.guest_capacity or 0
                if max_guests > 0:
                    already_registered = self.env['event.registration'].search_count([
                        ('event_id', '=', event.id),
                        ('state', 'not in', ('cancel',)),
                        ('id', 'not in', self.ids),  # exclude current records being validated
                    ])
                    if already_registered >= max_guests:
                        raise ValidationError(
                            f'"{event.name}" has reached the maximum guest limit of '
                            f'{max_guests} registration(s).\n'
                            f'No more guest registrations are accepted.'
                        )
                continue  # skip partner check — anyone may attend as a guest

            if not event.allowed_partner_ids:
                continue  # restricted type but guest list is empty — open to all

            partner = reg.partner_id
            if not partner:
                raise ValidationError(
                    f'"{event.name}" has restricted registration.\n'
                    f'Please select your user account in the "Booked By" field '
                    f'so the system can verify you are on the guest list.'
                )

            if not event._check_sl_registration_allowed(partner):
                raise ValidationError(
                    f'Registration denied: "{partner.name}" is not on the '
                    f'guest list for "{event.name}".\n'
                    f'Only invited users may register for this event.'
                )

    # ── Invoice generation on create ───────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for reg in records:
            reg._sl_generate_invoice()
        return records

    def _sl_generate_invoice(self):
        """Generate and immediately post a customer invoice (no taxes) when:
        - the event has an sl_type_id (it is an SL-typed event)
        - the selected ticket has a price > 0
        - no invoice is already linked (sl_invoice_id)
        Stored in sl_invoice_id. Registration stays 'draft' until invoice is paid.
        """
        self.ensure_one()
        # Only for SL-typed events
        if not self.event_id.sl_type_id:
            return
        # Must have a priced ticket
        ticket = self.event_ticket_id
        if not ticket or not ticket.price:
            return
        # Skip if invoice already linked
        if self.sl_invoice_id:
            return

        if self.partner_id:
            partner = self.partner_id
        else:
            # Create a new contact from the attendee's registration details
            partner = self.env['res.partner'].sudo().create({
                'name': self.name or 'Unknown Attendee',
                'email': self.email or False,
                'phone': self.phone or False,
                'customer_rank': 1,
            })
            self.sudo().write({'partner_id': partner.id})

        product = None
        if hasattr(ticket, 'product_id') and ticket.product_id:
            product = ticket.product_id

        invoice_vals = {
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_origin': self.event_id.name,
            'invoice_line_ids': [(0, 0, {
                'name': f'{self.event_id.name} — {ticket.name}',
                'quantity': 1,
                'price_unit': ticket.price,
                'tax_ids': [(5, 0, 0)],   # clear all taxes
                'product_id': product.id if product else False,
            })],
        }
        invoice = self.env['account.move'].sudo().create(invoice_vals)
        invoice.sudo().action_post()
        self.sudo().write({'sl_invoice_id': invoice.id})

    # ── Refund generation ─────────────────────────────────────────────
    def action_sl_generate_refund(self):
        """Create and post a credit note for the original registration invoice.
        Only meaningful when the registration is cancelled and has a linked
        invoice. Stores the credit note in sl_refund_id.
        If a refund already exists, opens it directly.
        """
        self.ensure_one()
        if not self.sl_invoice_id:
            return
        if self.sl_refund_id:
            return self.action_sl_view_refund()

        reversal = self.sl_invoice_id.sudo()._reverse_moves(
            default_values_list=[{
                'invoice_date': fields.Date.today(),
                'invoice_origin': f'Refund: {self.event_id.name}',
                'ref': f'Refund for registration #{self.id} — {self.name}',
            }],
            cancel=False,   # admin controls reconciliation manually
        )
        if reversal:
            credit_note = reversal[0]
            credit_note.sudo().action_post()
            self.sudo().write({'sl_refund_id': credit_note.id})
            return self.action_sl_view_refund()

    def action_sl_view_refund(self):
        """Open the linked refund credit note."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Refund Invoice',
            'res_model': 'account.move',
            'res_id': self.sl_refund_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
