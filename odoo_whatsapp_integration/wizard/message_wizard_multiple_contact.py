from odoo import models, fields, api, _
import urllib.parse as parse
from odoo.exceptions import UserError
from ..models.whatsapp_utils import normalize_whatsapp_number

class SendMultipleContactMessage(models.TransientModel):
    _name = 'whatsapp.wizard.multiple.contact'
    _description = 'WhatsApp Multiple Contact Message Wizard'

    partner_id = fields.Many2one('res.partner', string="Recipient")
    mobile = fields.Char(required=True, string="Contact Number")
    message = fields.Text(string="Message", required=True)

    def send_multiple_contact_message(self):
        self.ensure_one()
        if not (self.message and self.mobile):
            return
        number = normalize_whatsapp_number(self.env, self.mobile, self.partner_id.country_id)
        if not number:
            raise UserError(_("Invalid mobile number! Please enter a valid mobile number."))
        link = "https://web.whatsapp.com/send?phone=" + number
        return {
            'type': 'ir.actions.act_url',
            'url': link + "&text=" + parse.quote(self.message),
            'target': 'new',
        }
