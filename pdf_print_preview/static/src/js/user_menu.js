/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

function reportPreviewItem(env) {
    return {
        type: "item",
        id: "report_preview",
        description: _t("Report preview"),
        callback: async function () {
            try {
                const action = await env.services.action.loadAction(
                    "pdf_print_preview.action_short_preview_print"
                );
                action.res_id = env.services.user.userId;
                env.services.action.doAction(action, {
                    onClose: async () => {
                        try {
                            const [userData] = await env.services.orm.read(
                                "res.users",
                                [env.services.user.userId],
                                ["preview_print", "automatic_printing"]
                            );
                            if (userData) {
                                session.preview_print = userData.preview_print;
                                session.automatic_printing = userData.automatic_printing;
                            }
                        } catch (e) {
                            // ignore error
                        }
                        env.services.action.doAction("reload_context");
                    },
                });
            } catch (err) {
                console.error("Failed to load Report Preview action", err);
            }
        },
        sequence: 50,
    };
}

registry.category("user_menuitems").add("report_preview", reportPreviewItem);
