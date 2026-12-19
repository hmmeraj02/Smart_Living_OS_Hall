from odoo import api, fields, models
import logging
import re

_logger = logging.getLogger(__name__)


class MailMessage(models.Model):
    _inherit = 'mail.message'
    
    @api.model_create_multi
    def create(self, vals_list):
        """Override create to intercept messages and check for AI mentions"""
        messages = super().create(vals_list)
        
        # Only process if not already processing (prevent recursion)
        if self.env.context.get('ai_processing'):
            return messages
        
        for message in messages:
            try:
                # Check if this is a message in a discuss channel
                if message.model == 'discuss.channel' and message.body and '@AI' in str(message.body):
                    # Get the AI bot
                    ai_bot = self.env['ai.bot'].sudo().create_ai_bot()
                    
                    # Don't process messages from the AI bot itself
                    if message.author_id and message.author_id.id == ai_bot.partner_id.id:
                        continue
                    
                    # Process the message
                    self.with_context(ai_processing=True)._process_ai_message(message)
            except Exception as e:
                _logger.error(f"Error processing message for AI: {str(e)}")
        
        return messages
    
    def _process_ai_message(self, message):
        """Process a message that mentions AI"""
        try:
            ai_bot = self.env['ai.bot'].sudo().create_ai_bot()
            
            # Extract and clean the message
            body = message.body or ''
            clean_body = re.sub('<[^<]+?>', '', str(body))
            clean_body = clean_body.replace('@AI', '').strip()
            
            if clean_body and message.res_id:
                # Process the message with AI
                response = ai_bot.process_message(clean_body, message.res_id)
                
                if response:
                    # Post the AI response back to the channel
                    channel = self.env['discuss.channel'].browse(message.res_id)
                    channel.with_context(ai_processing=True, mail_create_nosubscribe=True).message_post(
                        body=response,
                        author_id=ai_bot.partner_id.id,
                        message_type='comment',
                        subtype_xmlid='mail.mt_comment',
                    )
        except Exception as e:
            _logger.error(f"Error in _process_ai_message: {str(e)}", exc_info=True)