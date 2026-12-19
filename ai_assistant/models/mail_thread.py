from odoo import models

# This file is kept for potential future use
# AI processing is handled in mail_message.py to avoid duplicates

class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'