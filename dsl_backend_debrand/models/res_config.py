
import base64, os
import uuid
from odoo import fields, models, api, tools
import logging
_logger = logging.getLogger(__name__)

class IrDefault(models.Model):
    _inherit = 'ir.default'

    @api.model
    def set_wk_favicon(self, model, field):
        script_dir = os.path.dirname(__file__)
        rel_path = "../static/src/img/favicon.png"
        abs_file_path = os.path.join(script_dir, rel_path)
        with open(abs_file_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read())
            self.set('res.config.settings', 'wk_favicon', encoded_string.decode("utf-8"))

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    wk_favicon = fields.Binary(string="Favicon Image")
    pwa_icon = fields.Binary(string="Web App Icon")
    pwa_icon_attachment_id = fields.Integer(string="Web App Icon Attachment ID")
    title_brand = fields.Char(string="Title Brand")
    odoo_text_replacement = fields.Char(string='Replace Text "Odoo" With?')
    favicon_url = fields.Char(string="Url")
    attach_id = fields.Integer(string="Favicon Attach ID")
    route_encription = fields.Boolean(
        string="Route Encription",
        default=True,
    )

    @api.model
    def is_route_encription_enabled(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'dsl_backend_debrand.route_encription',
            'True',
        )
        return value not in ('False', 'false', '0', False, None)

    @api.model
    def get_backend_url_token(self):
        params = self.env['ir.config_parameter'].sudo()
        token = (params.get_param('dsl_backend_debrand.backend_url_token') or '').strip()
        if not token:
            token = str(uuid.uuid4())
            params.set_param('dsl_backend_debrand.backend_url_token', token)
        return token

    @api.model
    def get_backend_url_prefix(self):
        return '/dsl/%s' % self.get_backend_url_token()

    @api.model
    def get_debranding_settings(self):
        IrDefault = self.env['ir.default'].sudo()
        wk_favicon = IrDefault._get('res.config.settings', "wk_favicon")
        title_brand = IrDefault._get('res.config.settings', "title_brand")
        odoo_text_replacement = IrDefault._get('res.config.settings', "odoo_text_replacement")
        favicon_url = IrDefault._get('res.config.settings', "favicon_url")
        attach_id = IrDefault._get('res.config.settings', "attach_id")
        result =  {
            'wk_favicon': wk_favicon,
            'attach_id' : attach_id,
            'title_brand': title_brand,
            'odoo_text_replacement': odoo_text_replacement,
            'favicon_url': favicon_url,
        }
      
        return result 

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        IrDefault = self.env['ir.default'].sudo()
        favicon_data = self.wk_favicon.decode("utf-8") if self.wk_favicon else False
        if favicon_data:
            IrDefault.set('res.config.settings', "wk_favicon", favicon_data)
        IrDefault.set('res.config.settings', "title_brand", self.title_brand)
        IrDefault.set('res.config.settings', "odoo_text_replacement", self.odoo_text_replacement)
        self.env['ir.config_parameter'].sudo().set_param(
            'dsl_backend_debrand.route_encription',
            'True' if self.route_encription else 'False',
        )
        attach_id = self.env['ir.attachment'].sudo().browse(self.attach_id).exists() if self.attach_id else False
        if favicon_data and not attach_id:
            attach_id = self.env['ir.attachment'].sudo().search([('name', '=', 'Favicon')], limit=1)
            if attach_id:
                attach_id.write({
                    'datas': favicon_data,
                })
            else:
                attach_id = self.env['ir.attachment'].sudo().create({
                    'name': 'Favicon',
                    'datas': favicon_data,
                    'public': True
                })
        elif favicon_data and attach_id:
            attach_id.write({
                'datas': favicon_data,
            })
        if attach_id:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            image_url = base_url+'/web/image/?model=ir.attachment&id='+str(attach_id.id)+'&field=datas'
            IrDefault.set('res.config.settings', "attach_id", attach_id.id)
            IrDefault.set('res.config.settings', "favicon_url", image_url)

        # The web manifest must serve an image through a public URL.  Keep this
        # separate from the favicon attachment: favicons and PWA icons have
        # different dimensions and browsers cache them independently.
        params = self.env['ir.config_parameter'].sudo()
        pwa_attachment = self.env['ir.attachment'].sudo().browse(
            self.pwa_icon_attachment_id or int(
                params.get_param('dsl_backend_debrand.pwa_icon_attachment_id') or 0
            )
        ).exists()
        if self.pwa_icon:
            if pwa_attachment:
                pwa_attachment.write({'datas': self.pwa_icon, 'public': True})
            else:
                pwa_attachment = self.env['ir.attachment'].sudo().create({
                    'name': 'Web App Icon',
                    'datas': self.pwa_icon,
                    'public': True,
                })
            params.set_param('dsl_backend_debrand.pwa_icon_attachment_id', pwa_attachment.id)
        elif pwa_attachment:
            # Clearing the setting intentionally restores Odoo's default PWA icon.
            pwa_attachment.unlink()
            params.set_param('dsl_backend_debrand.pwa_icon_attachment_id', '')

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        IrDefault = self.env['ir.default'].sudo()
        wk_favicon = IrDefault._get('res.config.settings', "wk_favicon")
        title_brand = IrDefault._get('res.config.settings', "title_brand")
        odoo_text_replacement = IrDefault._get('res.config.settings', "odoo_text_replacement")
        favicon_url = IrDefault._get('res.config.settings', 'favicon_url')
        attach_id = IrDefault._get('res.config.settings', 'attach_id')
        pwa_icon_attachment = self.env['ir.attachment'].sudo().browse(int(
            self.env['ir.config_parameter'].sudo().get_param(
                'dsl_backend_debrand.pwa_icon_attachment_id'
            ) or 0
        )).exists()
        res.update(
            wk_favicon = wk_favicon,
            title_brand = title_brand,
            odoo_text_replacement = odoo_text_replacement,
            favicon_url = favicon_url,
            attach_id = attach_id,
            pwa_icon = pwa_icon_attachment.datas if pwa_icon_attachment else False,
            pwa_icon_attachment_id = pwa_icon_attachment.id if pwa_icon_attachment else False,
            route_encription = self.is_route_encription_enabled(),
        )
        return res
