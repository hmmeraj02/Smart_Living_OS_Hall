/** @odoo-module **/

const ready = (callback) => {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", callback, { once: true });
    } else {
        callback();
    }
};

ready(() => {
    const header = document.querySelector(".ci-site-header");
    const menuToggle = document.querySelector(".ci-menu-toggle");
    const menuWrap = document.querySelector(".ci-menu-wrap");
    const searchPanel = document.querySelector(".ci-search-panel");
    const searchToggle = document.querySelector(".ci-search-toggle");
    const searchClose = document.querySelector(".ci-search-close");
    const searchInput = document.querySelector("#ci-global-search");
    const userMenu = document.querySelector(".ci-user-menu");
    const userToggle = userMenu?.querySelector(".ci-user-toggle");

    const setUserMenu = (open) => {
        if (!userMenu || !userToggle) return;
        userMenu.classList.toggle("is-open", open);
        userToggle.setAttribute("aria-expanded", open ? "true" : "false");
    };

    userToggle?.addEventListener("click", (event) => {
        event.stopPropagation();
        setUserMenu(!userMenu.classList.contains("is-open"));
    });

    document.addEventListener("click", (event) => {
        if (userMenu && !userMenu.contains(event.target)) setUserMenu(false);
    });

    const setMenu = (open) => {
        if (!menuToggle || !menuWrap) return;
        menuToggle.setAttribute("aria-expanded", open ? "true" : "false");
        menuWrap.classList.toggle("is-open", open);
        document.body.classList.toggle("ci-menu-open", open);
    };

    menuToggle?.addEventListener("click", () => {
        const open = menuToggle.getAttribute("aria-expanded") !== "true";
        setMenu(open);
    });

    document.querySelectorAll(".ci-has-submenu > a").forEach((link) => {
        link.addEventListener("click", (event) => {
            if (window.innerWidth >= 992) return;
            const item = link.closest(".ci-has-submenu");
            if (!item.classList.contains("is-open")) {
                event.preventDefault();
                document.querySelectorAll(".ci-has-submenu.is-open").forEach((other) => {
                    if (other !== item) other.classList.remove("is-open");
                });
                item.classList.add("is-open");
            }
        });
    });

    const setSearch = (open) => {
        if (!searchPanel) return;
        searchPanel.classList.toggle("is-open", open);
        searchPanel.setAttribute("aria-hidden", open ? "false" : "true");
        if (open) {
            window.setTimeout(() => searchInput?.focus(), 100);
        }
    };

    searchToggle?.addEventListener("click", () => setSearch(true));
    searchClose?.addEventListener("click", () => setSearch(false));

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            setSearch(false);
            setMenu(false);
            setUserMenu(false);
        }
    });

    window.addEventListener("resize", () => {
        if (window.innerWidth >= 992) setMenu(false);
    });

    const themeToggle = document.querySelector(".ci-theme-toggle");
    const backToTopBtn = document.querySelector("#ci-back-to-top");

    const getStoredTheme = () => {
        try {
            return localStorage.getItem("ci_theme");
        } catch (e) {
            return null;
        }
    };

    const setStoredTheme = (theme) => {
        try {
            localStorage.setItem("ci_theme", theme);
        } catch (e) {}
    };

    const applyTheme = (theme) => {
        const isDark = theme === "dark";
        document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
        document.documentElement.setAttribute("data-bs-theme", isDark ? "dark" : "light");
        if (themeToggle) {
            themeToggle.setAttribute("title", isDark ? "Switch to light theme" : "Switch to dark theme");
            themeToggle.setAttribute("aria-label", isDark ? "Switch to light theme" : "Switch to dark theme");
        }
    };

    const initTheme = () => {
        const saved = getStoredTheme();
        if (saved === "dark") {
            applyTheme("dark");
        } else {
            applyTheme("light");
        }
    };

    initTheme();

    themeToggle?.addEventListener("click", () => {
        const currentTheme = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
        const nextTheme = currentTheme === "dark" ? "light" : "dark";
        setStoredTheme(nextTheme);
        applyTheme(nextTheme);
    });

    const updateBackToTop = () => {
        if (!backToTopBtn) return;
        backToTopBtn.classList.toggle("is-visible", window.scrollY > 250);
    };

    backToTopBtn?.addEventListener("click", () => {
        window.scrollTo({ top: 0, behavior: "smooth" });
    });

    const updateHeader = () => {
        header?.classList.toggle("is-scrolled", window.scrollY > 18);
    };

    const onScroll = () => {
        updateHeader();
        updateBackToTop();
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });

    document.querySelectorAll(".ci-faq-item").forEach((item) => {
        item.addEventListener("toggle", () => {
            const icon = item.querySelector("summary i");
            if (icon) {
                icon.classList.toggle("fa-plus", !item.open);
                icon.classList.toggle("fa-minus", item.open);
            }
        });
    });

    const observer = "IntersectionObserver" in window
        ? new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("ci-visible");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08 })
        : null;

    if (observer && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        document.querySelectorAll(".ci-service-card, .ci-info-card, .ci-audience-card, .ci-notice-card, .ci-process-item").forEach((el) => {
            el.classList.add("ci-reveal");
            observer.observe(el);
        });
    }

    // Password visibility toggle
    document.querySelectorAll(".ci-password-toggle").forEach((btn) => {
        if (btn.hasAttribute("onclick")) {
            return;
        }
        btn.addEventListener("click", () => {
            const input = document.getElementById("password") || btn.closest(".ci-password-group")?.querySelector("input");
            const icon = btn.querySelector("i");
            if (!input) return;
            const isPassword = input.type === "password";
            input.type = isPassword ? "text" : "password";
            btn.setAttribute("aria-label", isPassword ? "Hide password" : "Show password");
            btn.setAttribute("title", isPassword ? "Hide password" : "Show password");
            if (icon) {
                icon.className = isPassword ? "fa fa-eye-slash" : "fa fa-eye";
            }
        });
    });
});
