/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { router } from "@web/core/browser/router";
import { session } from "@web/session";

const backendPrefix = session.dsl_backend_url_prefix || "";
const backendRootPattern = /^\/(?:odoo|scoped_app)(?=\/|$)/;

function addBackendPrefix(path) {
    const backendRoot = path.match(backendRootPattern);
    if (!backendPrefix || !backendRoot) {
        return path;
    }
    // Keep the action/menu path and query string.  Dropping this suffix makes
    // a browser refresh reopen the backend home screen instead of the current
    // page (for example, /odoo/action-123 becomes /dsl/<token>/action-123).
    return `${backendPrefix}${path.slice(backendRoot[0].length)}`;
}

function getDecodedBackendUrl(urlObj) {
    const isBackendUrl =
        urlObj.pathname === backendPrefix || urlObj.pathname.startsWith(`${backendPrefix}/`);
    if (!backendPrefix || !isBackendUrl) {
        return urlObj;
    }
    const normalizedUrl = new URL(urlObj.href);
    // Restore the suffix before Odoo's router parses it into its action state.
    normalizedUrl.pathname = `/odoo${urlObj.pathname.slice(backendPrefix.length)}`;
    return normalizedUrl;
}

if (backendPrefix) {
    const originalStateToUrl = router.stateToUrl.bind(router);
    const originalUrlToState = router.urlToState.bind(router);

    router.stateToUrl = (state) => addBackendPrefix(originalStateToUrl(state));
    router.urlToState = (urlObj) => {
        return originalUrlToState(getDecodedBackendUrl(urlObj));
    };

    const currentPath = browser.location.pathname;
    if (
        backendRootPattern.test(currentPath) ||
        currentPath === backendPrefix ||
        currentPath.startsWith(`${backendPrefix}/`)
    ) {
        const currentState = router.urlToState(new URL(browser.location.href));
        router.replaceState(currentState, { replace: true, sync: true });
    }
}
