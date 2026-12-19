/**
 * DSL Smart Living Website — JavaScript
 * Loaded directly via <script> tag — no Odoo module system needed.
 * Handles: theme toggle, mobile sidebar, active nav, breadcrumb, animations
 */

document.addEventListener('DOMContentLoaded', function () {

    var html      = document.documentElement;
    var sidebar   = document.getElementById('slSidebar');
    var hamburger = document.getElementById('slHamburger');
    var pageTitle = document.getElementById('slPageTitle');
    var path      = window.location.pathname;

    // ── Active nav item via data-path ─────────────────────────
    var navItems = document.querySelectorAll('.sl-nav-item[data-path]');
    navItems.forEach(function (item) {
        var itemPath = item.getAttribute('data-path');
        if (itemPath && itemPath === path) {
            item.classList.add('active');
        }
    });

    // ── Breadcrumb page title ──────────────────────────────────
    var pathLabelMap = {
        '/':                                   'Overview',
        '/smart-living':                       'Overview',
        '/smart-living/about':                 'About Us',
        '/smart-living/hall':                  'Hall',
        '/smart-living/apartment':             'Apartment',
        '/smart-living/co-living':             'Co-Living',
        '/smart-living/corporate-housing':     'Corporate Housing',
        '/smart-living/hostel':                'Hostel',
        '/smart-living/hotel':                 'Hotel',
        '/smart-living/institutional-housing': 'Institutional Housing',
        '/smart-living/residential-township':  'Residential Township',
        '/smart-living/service-apartment':     'Service Apartment',
        '/smart-living/university-residence':  'University Residence',
        '/contactus':                          'Contact Us',
        '/events':                             'Events',
    };

    if (pageTitle) {
        pageTitle.textContent = pathLabelMap[path] || 'Smart Living';
    }

    // ── Theme Toggle ───────────────────────────────────────────
    var themeBtn  = document.getElementById('slThemeToggle');
    var iconMoon  = themeBtn ? themeBtn.querySelector('.sl-icon-moon') : null;
    var iconSun   = themeBtn ? themeBtn.querySelector('.sl-icon-sun')  : null;

    function applyTheme(isLight) {
        if (isLight) {
            html.classList.add('sl-light');
            if (iconMoon) iconMoon.style.display = 'none';
            if (iconSun)  iconSun.style.display  = 'block';
        } else {
            html.classList.remove('sl-light');
            if (iconMoon) iconMoon.style.display = 'block';
            if (iconSun)  iconSun.style.display  = 'none';
        }
    }

    // Restore saved preference
    var savedTheme = localStorage.getItem('sl-theme');
    applyTheme(savedTheme === 'light');

    if (themeBtn) {
        themeBtn.addEventListener('click', function () {
            var isLight = html.classList.contains('sl-light');
            applyTheme(!isLight);
            localStorage.setItem('sl-theme', !isLight ? 'light' : 'dark');
        });
    }

    // ── Mobile sidebar toggle ──────────────────────────────────
    if (hamburger && sidebar) {
        var overlay = document.createElement('div');
        overlay.className = 'sl-overlay';
        overlay.id = 'slOverlay';
        document.body.appendChild(overlay);

        hamburger.addEventListener('click', function () {
            sidebar.classList.toggle('sl-sidebar--open');
            overlay.classList.toggle('sl-overlay--visible');
        });

        overlay.addEventListener('click', function () {
            sidebar.classList.remove('sl-sidebar--open');
            overlay.classList.remove('sl-overlay--visible');
        });
    }

    // ── Login dropdown toggle ──────────────────────────────────
    var loginToggle = document.getElementById('slLoginToggle');
    var userMenu    = document.getElementById('slUserMenu');
    var dropdown    = document.getElementById('slLoginDropdown');

    if (loginToggle && userMenu && dropdown) {

        loginToggle.addEventListener('click', function (e) {
            e.stopPropagation();
            var isOpen = userMenu.classList.contains('open');
            userMenu.classList.toggle('open', !isOpen);
        });

        // Clicking inside dropdown keeps it open
        dropdown.addEventListener('click', function (e) {
            e.stopPropagation();
        });

        // Click outside closes it
        document.addEventListener('click', function () {
            userMenu.classList.remove('open');
        });
    }

    // ── Scroll-reveal animations ───────────────────────────────
    var revealEls = document.querySelectorAll(
        '.sl-facility-card, .sl-stat-card, .sl-mvv-card, ' +
        '.sl-team-card, .sl-action-item, .sl-big-stat'
    );

    if ('IntersectionObserver' in window) {
        var revealObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add('sl-visible');
                    revealObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08 });

        revealEls.forEach(function (el, i) {
            el.style.opacity = '0';
            el.style.transform = 'translateY(20px)';
            el.style.transition = 'opacity 0.5s ease ' + (i % 6 * 60) + 'ms, transform 0.5s ease ' + (i % 6 * 60) + 'ms';
            revealObserver.observe(el);
        });

        var styleEl = document.createElement('style');
        styleEl.textContent = '.sl-visible { opacity: 1 !important; transform: translateY(0) !important; }';
        document.head.appendChild(styleEl);
    } else {
        revealEls.forEach(function (el) { el.style.opacity = '1'; });
    }

    // ── Counter animation ──────────────────────────────────────
    function animateCounter(el) {
        var text = el.textContent.trim();
        var numMatch = text.match(/([\d.]+)/);
        if (!numMatch) return;
        var target   = parseFloat(numMatch[1]);
        var prefix   = text.slice(0, numMatch.index);
        var suffix   = text.slice(numMatch.index + numMatch[1].length);
        var duration = 1400;
        var startTime = null;

        function step(timestamp) {
            if (!startTime) startTime = timestamp;
            var elapsed  = timestamp - startTime;
            var progress = Math.min(elapsed / duration, 1);
            var eased    = 1 - Math.pow(1 - progress, 3);
            var current  = eased * target;
            el.textContent = prefix + (Number.isInteger(target) ? Math.round(current) : Math.round(current * 10) / 10) + suffix;
            if (progress < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
    }

    if ('IntersectionObserver' in window) {
        var counterObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    animateCounter(entry.target);
                    counterObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.5 });

        document.querySelectorAll('.sl-stat-number, .sl-big-num').forEach(function (el) {
            counterObserver.observe(el);
        });
    }

});

// ── Events Filter ──────────────────────────────────────────────
(function () {
    var filterBtns = document.querySelectorAll('.sl-ev-filter-btn');
    var cards = document.querySelectorAll('.sl-ev-card');
    if (!filterBtns.length) return;

    filterBtns.forEach(function (btn) {
        btn.addEventListener('click', function () {
            // Update active button
            filterBtns.forEach(function (b) { b.classList.remove('sl-ev-active'); });
            btn.classList.add('sl-ev-active');

            var filter = btn.getAttribute('data-filter');
            cards.forEach(function (card) {
                if (filter === 'all' || card.getAttribute('data-category') === filter) {
                    card.classList.remove('sl-ev-hidden');
                } else {
                    card.classList.add('sl-ev-hidden');
                }
            });
        });
    });
})();
