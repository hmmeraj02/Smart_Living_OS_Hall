/** @odoo-module **/

import { RPCErrorDialog, odooExceptionTitleMap } from "@web/core/errors/error_dialogs";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";




patch(RPCErrorDialog.prototype, {

    inferTitle() {
        if (this.props.exceptionName && odooExceptionTitleMap.has(this.props.exceptionName)) {
            this.title = odooExceptionTitleMap.get(this.props.exceptionName).toString();
            return;
        }
        if (!this.props.type) {
            return;
        }
        switch (this.props.type) {

            case "server":
                this.title = _t("Odoo Server Error");
                break;
            case "script":
                this.title = _t("Odoo Client Error");
                break;
            case "network":
                this.title = _t("Odoo Network Error");
                break;
        }
        const replacement = odoo.debranding_settings?.odoo_text_replacement || "Odoo";
        this.title = this.title.replace('Odoo', replacement)
    }




});








    
