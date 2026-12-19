from odoo import models, fields, api
import uuid
import datetime

class IbblAuthToken(models.Model):
    _name = "ibbl.auth.token"
    _description = "Bank API Auth Token"

    user_id = fields.Many2one("res.users", string="User", required=True, ondelete="cascade")
    access_token = fields.Char(string="Access Token", required=True, copy=False)
    expires_at = fields.Datetime(string="Expires At", required=True)

    @api.model
    def generate_token(self, user_id, expires_in=1200):
        token = str(uuid.uuid4())
        expires = fields.Datetime.now() + datetime.timedelta(seconds=expires_in)
        self.create({
            "user_id": user_id,
            "access_token": token,
            "expires_at": expires
        })
        return token

    @api.model
    def validate_token(self, access_token):
        token_record = self.sudo().search([("access_token", "=", access_token)], limit=1)
        if not token_record:
            return False
        if token_record.expires_at < fields.Datetime.now():
            token_record.unlink()  # Clean up expired token
            return False
        return token_record.user_id
