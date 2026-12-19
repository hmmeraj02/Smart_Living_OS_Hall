/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { Many2ManyBinaryField } from "@web/views/fields/many2many_binary/many2many_binary_field";

export class AttachmentPreviewDialog extends Component {
    static template = "dsl_hr_holidays_approval.AttachmentPreviewDialog";
    static components = { Dialog };
    static props = {
        close: { type: Function, optional: true },
        files: { type: Array },
        startIndex: { type: Number, optional: true },
        "*": true,
    };

    setup() {
        this.state = useState({
            index: this.props.startIndex || 0,
            isMaximized: false,
            scale: 1,
            angle: 0,
        });
    }

    get currentFile() {
        return this.props.files[this.state.index] || {};
    }

    get title() {
        return this.currentFile.name || _t("Supporting Document Preview");
    }

    get dialogSize() {
        return this.state.isMaximized ? "fs" : "xl";
    }

    get bodyClass() {
        return `o_dsl_attachment_preview_dialog_body p-0 ${
            this.state.isMaximized ? "o_dsl_maximized" : ""
        }`;
    }

    get extension() {
        const name = this.currentFile.name || "";
        const parts = name.split(".");
        return parts.length > 1 ? parts.pop().toLowerCase() : "";
    }

    get effectiveMimetype() {
        const mime = (this.currentFile.mimetype || "").toLowerCase();
        if (mime && mime !== "application/octet-stream") {
            return mime;
        }
        const extMap = {
            pdf: "application/pdf",
            png: "image/png",
            jpg: "image/jpeg",
            jpeg: "image/jpeg",
            gif: "image/gif",
            webp: "image/webp",
            bmp: "image/bmp",
            svg: "image/svg+xml",
            txt: "text/plain",
            mp4: "video/mp4",
            webm: "video/webm",
        };
        return extMap[this.extension] || mime;
    }

    get isPdf() {
        return (
            this.effectiveMimetype.startsWith("application/pdf") ||
            this.extension === "pdf"
        );
    }

    get isImage() {
        return (
            this.effectiveMimetype.startsWith("image/") ||
            ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"].includes(this.extension)
        );
    }

    get isVideo() {
        return (
            this.effectiveMimetype.startsWith("video/") ||
            this.effectiveMimetype.startsWith("audio/") ||
            ["mp4", "webm", "ogg", "mp3"].includes(this.extension)
        );
    }

    get contentUrl() {
        const file = this.currentFile;
        if (!file.id) {
            return "";
        }
        return `/web/content/${file.id}?filename=${encodeURIComponent(file.name || "document")}`;
    }

    get imageUrl() {
        const file = this.currentFile;
        if (!file.id) {
            return "";
        }
        return `/web/image/${file.id}?filename=${encodeURIComponent(file.name || "image")}`;
    }

    get pdfViewerUrl() {
        const file = this.currentFile;
        if (!file.id) {
            return "";
        }
        const fileRoute = `/web/content/${file.id}?filename=${encodeURIComponent(
            file.name || "document.pdf"
        )}`;
        return `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(
            fileRoute
        )}#pagemode=none`;
    }

    get zoomPercent() {
        return Math.round(this.state.scale * 100);
    }

    get imageStyle() {
        return `transform: scale(${this.state.scale}) rotate(${this.state.angle}deg); transition: transform 0.15s ease;`;
    }

    toggleMaximize() {
        this.state.isMaximized = !this.state.isMaximized;
    }

    zoomIn() {
        this.state.scale = Math.min(4, +(this.state.scale + 0.25).toFixed(2));
    }

    zoomOut() {
        this.state.scale = Math.max(0.25, +(this.state.scale - 0.25).toFixed(2));
    }

    resetZoom() {
        this.state.scale = 1;
        this.state.angle = 0;
    }

    rotate() {
        this.state.angle = (this.state.angle + 90) % 360;
    }

    onWheelImage(ev) {
        if (ev.deltaY < 0) {
            this.zoomIn();
        } else {
            this.zoomOut();
        }
    }

    previousFile() {
        const total = this.props.files.length;
        if (total > 1) {
            this.state.index = (this.state.index - 1 + total) % total;
            this.resetZoom();
        }
    }

    nextFile() {
        const total = this.props.files.length;
        if (total > 1) {
            this.state.index = (this.state.index + 1) % total;
            this.resetZoom();
        }
    }

    onPdfIframeLoad(ev) {
        try {
            const iframeDoc =
                ev.target.contentDocument || ev.target.contentWindow?.document;
            if (iframeDoc && iframeDoc.head) {
                const style = iframeDoc.createElement("style");
                style.textContent = `
                    #downloadButton,
                    #secondaryDownload,
                    #secondaryOpenFile,
                    #editorModeButtons,
                    #editorModeSeparator {
                        display: none !important;
                    }
                `;
                iframeDoc.head.appendChild(style);
            }
        } catch {
            // Ignore iframe access restrictions if any
        }
    }
}

patch(Many2ManyBinaryField.prototype, {
    setup() {
        super.setup(...arguments);
        this.dialog = useService("dialog");
    },

    getUrl(id) {
        return "/web/content/" + id;
    },

    onFilePreview(file, ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        const files = this.files;
        const startIndex = Math.max(
            0,
            files.findIndex((f) => f.id === file.id)
        );
        this.dialog.add(AttachmentPreviewDialog, {
            files,
            startIndex,
        });
    },
});

registry.category("actions").add("dsl_hr_holidays_document_preview", (env, action) => {
    const files = action.params?.files || [];
    if (files.length) {
        env.services.dialog.add(AttachmentPreviewDialog, {
            files,
            startIndex: 0,
        });
    } else {
        env.services.notification.add(_t("No supporting documents found to preview."), {
            type: "info",
        });
    }
});

