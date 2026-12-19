from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'
    
    ai_enabled = fields.Boolean(
        string='Enable AI Assistant',
        config_parameter='ai_assistant.enabled',
        default=True
    )
    
    ai_provider = fields.Selection([
        ('openai', 'OpenAI'),
        ('anthropic', 'Anthropic Claude'),
        ('google', 'Google Gemini'),
        ('local', 'Local LLM'),
    ], string='AI Provider',
       config_parameter='ai_assistant.provider',
       default='openai')
    
    ai_api_key = fields.Char(
        string='AI API Key',
        config_parameter='ai_assistant.api_key'
    )
    
    ai_model = fields.Char(
        string='AI Model',
        config_parameter='ai_assistant.model',
        default='gemini-pro',
        help='Model name (e.g., gemini-pro, gpt-4, gpt-3.5-turbo)'
    )
    
    ai_temperature = fields.Float(
        string='Temperature',
        config_parameter='ai_assistant.temperature',
        default=0.7,
        help='Controls randomness (0-1)'
    )
    
    ai_max_tokens = fields.Integer(
        string='Max Response Tokens',
        config_parameter='ai_assistant.max_tokens',
        default=2000
    )
    
    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        res.update(
            ai_enabled=params.get_param('ai_assistant.enabled', default=True),
            ai_provider=params.get_param('ai_assistant.provider', default='openai'),
            ai_api_key=params.get_param('ai_assistant.api_key', default=''),
            ai_model=params.get_param('ai_assistant.model', default='gpt-4-turbo-preview'),
            ai_temperature=float(params.get_param('ai_assistant.temperature', default=0.7)),
            ai_max_tokens=int(params.get_param('ai_assistant.max_tokens', default=2000)),
        )
        return res
    
    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('ai_assistant.enabled', self.ai_enabled)
        params.set_param('ai_assistant.provider', self.ai_provider)
        params.set_param('ai_assistant.api_key', self.ai_api_key)
        params.set_param('ai_assistant.model', self.ai_model)
        params.set_param('ai_assistant.temperature', self.ai_temperature)
        params.set_param('ai_assistant.max_tokens', self.ai_max_tokens)
        
        config = self.env['ai.config'].get_active_config()
        if config and self.ai_api_key:
            config.write({
                'api_provider': self.ai_provider,
                'api_key': self.ai_api_key,
                'model_name': self.ai_model,
                'temperature': self.ai_temperature,
                'max_tokens': self.ai_max_tokens,
            })