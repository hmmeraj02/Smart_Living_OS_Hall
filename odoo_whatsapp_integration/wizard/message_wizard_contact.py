from odoo import models, fields, api, _
import urllib.parse as parse
from odoo.exceptions import UserError
from ..models.whatsapp_utils import normalize_whatsapp_number

class SendContactMessage(models.TransientModel):
    _name = 'whatsapp.wizard.contact'
    _description = 'WhatsApp Contact Message Wizard'

    def _default_user_id(self):
        active_model = self._context.get('active_model')
        active_ids = self._context.get('active_ids') or []
        active_id = self._context.get('active_id') or (active_ids[0] if active_ids else False)
        if not active_model or not active_id:
            return False
        record = self.env[active_model].browse(active_id)
        if active_model == 'res.partner':
            return record.id
        if 'partner_id' in record._fields and record.partner_id:
            return record.partner_id.id
        return False

    user_id = fields.Many2one('res.partner', string="Recipient Name", default=_default_user_id)
    mobile_number = fields.Char(related='user_id.mobile', required=True)
    message = fields.Text(string="Message", required=True)

    def send_custom_contact_message(self):
        self.ensure_one()
        if not self.message:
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
