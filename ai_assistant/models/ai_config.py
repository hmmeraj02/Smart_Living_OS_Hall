from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)


class AIConfig(models.Model):
    _name = 'ai.config'
    _description = 'AI Assistant Configuration'
    _rec_name = 'name'
    
    name = fields.Char(string='Configuration Name', required=True, default='Default AI Config')
    api_provider = fields.Selection([
        ('openai', 'OpenAI'),
        ('anthropic', 'Anthropic Claude'),
        ('google', 'Google Gemini'),
        ('local', 'Local LLM'),
    ], string='AI Provider', default='openai', required=True)
    
    api_key = fields.Char(string='API Key', required=True)
    api_endpoint = fields.Char(string='API Endpoint', 
                               default='https://api.openai.com/v1/chat/completions')
    model_name = fields.Char(string='Model Name', default='gemini-2.5-flash',
                             help='e.g., gemini-2.5-flash, gemini-2.5-pro, '
                                  'gpt-4o-mini, gpt-4o')
    
    temperature = fields.Float(string='Temperature', default=0.2,
                               help='Controls randomness: 0 is focused, 1 is '
                                    'creative. Keep low (~0.2) for a factual, '
                                    'data-grounded assistant.')
    max_tokens = fields.Integer(string='Max Tokens', default=2000,
                                help='Maximum tokens in response')
    
    system_prompt = fields.Text(string='System Prompt', 
                                default="""You are an AI assistant integrated with Odoo ERP system. 
You have access to business data including CRM leads, sales orders, invoices, and other business information.
Provide accurate, concise, and helpful responses based on the data available in the system.
When asked about specific data, query the database and provide exact information.
Format your responses in a clear and professional manner.""")
    
    enable_logging = fields.Boolean(string='Enable Conversation Logging', default=True)
    active = fields.Boolean(string='Active', default=True)
    
    @api.model
    def get_active_config(self):
        config = self.search([('active', '=', True)], limit=1)
        if not config:
            config = self.create({
                'name': 'Default Configuration',
                'api_provider': 'openai',
                'api_key': '',
                'active': True,
            })
        return config