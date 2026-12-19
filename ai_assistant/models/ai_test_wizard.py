from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class AITestWizard(models.TransientModel):
    _name = 'ai.test.wizard'
    _description = 'AI Test Wizard'
    
    query = fields.Text(string='Test Query', default='What is today\'s date?', required=True)
    response = fields.Text(string='AI Response', readonly=True)
    channel_id = fields.Many2one('discuss.channel', string='Test Channel')
    
    def test_ai(self):
        """Test the AI directly"""
        try:
            ai_bot = self.env['ai.bot'].sudo().create_ai_bot()
            
            if not ai_bot.config_id.api_key:
                raise UserError("Please configure the AI API key first in Settings > AI Assistant")
            
            _logger.info(f"Testing AI with query: {self.query}")
            
            # Test the AI
            response = ai_bot.process_message(self.query)
            
            self.response = response
            
            _logger.info(f"AI test response: {response}")
            
            # Show the response
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'ai.test.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
                'context': self.env.context,
            }
            
        except Exception as e:
            _logger.error(f"AI test error: {str(e)}", exc_info=True)
            raise UserError(f"AI Test Failed: {str(e)}")
    
    def test_in_channel(self):
        """Post test message to a channel"""
        if not self.channel_id:
            # Get or create general channel
            channel = self.env['discuss.channel'].search([('name', '=', 'general')], limit=1)
            if not channel:
                channel = self.env['discuss.channel'].create({
                    'name': 'general',
                    'channel_type': 'channel',
                })
            self.channel_id = channel
        
        # Post message with AI mention
        self.channel_id.message_post(
            body=f"@AI {self.query}",
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'params': {
                'active_id': f'discuss.channel_{self.channel_id.id}',
            },
        }