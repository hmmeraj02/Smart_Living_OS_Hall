/** @odoo-module **/


import { WebClient } from "@web/webclient/webclient";
import { patch } from "@web/core/utils/patch";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";


patch(WebClient.prototype, {
    
    setup() {
        super.setup()
        const self = this;

        rpc(`/web/dataset/call_kw/res.config.settings/get_debranding_settings`, {
            model: "res.config.settings",
            method: "get_debranding_settings",
            args: [],
            kwargs: {},
        }).then(function(debranding_settings) {
            odoo.debranding_settings = debranding_settings;
            self.title.setParts({ zopenerp: debranding_settings && debranding_settings.title_brand });
            document.querySelector("link[type='image/x-icon']").setAttribute('href', odoo.debranding_settings.favicon_url)
            document.querySelector("link[rel='apple-touch-icon']").setAttribute('href', odoo.debranding_settings.favicon_url)
            localStorage.setItem('odoo_value', odoo.debranding_settings['odoo_text_replacement'],1);
            Dialog.defaultProps.title = odoo.debranding_settings.odoo_text_replacement
        });
    }

});


