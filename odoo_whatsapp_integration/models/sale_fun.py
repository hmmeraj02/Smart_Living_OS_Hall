from odoo import models


class SaleOrderWhatsapp(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'whatsapp.mixin']

    _whatsapp_template_xmlid = 'odoo_whatsapp_integration.whatsapp_sales_template'
    _whatsapp_multi_title = 'Sale Orders'

    def sale_whatsapp(self):
        return self._whatsapp_custom_wizard()

    def _whatsapp_lines(self):
        return self.order_line

    def _whatsapp_direct_message(self):
        return ("Hello *{}*, your Sale Order *{}* with amount *{} {}* is ready. \n"
                "Your order contains following items: \n{}").format(
            self.partner_id.name, self.name, self.currency_id.symbol,
            self.amount_total, self._whatsapp_items_text())
