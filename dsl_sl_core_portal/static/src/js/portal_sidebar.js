/** @odoo-module **/
/**
 * dsl_sl_core_portal - Mobile sidebar toggle & portal header interactions
 *
 * Controls off-canvas mobile drawer navigation, overlay dismiss, and
 * profile dropdown toggling for the Creative International Hall Portal.
 */

(function () {
    "use strict";

    function initPortalInteractions() {
        var toggleBtns = document.querySelectorAll(".sidebar-toggle-btn, .ci-mobile-toggle-btn, .sidebar-close-btn");
        var overlays   = document.querySelectorAll(".sidebar-overlay");
        var sidebars   = document.querySelectorAll(".sl-portal-sidebar");
        var wrappers   = document.querySelectorAll(".sl-portal-wrapper");

        function openSidebar() {
            sidebars.forEach(function(s) { s.classList.add("sidebar-open"); });
            overlays.forEach(function(o) { o.classList.add("sidebar-open"); });
            wrappers.forEach(function(w) { w.classList.add("sidebar-open"); });
            document.body.classList.add("sl-sidebar-active");
        }

        function closeSidebar() {
            sidebars.forEach(function(s) { s.classList.remove("sidebar-open"); });
            overlays.forEach(function(o) { o.classList.remove("sidebar-open"); });
            wrappers.forEach(function(w) { w.classList.remove("sidebar-open"); });
            document.body.classList.remove("sl-sidebar-active");
        }

        function isOpen() {
            return sidebars.length > 0 && sidebars[0].classList.contains("sidebar-open");
        }

        toggleBtns.forEach(function(btn) {
            btn.addEventListener("click", function(e) {
                e.stopPropagation();
                isOpen() ? closeSidebar() : openSidebar();
            });
        });

        overlays.forEach(function(overlay) {
            overlay.addEventListener("click", closeSidebar);
        });

        sidebars.forEach(function(sidebar) {
            sidebar.querySelectorAll("a").forEach(function(link) {
                link.addEventListener("click", function() {
                    if (window.innerWidth <= 992) closeSidebar();
                });
            });
        });

        // ── Standalone User Profile Accordion Dropdown ──
        function getUserDropdownElements() {
            return {
                btn: document.getElementById("portalUserDropdown") || document.querySelector(".ci-user-dropdown-btn"),
                menu: document.querySelector(".ci-user-dropdown-menu"),
                wrap: document.querySelector(".ci-header-user")
            };
        }

        function closeUserDropdown() {
            var els = getUserDropdownElements();
            if (els.menu) els.menu.classList.remove("show");
            if (els.wrap) els.wrap.classList.remove("show");
            if (els.btn) els.btn.setAttribute("aria-expanded", "false");
        }

        function openUserDropdown() {
            var els = getUserDropdownElements();
            if (els.menu) els.menu.classList.add("show");
            if (els.wrap) els.wrap.classList.add("show");
            if (els.btn) els.btn.setAttribute("aria-expanded", "true");
        }

        function toggleUserDropdown() {
            var els = getUserDropdownElements();
            var isOpen = (els.menu && els.menu.classList.contains("show")) ||
                         (els.wrap && els.wrap.classList.contains("show")) ||
                         (els.btn && els.btn.getAttribute("aria-expanded") === "true");
            if (isOpen) {
                closeUserDropdown();
            } else {
                openUserDropdown();
            }
        }

        // Accordion click toggle and outside dismiss handler
        document.addEventListener("click", function (e) {
            var els = getUserDropdownElements();
            var clickedBtn = e.target.closest("#portalUserDropdown, .ci-user-dropdown-btn");

            if (clickedBtn) {
                e.preventDefault();
                e.stopPropagation();
                toggleUserDropdown();
                return;
            }

            // Outside click closes dropdown
            if (els.menu && els.menu.classList.contains("show")) {
                if (!els.menu.contains(e.target)) {
                    closeUserDropdown();
                }
            }
        });

        // ── Ensure Payment Modal Opens & is Vertically Centered ──
        function getModalConstructor() {
            if (typeof window.Modal === "function") {
                return window.Modal;
            }
            if (window.bootstrap && typeof window.bootstrap.Modal === "function") {
                return window.bootstrap.Modal;
            }
            return null;
        }

        function showPaymentModal() {
            var payModal = document.getElementById("pay_with");
            if (!payModal) return;

            // Ensure centered class is applied to dialog
            var dialog = payModal.querySelector(".modal-dialog");
            if (dialog && !dialog.classList.contains("modal-dialog-centered")) {
                dialog.classList.add("modal-dialog-centered");
            }

            // Move modal to body if inside nested container to prevent clipping & backdrop stacking issues
            if (payModal.parentElement && payModal.parentElement !== document.body) {
                document.body.appendChild(payModal);
            }

            var ModalClass = getModalConstructor();
            if (ModalClass) {
                var modalInst = ModalClass.getOrCreateInstance(payModal);
                modalInst.show();
                return;
            }

            if (window.jQuery && typeof window.jQuery(payModal).modal === "function") {
                window.jQuery(payModal).modal("show");
                return;
            }

            // Fallback manual display
            payModal.classList.add("show");
            payModal.style.display = "block";
            payModal.removeAttribute("aria-hidden");
            payModal.setAttribute("aria-modal", "true");
            document.body.classList.add("modal-open");

            var backdrop = document.querySelector(".modal-backdrop");
            if (!backdrop) {
                backdrop = document.createElement("div");
                backdrop.className = "modal-backdrop fade show";
                document.body.appendChild(backdrop);
            }
        }

        function hidePaymentModal() {
            var payModal = document.getElementById("pay_with");
            if (!payModal) return;

            var ModalClass = getModalConstructor();
            if (ModalClass) {
                var modalInst = ModalClass.getInstance(payModal);
                if (modalInst) {
                    modalInst.hide();
                    return;
                }
            }

            if (window.jQuery && typeof window.jQuery(payModal).modal === "function") {
                window.jQuery(payModal).modal("hide");
                return;
            }

            // Fallback manual hide
            payModal.classList.remove("show");
            payModal.style.display = "none";
            payModal.setAttribute("aria-hidden", "true");
            payModal.removeAttribute("aria-modal");
            document.body.classList.remove("modal-open");

            var backdrop = document.querySelector(".modal-backdrop");
            if (backdrop) {
                backdrop.remove();
            }
        }

        // Global delegation for opening and dismissing pay modal
        document.addEventListener("click", function (e) {
            var payBtn = e.target.closest(".ci-pay-cta-btn, [data-bs-target='#pay_with'], a[href='#pay_with']");
            if (payBtn) {
                e.preventDefault();
                e.stopPropagation();
                showPaymentModal();
                return;
            }

            var dismissBtn = e.target.closest("#pay_with [data-bs-dismiss='modal'], #pay_with .btn-close");
            if (dismissBtn) {
                e.preventDefault();
                hidePaymentModal();
                return;
            }

            var payModal = document.getElementById("pay_with");
            if (payModal && e.target === payModal) {
                hidePaymentModal();
                return;
            }
        });

        document.addEventListener("keydown", function(e) {
            if (e.key === "Escape") {
                if (isOpen()) closeSidebar();
                closeUserDropdown();
                hidePaymentModal();
            }
        });

        document.addEventListener("show.bs.modal", function (e) {
            if (e.target && (e.target.id === "pay_with" || (e.target.closest && e.target.closest("#portal_pay")))) {
                var dialog = e.target.querySelector(".modal-dialog");
                if (dialog && !dialog.classList.contains("modal-dialog-centered")) {
                    dialog.classList.add("modal-dialog-centered");
                }
            }
        });

    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initPortalInteractions);
    } else {
        initPortalInteractions();
    }
})();
