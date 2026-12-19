from odoo import models


class AccountMoveWhatsapp(models.Model):
    _name = 'account.move'
    _inherit = ['account.move', 'whatsapp.mixin']

    _whatsapp_template_xmlid = 'odoo_whatsapp_integration.whatsapp_invoice_template'
    _whatsapp_multi_title = 'Invoice'

    def invoice_whatsapp(self):
        return self._whatsapp_custom_wizard()

    def _whatsapp_lines(self):
        return self.invoice_line_ids

    def _whatsapp_line_qty(self, line):
        return line.quantity

    def _whatsapp_direct_message(self):
        return ("Hello *{}*, your Invoice *{}* with amount *{} {}* is ready. \n"
                "Your invoice contains following items:\n {}").format(
            self.partner_id.name, self.name, self.currency_id.symbol,
            self.amount_total, self._whatsapp_items_text())
