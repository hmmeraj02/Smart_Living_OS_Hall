import urllib.parse as parse

from odoo import _, models

from .whatsapp_utils import normalize_whatsapp_number

WHATSAPP_URL = "https://web.whatsapp.com/send?phone=%s&text=%s"


class WhatsappMixin(models.AbstractModel):
    """Shared WhatsApp logic for sale/purchase/invoice/picking."""
    _name = 'whatsapp.mixin'
    _description = 'WhatsApp Helper Mixin'

    # set by each model
    _whatsapp_template_xmlid = False
    _whatsapp_multi_title = 'Orders'

    # ------------------------------------------------------------ helpers
    def _whatsapp_error_action(self, title, message):
        view = self.env.ref('odoo_whatsapp_integration.warn_message_wizard')
        return {
            'name': title,
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'display.error.message',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': dict(self.env.context, message=message),
        }

    def _whatsapp_number_or_error(self):
        """Return (number, error_action). Exactly one of them is False."""
        self.ensure_one()
        partner = self.partner_id
        if not partner.mobile:
            return False, self._whatsapp_error_action(
                _('Mobile Number Field Empty'), _('Please add a mobile number!'))
        number = normalize_whatsapp_number(self.env, partner.mobile, partner.country_id)
        if not number:
            return False, self._whatsapp_error_action(
                _('Invalid Mobile Number'),
                _('Invalid mobile number! Please enter a valid mobile number.'))
        return number, False

    # per-model hooks
    def _whatsapp_lines(self):
        return self.env['base']  # overridden

    def _whatsapp_line_qty(self, line):
        return line.product_uom_qty

    def _whatsapp_items_text(self, multi=False):
        text = ""
        for line in self._whatsapp_lines():
            if not line.product_id:      # skip section / note lines
                continue
            name = line.product_id.name
            qty = self._whatsapp_line_qty(line)
            if multi:
                text += "*Product: %s, Qty: %s* \n" % (name, qty)
            else:
                text += "*%s : %s* \n" % (name, qty)
        return text

    def _whatsapp_direct_message(self):
        raise NotImplementedError()

    # ------------------------------------------------------------ actions
    def _whatsapp_custom_wizard(self):
        number, error = self._whatsapp_number_or_error()
        if error:
            return error
        return {
            'type': 'ir.actions.act_window',
            'name': _('Whatsapp Message'),
            'res_model': 'whatsapp.wizard',
            'target': 'new',
            'view_mode': 'form',
            'context': {
                'default_template_id': self.env.ref(self._whatsapp_template_xmlid).id,
            },
        }

    def send_direct_message(self):
        number, error = self._whatsapp_number_or_error()
        if error:
            return error
        url = WHATSAPP_URL % (number, parse.quote(self._whatsapp_direct_message()))
        return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}

    def check_value(self, partner_ids):
        return len(set(partner_ids)) == 1

    def multi_sms(self):
        records = self or self.browse(self.env.context.get('active_ids') or [])
        partner_ids = [rec.partner_id.id for rec in records]
        if not records or not partner_ids[0] or not self.check_value(partner_ids):
            return self._whatsapp_error_action(
                _('Invalid Selection'), _('Please Select Orders of Unique Customers'))

        partner = records[:1].partner_id
        number = normalize_whatsapp_number(self.env, partner.mobile, partner.country_id)
        if not number:
            return self._whatsapp_error_action(
                _('Invalid Mobile Number'),
                _('Please add a valid mobile number for this customer!'))

        msg = "Hi %s,\nYour %s\n%s \nare ready for review.\n" % (
            partner.name or "", self._whatsapp_multi_title,
            "\n".join(records.mapped('name')))
        for rec in records:
            msg += "Your order *%s* contains following items: \n%s\n" % (
                rec.name, rec._whatsapp_items_text(multi=True))
        msg += "\nDo not hesitate to contact us if you have any questions."

        form_id = self.env.ref('odoo_whatsapp_integration.whatsapp_multiple_message_wizard_form').id
        ctx = dict(self.env.context, default_message=msg,
                   default_partner_id=partner.id, default_mobile=number)
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'whatsapp.wizard.multiple.contact',
            'views': [(form_id, 'form')],
            'view_id': form_id,
            'target': 'new',
            'context': ctx,
        }
