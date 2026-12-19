from odoo import http
from odoo.http import request
import json
import logging

_logger = logging.getLogger(__name__)


class AIAssistantController(http.Controller):
    
    @http.route('/ai/chat', type='json', auth='user', methods=['POST'])
    def ai_chat(self, message, channel_id=None):
        try:
            bot = request.env['ai.bot'].sudo().create_ai_bot()
            # Collect any files the assistant generates (e.g. export_report)
            # so the dashboard can render a download/preview card.
            file_sink = []
            response = bot.with_context(
                ai_file_sink=file_sink).process_message(message, channel_id)

            return {
                'success': True,
                'response': response,
                'bot_id': bot.id,
                'files': file_sink,
            }
        except Exception as e:
            _logger.error(f"Error in AI chat: {str(e)}")
            return {
                'success': False,
                'error': str(e),
            }
    
    @http.route('/ai/config', type='json', auth='user', methods=['GET'])
    def get_config(self):
        try:
            config = request.env['ai.config'].get_active_config()
            return {
                'success': True,
                'config': {
                    'enabled': config.active,
                    'provider': config.api_provider,
                    'model': config.model_name,
                }
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
            }