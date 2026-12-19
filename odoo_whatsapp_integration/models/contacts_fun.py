from odoo import _, models

from .whatsapp_utils import normalize_whatsapp_number


class ResPartnerWhatsapp(models.Model):
    _inherit = 'res.partner'

    def contact_whatsapp(self):
        self.ensure_one()
        message = False
        if not self.mobile:
            message = _("Please add a mobile number!")
        elif not normalize_whatsapp_number(self.env, self.mobile, self.country_id):
            message = _("Invalid mobile number! Please enter a valid mobile number.")
        if message:
            view = self.env.ref('odoo_whatsapp_integration.warn_message_wizard')
            return {
                'name': _('Invalid Mobile Number'),
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': 'display.error.message',
                'views': [(view.id, 'form')],
                'view_id': view.id,
                'target': 'new',
                'context': dict(self.env.context, message=message),
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Whatsapp Message'),
            'res_model': 'whatsapp.wizard.contact',
            'target': 'new',
            'view_mode': 'form',
            'context': {
                'default_template_id': self.env.ref('odoo_whatsapp_integration.whatsapp_contacts_template').id,
            },
        }
