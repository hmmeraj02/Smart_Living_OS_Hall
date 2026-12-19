from odoo import http
from odoo.http import request
import json
import logging

_logger = logging.getLogger(__name__)


class AITestController(http.Controller):
    
    @http.route('/ai/test', type='http', auth='user', website=True)
    def test_ai(self):
        """Test page to verify AI is working"""
        try:
            # Get AI configuration
            config = request.env['ai.config'].sudo().get_active_config()
            bot = request.env['ai.bot'].sudo().create_ai_bot()
            
            # Test with a simple message
            test_message = "Hello, are you working?"
            handler = request.env['ai.message.handler'].sudo().create({
                'bot_id': bot.id,
                'user_message': test_message,
            })
            
            response = handler.process_query()
            
            html = f"""
            <html>
            <head>
                <title>AI Assistant Test</title>
                <style>
                    body {{ font-family: Arial; padding: 20px; }}
                    .status {{ padding: 10px; margin: 10px 0; border-radius: 5px; }}
                    .success {{ background: #d4edda; color: #155724; }}
                    .error {{ background: #f8d7da; color: #721c24; }}
                    .info {{ background: #d1ecf1; color: #0c5460; }}
                </style>
            </head>
            <body>
                <h1>AI Assistant Test Page</h1>
                
                <div class="status info">
                    <h3>Configuration Status:</h3>
                    <p><strong>Provider:</strong> {config.api_provider}</p>
                    <p><strong>Model:</strong> {config.model_name}</p>
                    <p><strong>API Key Set:</strong> {'Yes' if config.api_key else 'No'}</p>
                    <p><strong>Bot Active:</strong> {bot.active}</p>
                </div>
                
                <div class="status {'success' if response else 'error'}">
                    <h3>Test Query:</h3>
                    <p><strong>Input:</strong> {test_message}</p>
                    <p><strong>Response:</strong> {response if response else 'No response - check configuration'}</p>
                </div>
                
                <div class="status info">
                    <h3>How to use in Discuss:</h3>
                    <ol>
                        <li>Open the Discuss app</li>
                        <li>Go to any channel (like #general)</li>
                        <li>Type: <code>@AI What's today's date?</code></li>
                        <li>Or try: <code>@AI Show me today's CRM leads</code></li>
                    </ol>
                </div>
                
                <p><a href="/web#action=mail.action_discuss">Go to Discuss</a></p>
            </body>
            </html>
            """
            
            return html
            
        except Exception as e:
            _logger.error(f"Test error: {str(e)}")
            return f"<html><body><h1>Error</h1><p>{str(e)}</p></body></html>"