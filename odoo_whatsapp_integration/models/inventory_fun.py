from odoo import models


class StockPickingWhatsapp(models.Model):
    _name = 'stock.picking'
    _inherit = ['stock.picking', 'whatsapp.mixin']

    _whatsapp_template_xmlid = 'odoo_whatsapp_integration.whatsapp_inventory_template'
    _whatsapp_multi_title = 'Orders'

    def inventory_whatsapp(self):
        return self._whatsapp_custom_wizard()

    def _whatsapp_lines(self):
        return self.move_ids

    def _whatsapp_direct_message(self):
        return ("Hello *{}*, your order *{}* is ready.\n"
                "Order contains following items: \n{}").format(
            self.partner_id.name, self.name, self._whatsapp_items_text())
