import urllib.parse as urllib
from odoo import _, models, fields, api
from odoo.exceptions import UserError
from ..models.whatsapp_utils import normalize_whatsapp_number

class ShareAction(models.TransientModel):
    _inherit = 'portal.share'
    _description = 'Portal Share WhatsApp'

    def get_name(self):
        active_model = self.env.context.get('active_model')
        if not active_model:
            return False
        module = self.env['ir.module.module'].search([('name', '=', 'odoo_whatsapp_integration')])
        module_installed = True if module and module.state == 'installed' else False
        if module_installed:
            if active_model == 'sale.order':
                rec = self.env['sale.order'].browse(self.env.context.get('active_id'))
                return rec.partner_id.name
            elif active_model == 'purchase.order':
                rec = self.env['purchase.order'].browse(self.env.context.get('active_id'))
                return rec.partner_id.name
            elif active_model == 'account.move':
                rec = self.env['account.move'].browse(self.env.context.get('active_id'))
                return rec.partner_id.name
        return False

    share_type = fields.Selection([
        ('mail', 'Mail'),
        ('whatsapp', 'Whatsapp')], string="Share With", default="mail")
    partner_id = fields.Char(string='Partner', default=get_name)
    mobile_number = fields.Char(string='Mobile Number')

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        active_model = self.env.context.get('active_model')
        if active_model:
            self.mobile_number = self.env[active_model].browse(self.env.context.get('active_id')).partner_id.mobile

    def action_send_whatsapp(self):
        self.ensure_one()
        if not (self.note and self.mobile_number):
            raise UserError(_("Please add a message and a mobile number."))
        related_record = self.env[self.res_model].browse(int(self.res_id))
        partner = getattr(related_record, 'partner_id', False)
        number = normalize_whatsapp_number(
            self.env, self.mobile_number, partner.country_id if partner else None)
        if not number:
            raise UserError(_("Invalid mobile number! Please enter a valid mobile number."))
        if self.res_model == 'sale.order':
            common_message = _('Access following Sale Order Document.')
        elif self.res_model == 'account.move':
            common_message = _('Access following Invoice Document.')
        elif self.res_model == 'purchase.order':
            common_message = _('Access following Purchase Document.')
        else:
            common_message = _('You can access the following Document.')
        text = "%s\n%s\n\n%s" % (self.note, common_message, self.share_link)
        related_record.message_post(body=text.replace("\n", "<br/>"))
        link = "https://web.whatsapp.com/send?phone=" + number
        return {
            'type': 'ir.actions.act_url',
            'url': link + "&text=" + urllib.quote(text),
            'target': 'new',
        }
