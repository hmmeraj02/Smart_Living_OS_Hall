from odoo import models, fields, api, _
from odoo.tools import html2plaintext
import urllib.parse as parse
from odoo.exceptions import UserError
from ..models.whatsapp_utils import normalize_whatsapp_number

class MessageError(models.TransientModel):
    _name = 'display.error.message'
    _description = 'Display Error Message'

    def get_message(self):
        if self.env.context.get("message", False):
            return self.env.context.get('message')
        return False

    name = fields.Text(string="Message", readonly=True, default=get_message)

class SendMessage(models.TransientModel):
    _name = 'whatsapp.wizard'
    _description = 'WhatsApp Message Wizard'

    def _default_user_id(self):
        active_model = self._context.get('active_model')
        active_ids = self._context.get('active_ids') or []
        active_id = self._context.get('active_id') or (active_ids[0] if active_ids else False)
        if not active_model or not active_id:
            return False
        record = self.env[active_model].browse(active_id)
        if 'partner_id' in record._fields and record.partner_id:
            return record.partner_id.id
        return False

    user_id = fields.Many2one('res.partner', string="Recipient Name", default=_default_user_id)
    mobile_number = fields.Char(related='user_id.mobile', required=True)
    message = fields.Text(string="Message")
    model = fields.Char('mail.template.model_id')
    template_id = fields.Many2one('mail.template', 'Use template', index=True)

    @api.onchange('template_id')
    def onchange_template_id_wrapper(self):
        self.ensure_one()
        if self.template_id:
            res_id = self._context.get('active_id') or 1
            rendered_body = self.template_id._render_field('body_html', [res_id])
            self.message = html2plaintext(rendered_body.get(res_id, ''))

    def send_custom_message(self):
        self.ensure_one()
        if not (self.message and self.mobile_number):
            return
        number = normalize_whatsapp_number(self.env, self.user_id.mobile, self.user_id.country_id)
        if not number:
            raise UserError(_("Invalid mobile number! Please enter a valid mobile number."))
        link = "https://web.whatsapp.com/send?phone=" + number
        return {
            'type': 'ir.actions.act_url',
            'url': link + "&text=" + parse.quote(self.message),
            'target': 'new',
        }
