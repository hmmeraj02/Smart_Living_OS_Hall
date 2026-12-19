/** @odoo-module **/

import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { _t } from "@web/core/l10n/translation";
import { PreviewDialog } from "./dialog";

/**
 * Generates the report url given a report action.
 *
 * @private
 * @param {Object} action
 * @param {Object} env
 * @param {string} converter 'pdf' or 'html'
 * @returns {string}
 */
function _getReportUrl(action, env, converter = "pdf") {
    let url = `/report/${converter}/${action.report_name}`;
    const actionContext = action.context || {};
    let filename = action.print_report_name || action.name || "report";
    if (typeof filename === "string") {
        filename = filename.replace(/['"]/g, "").trim();
        if (!filename.toLowerCase().endsWith(".pdf")) {
            filename += ".pdf";
        }
    } else {
        filename = "report.pdf";
    }
    const cleanFilename = filename.replace(/[/?%#&=]/g, "_");
    const filenameParam = `filename=${encodeURIComponent(cleanFilename)}`;
    const userContext = encodeURIComponent(JSON.stringify(env?.services?.user?.context || {}));

    if (action.data && JSON.stringify(action.data) !== "{}") {
        const options = encodeURIComponent(JSON.stringify(action.data));
        const context = encodeURIComponent(JSON.stringify(actionContext));
        url += `?${filenameParam}&options=${options}&context=${context}`;
    } else {
        const activeIds =
            actionContext.active_ids ||
            (actionContext.active_id ? [actionContext.active_id] : null) ||
            action.res_ids ||
            [];
        if (Array.isArray(activeIds) && activeIds.length > 0) {
            url += `/${activeIds.join(",")}`;
        }
        url += `?${filenameParam}&context=${userContext}`;
    }
    return url;
}

async function pdfPrintPreview(actionOrParams, options, env) {
    let action = actionOrParams;
    let actualOptions = options;
    let actualEnv = env;

    if (actionOrParams && actionOrParams.action) {
        action = actionOrParams.action;
        actualOptions = actionOrParams.options || options;
        actualEnv = actionOrParams.env || env;
    }

    if (!action) {
        return false;
    }

    const isPdf = action.report_type === "qweb-pdf" || action.report_type === "pdf";
    if (!isPdf) {
        return false;
    }

    // Default to true unless explicitly disabled
    const isPreview = session.preview_print !== false;
    const isAutoPrint = Boolean(session.automatic_printing);

    if (!isPreview && !isAutoPrint) {
        return false;
    }

    actualEnv = actualEnv || actualOptions?.env || window.odoo?.__WOWL_DEBUG__?.root?.env;

    const pdfUrl = _getReportUrl(action, actualEnv, "pdf");
    const htmlUrl = _getReportUrl(action, actualEnv, "html");

    if (isPreview) {
        if (actualEnv?.services?.dialog) {
            actualEnv.services.dialog.add(PreviewDialog, {
                title: action.name || _t("Preview"),
                url: pdfUrl,
                htmlUrl: htmlUrl,
            });
        } else {
            const viewerUrl = `/pdf_print_preview/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(pdfUrl)}`;
            window.open(viewerUrl, "_blank");
        }
    }

    if (isAutoPrint) {
        try {
            const pdf = window.open(pdfUrl);
            if (pdf) {
                pdf.print();
            }
        } catch (err) {
            console.warn("Auto-print popup blocked", err);
        }
    }

    return true;
}

pdfPrintPreview.execute = pdfPrintPreview;

registry
    .category("ir.actions.report handlers")
    .add("pdf_print_preview", pdfPrintPreview, { sequence: 10 });
