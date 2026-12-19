// Venue booking form — dynamic dropdowns + room preview panel
// Plain IIFE — no @odoo-module directive needed for portal pages.

(function () {
    'use strict';

    function initVenueForm() {
        var slSelect = document.getElementById('venue_sl_id');
        var levelSelect = document.getElementById('venue_level_id');
        var roomSelect = document.getElementById('venue_room_id');
        var previewPanel = document.getElementById('venue_room_preview');

        if (!slSelect) return;

        // ── JSON-RPC helper ──────────────────────────────────────────
        function rpc(url, params) {
            return fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ jsonrpc: '2.0', method: 'call', id: 1, params: params }),
            })
                .then(function (r) { return r.json(); })
                .then(function (r) { return r.result || null; });
        }

        // ── Select helpers ───────────────────────────────────────────
        function clearSelect(sel, placeholder) {
            sel.innerHTML = '<option value="">' + placeholder + '</option>';
            sel.disabled = true;
        }

        function populateSelect(sel, items, placeholder) {
            sel.innerHTML = '<option value="">' + placeholder + '</option>';
            items.forEach(function (item) {
                var opt = document.createElement('option');
                opt.value = item.id;
                opt.textContent = item.name;
                sel.appendChild(opt);
            });
            sel.disabled = (items.length === 0);
        }

        // ── Room preview panel ───────────────────────────────────────
        function hidePreview() {
            if (previewPanel) previewPanel.style.display = 'none';
        }

        function showRoomPreview(info) {
            if (!previewPanel || !info) return;

            var hasImages = info.cover || (info.gallery && info.gallery.length > 0);
            var hasContent = hasImages || info.note || info.capacity;
            if (!hasContent) { hidePreview(); return; }

            var html = '';

            // ── Image gallery ──
            var allImages = [];
            if (info.cover) allImages.push({ url: info.cover, caption: info.name });
            if (info.gallery) info.gallery.forEach(function (g) { allImages.push(g); });

            if (allImages.length > 0) {
                html += '<div style="display:flex;gap:10px;overflow-x:auto;padding-bottom:6px;margin-bottom:16px;">';
                allImages.forEach(function (img, idx) {
                    html += '<div style="flex-shrink:0;position:relative;">';
                    html += '<img src="' + img.url + '" alt="' + (img.caption || '') + '" '
                        + 'style="height:140px;width:auto;border-radius:10px;object-fit:cover;'
                        + 'border:2px solid ' + (idx === 0 ? '#2563eb' : '#e5e7eb') + ';cursor:pointer;" '
                        + 'onclick="openImgModal(\'' + img.url + '\')" />';
                    if (img.caption) {
                        html += '<div style="position:absolute;bottom:0;left:0;right:0;background:rgba(0,0,0,.5);'
                            + 'color:#fff;font-size:10px;padding:3px 6px;border-radius:0 0 10px 10px;">'
                            + img.caption + '</div>';
                    }
                    html += '</div>';
                });
                html += '</div>';
            }

            // ── Info row (capacity + note) ──
            var metaHtml = '';
            if (info.capacity) {
                metaHtml += '<span style="display:inline-flex;align-items:center;gap:4px;'
                    + 'background:#eff6ff;border:1px solid #bfdbfe;border-radius:20px;'
                    + 'padding:3px 12px;font-size:12px;font-weight:700;color:#1d4ed8;">'
                    + '<i class="fa fa-users"></i> Capacity: ' + info.capacity + '</span> ';
            }
            if (metaHtml) {
                html += '<div style="margin-bottom:12px;">' + metaHtml + '</div>';
            }

            if (info.note) {
                html += '<div style="background:#f9fafb;border-left:3px solid #2563eb;'
                    + 'border-radius:0 8px 8px 0;padding:10px 14px;'
                    + 'font-size:13px;color:#374151;line-height:1.7;white-space:pre-wrap;">'
                    + '<span style="font-size:11px;font-weight:700;color:#6b7280;'
                    + 'text-transform:uppercase;letter-spacing:.4px;display:block;margin-bottom:4px;">'
                    + 'Description</span>'
                    + escapeHtml(info.note)
                    + '</div>';
            }

            previewPanel.innerHTML =
                '<div style="display:flex;align-items:center;gap:10px;margin-bottom:14px;padding-bottom:12px;border-bottom:1px solid #f3f4f6;">'
                + '<div style="width:32px;height:32px;border-radius:8px;background:linear-gradient(135deg,#1e3a5f,#2563eb);'
                + 'display:flex;align-items:center;justify-content:center;flex-shrink:0;">'
                + '<i class="fa fa-building-o" style="color:#fff;font-size:14px;"></i></div>'
                + '<span style="font-size:14px;font-weight:700;color:#1f2937;">' + escapeHtml(info.name) + '</span>'
                + '</div>'
                + html;

            previewPanel.style.display = 'block';
        }

        function escapeHtml(str) {
            return String(str)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;');
        }

        // ── SL changed → reload levels, clear rooms, hide preview ────
        slSelect.addEventListener('change', function () {
            clearSelect(levelSelect, '— Select Level —');
            clearSelect(roomSelect, '— Select Room —');
            hidePreview();
            var slId = slSelect.value;
            if (!slId) return;
            rpc('/my/sl/venue/get_levels', { sl_id: slId }).then(function (levels) {
                if (!levels) return;
                populateSelect(levelSelect, levels, '— Select Level —');
                if (levels.length === 1) {
                    levelSelect.value = levels[0].id;
                    levelSelect.dispatchEvent(new Event('change'));
                }
            });
        });

        // ── Level changed → reload rooms, hide preview ───────────────
        levelSelect.addEventListener('change', function () {
            clearSelect(roomSelect, '— Select Room —');
            hidePreview();
            var slId = slSelect.value;
            var levelId = levelSelect.value;
            if (!slId) return;
            rpc('/my/sl/venue/get_rooms', { sl_id: slId, level_id: levelId || null }).then(function (rooms) {
                if (!rooms) return;
                populateSelect(roomSelect, rooms, '— Select Room —');
                if (rooms.length === 1) {
                    roomSelect.value = rooms[0].id;
                    roomSelect.dispatchEvent(new Event('change'));
                }
            });
        });

        // ── Room changed → load preview ──────────────────────────────
        roomSelect.addEventListener('change', function () {
            hidePreview();
            var roomId = roomSelect.value;
            if (!roomId) return;
            rpc('/my/sl/venue/get_room_info', { room_id: roomId }).then(function (info) {
                showRoomPreview(info);
            });
        });
    }

    // Global: open image in full-screen modal
    window.openImgModal = function (url) {
        var overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:9999;'
            + 'display:flex;align-items:center;justify-content:center;cursor:zoom-out;';
        var img = document.createElement('img');
        img.src = url;
        img.style.cssText = 'max-width:90vw;max-height:90vh;border-radius:12px;box-shadow:0 20px 60px rgba(0,0,0,.5);';
        overlay.appendChild(img);
        overlay.addEventListener('click', function () { document.body.removeChild(overlay); });
        document.body.appendChild(overlay);
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initVenueForm);
    } else {
        initVenueForm();
    }
})();
