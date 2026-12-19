from odoo import api, fields, models, _
from odoo.exceptions import UserError
import json
import logging
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)

try:
    import openai
except ImportError:
    _logger.warning("OpenAI library not installed. Please install it using: pip install openai")
    openai = None


class AIBot(models.Model):
    _name = 'ai.bot'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'AI Assistant Bot'
    
    name = fields.Char(string='Bot Name', required=True, default='AI Assistant')
    partner_id = fields.Many2one('res.partner', string='Bot Partner', required=True)
    config_id = fields.Many2one('ai.config', string='AI Configuration', required=True)
    active = fields.Boolean(string='Active', default=True)
    
    conversation_history = fields.Text(string='Conversation History', default='[]')
    last_activity = fields.Datetime(string='Last Activity')
    
    @api.model
    def create_ai_bot(self):
        partner = self.env['res.partner'].sudo().search([('name', '=', 'AI Assistant')], limit=1)
        if not partner:
            partner = self.env['res.partner'].sudo().create({
                'name': 'AI Assistant',
                'email': 'ai@company.com',
                'is_company': False,
                'partner_share': False,
            })
        
        bot = self.search([('partner_id', '=', partner.id)], limit=1)
        if not bot:
            config = self.env['ai.config'].get_active_config()
            bot = self.create({
                'name': 'AI Assistant',
                'partner_id': partner.id,
                'config_id': config.id,
                'active': True,
            })
        
        return bot
    
    def process_message(self, message, channel_id=None):
        self.ensure_one()
        
        if not self.config_id.api_key:
            return "AI Assistant is not configured. Please set up the API key in configuration."
        
        try:
            handler = self.env['ai.message.handler'].create({
                'bot_id': self.id,
                'user_message': message,
                'channel_id': channel_id,
            })
            
            response = handler.process_query()

            self._update_conversation_history(message, response, channel_id)
            self.last_activity = fields.Datetime.now()
            
            return response
            
        except Exception as e:
            _logger.error(f"Error processing AI message: {str(e)}")
            return f"Sorry, I encountered an error: {str(e)}"
    
    def _update_conversation_history(self, user_message, ai_response,
                                     channel_id=None):
        history = json.loads(self.conversation_history or '[]')
        history.append({
            'timestamp': fields.Datetime.now().isoformat(),
            'channel_id': channel_id,
            'user': user_message,
            'assistant': ai_response,
        })

        if len(history) > 100:
            history = history[-100:]

        self.conversation_history = json.dumps(history)
    
    @api.model
    def _process_discuss_message(self, message, msg_vals):
        if not message.body or not isinstance(message.body, str):
            return
        
        bot = self.create_ai_bot()
        
        if bot.partner_id.id in (msg_vals.get('partner_ids') or []):
            return
        
        if '@AI' in message.body or bot.partner_id.id in (message.partner_ids.ids or []):
            clean_message = message.body.replace('@AI', '').strip()
            clean_message = clean_message.replace(f'@{bot.partner_id.name}', '').strip()
            
            if clean_message:
                response = bot.process_message(clean_message, message.model and message.res_id)
                
                if response:
                    message.sudo()._bus_send_message({
                        'body': response,
                        'author_id': bot.partner_id.id,
                        'message_type': 'comment',
                        'subtype_id': self.env.ref('mail.mt_comment').id,
                    })