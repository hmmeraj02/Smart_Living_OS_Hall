/** @odoo-module **/

import { Component, useState, onWillStart, onWillDestroy } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class PreviewDialog extends Component {
    static template = "pdf_print_preview.PreviewDialog";
    static components = { Dialog };
    static props = {
        close: { type: Function, optional: true },
        title: { type: String, optional: true },
        url: { type: String, optional: true },
        htmlUrl: { type: String, optional: true },
        "*": true,
    };

    setup() {
        this.state = useState({
            isMaximized: false,
            loading: true,
            error: null,
            blobUrl: null,
            useHtmlFallback: false,
        });

        onWillStart(async () => {
            await this.loadPdf();
        });

        onWillDestroy(() => {
            if (this.state.blobUrl) {
                URL.revokeObjectURL(this.state.blobUrl);
                this.state.blobUrl = null;
            }
        });
    }

    get title() {
        return this.props.title || _t("Preview");
    }

    get dialogSize() {
        return this.state.isMaximized ? "fs" : "xl";
    }

    get maximizeIcon() {
        return this.state.isMaximized ? "fa fa-clone" : "fa fa-square-o";
    }

    get viewerUrl() {
        if (this.state.useHtmlFallback && this.props.htmlUrl) {
            return this.props.htmlUrl;
        }
        if (this.state.blobUrl) {
            return `/pdf_print_preview/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(this.state.blobUrl)}`;
        }
        return `/pdf_print_preview/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(this.props.url || "")}`;
    }

    get downloadFilename() {
        const raw = (this.props.title || "report").replace(/[/?%#&=]/g, "_").trim();
        return raw.toLowerCase().endsWith(".pdf") ? raw : `${raw}.pdf`;
    }

    async loadPdf() {
        if (!this.props.url) {
            this.state.loading = false;
            this.state.error = _t("No report URL specified.");
            return;
        }

        this.state.loading = true;
        this.state.error = null;
        this.state.useHtmlFallback = false;

        try {
            const response = await fetch(this.props.url, {
                credentials: "same-origin",
                headers: {
                    Accept: "application/pdf, text/html, */*",
                },
            });

            if (!response.ok) {
                throw new Error(
                    `Server returned HTTP ${response.status} (${response.statusText || "Error"})`
                );
            }

            const contentType = response.headers.get("content-type") || "";
            if (contentType.includes("text/html")) {
                const text = await response.text();
                if (text.includes("login") || text.includes("Database")) {
                    throw new Error(_t("Session expired. Please reload the page."));
                }
                // Server returned an HTML error page or fallback
                throw new Error(
                    _t("Server returned HTML content instead of PDF. You can view the report in HTML mode.")
                );
            }

            const blob = await response.blob();
            if (!blob || blob.size === 0) {
                throw new Error(_t("Generated PDF is empty (0 bytes)."));
            }

            const pdfBlob = new Blob([blob], { type: "application/pdf" });
            if (this.state.blobUrl) {
                URL.revokeObjectURL(this.state.blobUrl);
            }
            this.state.blobUrl = URL.createObjectURL(pdfBlob);
        } catch (err) {
            console.error("PDF Preview load error:", err);
            this.state.error = err.message || _t("Could not load report preview.");
        } finally {
            this.state.loading = false;
        }
    }

    switchToHtml() {
        this.state.useHtmlFallback = true;
        this.state.error = null;
    }

    switchToPdf() {
        this.state.useHtmlFallback = false;
        if (!this.state.blobUrl) {
            this.loadPdf();
        }
    }

    toggleMaximize() {
        this.state.isMaximized = !this.state.isMaximized;
    }

    printPdf() {
        try {
            const iframe = document.querySelector(".o_preview_pdfjs iframe");
            if (iframe && iframe.contentWindow) {
                iframe.contentWindow.focus();
                iframe.contentWindow.print();
                return;
            }
        } catch (e) {
            // Fallback if blocked
        }

        const targetUrl = this.state.blobUrl || this.props.url;
        if (targetUrl) {
            const printWin = window.open(targetUrl, "_blank");
            if (printWin) {
                try {
                    printWin.print();
                } catch (err) {
                    // Ignore popup print error
                }
            }
        }
    }

    downloadPdf() {
        const targetUrl = this.state.blobUrl || this.props.url;
        if (!targetUrl) return;

        const a = document.createElement("a");
        a.href = targetUrl;
        a.download = this.downloadFilename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    }
}
