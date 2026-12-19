/* global document, location, window */

/* Copyright 2018 Tecnativa - Jairo Llopis
 * Copyright 2021 ITerra - Sergey Shebanin
 * Copyright 2023 Onestein - Anjeel Haria
 * Copyright 2023 Taras Shabaranskyi
 * License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl). */

import {Component, onWillStart, useState} from "@odoo/owl";
import {useBus, useService} from "@web/core/utils/hooks";
import {AppMenuItem} from "@dsl_web_responsive/components/apps_menu_item/apps_menu_item.esm";
import {AppsMenuSearchBar} from "@dsl_web_responsive/components/menu_searchbar/searchbar.esm";
import {NavBar} from "@web/webclient/navbar/navbar";
import {WebClient} from "@web/webclient/webclient";
import {browser} from "@web/core/browser/browser";
import {patch} from "@web/core/utils/patch";
import {router} from "@web/core/browser/router";
import {session} from "@web/session";
import {useHotkey} from "@web/core/hotkeys/hotkey_hook";
import {user} from "@web/core/user";
import {BurgerMenu} from "@web/webclient/burger_menu/burger_menu";

// Patch WebClient to show AppsMenu instead of default app
patch(WebClient.prototype, {
    setup() {
        super.setup();
        
        // Inject Custom Styles
        const navbarColor = session.apps_menu?.navbar_color || "#ffffff";
        const textColor = session.apps_menu?.text_color || "#4f4f4f";
        const appBgColor = session.apps_menu?.app_bg_color || "#ffffff";
        const bgImageUrl = session.apps_menu?.bg_image_url;
        const defaultTexture = "url('/dsl_web_responsive/static/src/img/apps-menu-dot-grid.svg')";
        
        let finalBgImage = `${defaultTexture}, ${appBgColor}`;
        let finalBgSize = "12px 12px, auto";
        let finalBgRepeat = "repeat, no-repeat";
        let finalBgPosition = "top left, center";
        if (bgImageUrl) {
            finalBgImage = `url('${bgImageUrl}')`;
            finalBgSize = "cover";
            finalBgRepeat = "no-repeat";
            finalBgPosition = "center";
        }
        
        // Determine if navbar is light based on brightness
        let r = 255, g = 255, b = 255;
        const hexMatch = navbarColor.match(/^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i);
        if (hexMatch) {
            r = parseInt(hexMatch[1], 16);
            g = parseInt(hexMatch[2], 16);
            b = parseInt(hexMatch[3], 16);
        } else if (navbarColor.length === 4 || navbarColor.length === 5) {
            const shortMatch = navbarColor.match(/^#?([a-f\d])([a-f\d])([a-f\d])$/i);
            if (shortMatch) {
                r = parseInt(shortMatch[1] + shortMatch[1], 16);
                g = parseInt(shortMatch[2] + shortMatch[2], 16);
                b = parseInt(shortMatch[3] + shortMatch[3], 16);
            }
        }
        const brightness = Math.round(((r * 299) + (g * 587) + (b * 114)) / 1000);
        const isLightNavbar = brightness > 125;
        
        const hoverBgColor = isLightNavbar ? "rgba(0, 0, 0, 0.06)" : "rgba(255, 255, 255, 0.12)";
        const activeBgColor = isLightNavbar ? "rgba(0, 0, 0, 0.1)" : "rgba(255, 255, 255, 0.18)";
        
        const textColorCSS = `
            :root {
                --NavBar-entry-color: ${textColor} !important;
                --NavBar-entry-color--hover: ${textColor} !important;
                --NavBar-entry-color--active: ${textColor} !important;
                --NavBar-brand-color: ${textColor} !important;
                --NavBar-entry-bg--hover: ${hoverBgColor} !important;
                --NavBar-entry-bg--active: ${activeBgColor} !important;
            }
            .o_main_navbar, .o_main_navbar a, .o_main_navbar button, .o_main_navbar i, .o_main_navbar span, .o_main_navbar .dropdown-toggle {
                color: ${textColor} !important;
            }
        `;

        const style = document.createElement("style");
        style.innerHTML = `
            :root {
                --app-menu-background: ${finalBgImage} !important;
                --app-menu-background-size: ${finalBgSize} !important;
                --app-menu-background-repeat: ${finalBgRepeat} !important;
                --app-menu-background-position: ${finalBgPosition} !important;
            }
            .o_grid_apps_menu[data-theme] {
                --app-menu-background: ${finalBgImage} !important;
                --app-menu-background-size: ${finalBgSize} !important;
                --app-menu-background-repeat: ${finalBgRepeat} !important;
                --app-menu-background-position: ${finalBgPosition} !important;
            }
            html body header.o_navbar, 
            html body nav.o_main_navbar {
                background: ${navbarColor} !important;
                background-color: ${navbarColor} !important;
                background-image: none !important;
                border-bottom: none !important;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
            }
            header.o_navbar .o_menu_sections,
            header.o_navbar .o_menu_systray,
            header.o_navbar .o_menu_brand,
            nav.o_main_navbar .o_menu_sections,
            nav.o_main_navbar .o_menu_systray,
            nav.o_main_navbar .o_menu_brand {
                background: transparent !important;
                background-color: transparent !important;
                background-image: none !important;
            }
            header.o_navbar .o_menu_sections .o_nav_entry,
            header.o_navbar .o_menu_sections .dropdown-toggle,
            nav.o_main_navbar .o_menu_sections > li > a,
            nav.o_main_navbar .o_menu_sections .o_nav_entry {
                background: transparent !important;
                background-color: transparent !important;
                border-radius: 6px !important;
                transition: background-color 0.2s ease, color 0.2s ease !important;
                border: none !important;
            }
            header.o_navbar .o_menu_sections .o_nav_entry,
            nav.o_main_navbar .o_menu_sections > li > a,
            nav.o_main_navbar .o_menu_sections .o_nav_entry {
                margin: 0 1px !important;
                padding: 4px 10px !important;
                line-height: 1.5 !important;
                align-self: center !important;
                height: auto !important;
            }
            header.o_navbar .o_menu_sections .o_nav_entry:hover,
            header.o_navbar .o_menu_sections .dropdown-toggle:hover,
            nav.o_main_navbar .o_menu_sections > li > a:hover,
            nav.o_main_navbar .o_menu_sections .o_nav_entry:hover {
                background-color: ${hoverBgColor} !important;
                background: ${hoverBgColor} !important;
            }
            header.o_navbar .o_menu_sections .o_nav_entry.active,
            header.o_navbar .o_menu_sections .dropdown-toggle.active,
            nav.o_main_navbar .o_menu_sections > li > a.active,
            nav.o_main_navbar .o_menu_sections .o_nav_entry.active {
                background-color: ${activeBgColor} !important;
                background: ${activeBgColor} !important;
            }
            ${textColorCSS}
        `;
        document.head.appendChild(style);

        useBus(this.env.bus, "APPS_MENU:STATE_CHANGED", ({detail: state}) => {
            document.body.classList.toggle("o_apps_menu_opened", state);
        });
        this.user = user;
        this.orm = useService("orm");
        onWillStart(async () => {
            try {
                if (this.user.userId) {
                    const is_redirect_home = await this.orm.searchRead(
                        "res.users",
                        [["id", "=", this.user.userId]],
                        ["is_redirect_home"]
                    );
                    user.updateContext({
                        is_redirect_to_home: is_redirect_home[0]?.is_redirect_home,
                    });
                }
            } catch (e) {
                console.warn("Could not fetch is_redirect_home:", e);
            }
        });
        this.redirect = false;
    },
    _loadDefaultApp() {
        if (user.context.is_redirect_to_home) {
            this.env.bus.trigger("APPS_MENU:STATE_CHANGED", true);
        } else {
            super._loadDefaultApp();
        }
    },
});

export class AppsMenu extends Component {
    setup() {
        super.setup();
        this.state = useState({open: false});
        this.theme = session.apps_menu.theme || "milk";
        this.menuService = useService("menu");
        browser.localStorage.setItem("redirect_menuId", "");
        if (user.context.is_redirect_to_home) {
            this.router = router;
            const menuId = Number(this.router.current.menu_id || 0);
            this.state = useState({open: menuId === 0});
        }
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.setOpenState(false);
        });
        this._setupKeyNavigation();
    }

    setOpenState(open_state) {
        this.state.open = open_state;
        this.env.bus.trigger("APPS_MENU:STATE_CHANGED", open_state);
    }

    /**
     * Setup navigation among app menus
     */
    _setupKeyNavigation() {
        const repeatable = {
            allowRepeat: true,
        };
        useHotkey(
            "ArrowRight",
            () => {
                this._onWindowKeydown("next");
            },
            repeatable
        );
        useHotkey(
            "ArrowLeft",
            () => {
                this._onWindowKeydown("prev");
            },
            repeatable
        );
        useHotkey(
            "ArrowDown",
            () => {
                this._onWindowKeydown("next");
            },
            repeatable
        );
        useHotkey(
            "ArrowUp",
            () => {
                this._onWindowKeydown("prev");
            },
            repeatable
        );
        useHotkey("Escape", () => {
            this.env.bus.trigger("ACTION_MANAGER:UI-UPDATED");
        });
    }

    _onWindowKeydown(direction) {
        const focusableInputElements = document.querySelectorAll(".o-app-menu-item");
        if (focusableInputElements.length) {
            const focusable = [...focusableInputElements];
            const index = focusable.indexOf(document.activeElement);
            let nextIndex = 0;
            if (direction === "prev" && index >= 0) {
                if (index > 0) {
                    nextIndex = index - 1;
                } else {
                    nextIndex = focusable.length - 1;
                }
            } else if (direction === "next") {
                if (index + 1 < focusable.length) {
                    nextIndex = index + 1;
                } else {
                    nextIndex = 0;
                }
            }
            focusableInputElements[nextIndex].focus();
        }
    }

    onMenuClick() {
        if (!user.context.is_redirect_to_home) {
            this.setOpenState(!this.state.open);
        } else {
            const redirect_menuId =
                browser.localStorage.getItem("redirect_menuId") || "";
            if (!redirect_menuId) {
                this.setOpenState(true);
            } else {
                this.setOpenState(!this.state.open);
            }
            const {href, hash} = location;
            const menuId = this.router.current.menu_id;
            if (menuId && menuId !== redirect_menuId) {
                browser.localStorage.setItem(
                    "redirect_menuId",
                    this.router.current.menu_id
                );
            }

            if (href.includes(hash)) {
                window.history.replaceState(null, "", href.replace(hash, ""));
            }
        }
    }
}

// Add this patch after the WebClient patch
patch(NavBar.prototype, {
    setup() {
        super.setup();

        useBus(this.env.bus, "APP_MENU:TOGGLE_SIDEBAR", () => {
            this._openAppMenuSidebar();
        });
    },

    openAppMenu() {
        this.env.bus.trigger("APP_MENU:OPEN_APP_MENU");
        this._closeAppMenuSidebar();
    },
});

Object.assign(AppsMenu, {
    template: "dsl_web_responsive.AppsMenu",
    props: {
        slots: {
            type: Object,
            optional: true,
        },
    },
});

Object.assign(NavBar.components, {AppsMenu, AppMenuItem, AppsMenuSearchBar});

// Add this patch after the WebClient patch
patch(BurgerMenu.prototype, {
    setup() {
        super.setup();
    },

    _openAppMenuSidebarMobile() {
        this.env.bus.trigger("APP_MENU:TOGGLE_SIDEBAR");
    },
});
