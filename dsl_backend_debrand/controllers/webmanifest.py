from odoo.http import request
from odoo.addons.web.controllers import webmanifest


class WebManifest(webmanifest.WebManifest):
    """Use the configurable brand image in Odoo's backend PWA manifest."""

    def _get_webmanifest(self):
        manifest = super()._get_webmanifest()
        attachment_id = request.env['ir.config_parameter'].sudo().get_param(
            'dsl_backend_debrand.pwa_icon_attachment_id'
        )
        attachment = request.env['ir.attachment'].sudo().browse(
            int(attachment_id or 0)
        ).exists()
        if not attachment:
            return manifest

        # The image route resizes the uploaded source to the icon sizes required
        # by Chromium and other PWA-capable browsers.  ``unique`` invalidates an
        # old cached icon immediately after a replacement is saved.
        unique = attachment.write_date.strftime('%Y%m%d%H%M%S')
        image_url = '/web/image/ir.attachment/%s/datas?unique=%s' % (
            attachment.id, unique,
        )
        image_type = attachment.mimetype or 'image/png'
        manifest['icons'] = [{
            'src': '%s&width=%s&height=%s' % (image_url, size, size),
            'sizes': '%sx%s' % (size, size),
            'type': image_type,
        } for size in (192, 512)]
        return manifest
