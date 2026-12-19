from odoo import models


class PurchaseOrderWhatsapp(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'whatsapp.mixin']

    _whatsapp_template_xmlid = 'odoo_whatsapp_integration.whatsapp_purchase_template'
    _whatsapp_multi_title = 'Purchase Orders'

    def purchase_whatsapp(self):
        return self._whatsapp_custom_wizard()

    def _whatsapp_lines(self):
        return self.order_line

    def _whatsapp_line_qty(self, line):
        return line.product_qty

    def _whatsapp_direct_message(self):
        return ("Hello *{}*, your Purchase Order *{}* with amount *{} {}* is ready. \n"
                "Your order contains following items:\n {}").format(
            self.partner_id.name, self.name, self.currency_id.symbol,
            self.amount_total, self._whatsapp_items_text())
