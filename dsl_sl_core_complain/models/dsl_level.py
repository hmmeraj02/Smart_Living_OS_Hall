# -*- coding: utf-8 -*-
import base64
from io import BytesIO
from odoo import models, fields, api

try:
    import qrcode
except ImportError:
    qrcode = None


class DslLevel(models.Model):
    _inherit = 'dsl.level'

    complain_responsible_user_ids = fields.Many2many(
        'res.users',
        'dsl_sl_core_cmp_responsible_level_rel',
        'level_id',
        'user_id',
        string='Complain Responsible Users',
        domain="[('share', '=', False)]",
        help='Users responsible for handling complaints from this Level.',
    )

    complaint_url = fields.Char(
        string='Complaint Portal URL',
        compute='_compute_complaint_qr_code',
        store=True,
        help='Direct URL to submit a complaint for this level on the portal.',
    )
    qr_code = fields.Binary(
        string='Complaint QR Code',
        compute='_compute_complaint_qr_code',
        store=True,
        help='QR code image that directs students/residents to the complaint submission form for this level.',
    )

    @api.depends('name', 'sl_id')
    def _compute_complaint_qr_code(self):
        for rec in self:
            rec._generate_qr_code()

    def _generate_qr_code(self):
        """Generate complaint portal URL and binary QR code for this level."""
        self.ensure_one()
        if not self.id:
            self.complaint_url = False
            self.qr_code = False
            return

        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'http://localhost:8018').rstrip('/')
        url = f"{base_url}/my/complaint/new"
        self.complaint_url = url

        if not qrcode:
            self.qr_code = False
            return

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color='black', back_color='white')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        self.qr_code = base64.b64encode(buffer.getvalue())

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if not rec.qr_code:
                rec._generate_qr_code()
        return records

    def action_generate_qr_code(self):
        """Action button to regenerate the QR code and URL."""
        for rec in self:
            rec._generate_qr_code()
        return True

    def action_print_qr_code(self):
        """Action button to print the QR code wall flyer/poster."""
        self.ensure_one()
        if not self.qr_code:
            self._generate_qr_code()
        return self.env.ref('dsl_sl_core_complain.action_report_dsl_level_qr_poster').report_action(self)


