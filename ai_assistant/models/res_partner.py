from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'
    
    is_ai_bot = fields.Boolean(string='Is AI Bot', default=False)
    
    @api.model
    def create_ai_partner(self):
        ai_partner = self.search([('is_ai_bot', '=', True)], limit=1)
        if not ai_partner:
            ai_partner = self.create({
                'name': 'AI Assistant',
                'email': 'ai@assistant.local',
                'is_ai_bot': True,
                'active': True,
                'customer_rank': 0,
                'supplier_rank': 0,
            })
        return ai_partner