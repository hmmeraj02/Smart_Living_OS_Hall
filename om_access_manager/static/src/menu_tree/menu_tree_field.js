import { Component, onWillStart, useState } from "@odoo/owl";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { _t } from "@web/core/l10n/translation";
import { x2ManyCommands } from "@web/core/orm_service";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useRecordObserver } from "@web/model/relational_model/utils";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { MenuPanel } from "./menu_panel";

const MODEL = "om.access.profile";

/** Odoo 18 keeps applyCommands private: do what its linkTo() does, with a list of commands. */
function applyCommands(list, commands) {
    return list.model.mutex.exec(async () => {
        await list._applyCommands(commands);
        await list._onUpdate();
    });
}

/**
 * The Menus & Apps tab: the real menu tree of the database, where a profile is
 * configured. A ticked menu is shown, an unticked one is hidden with its whole
 * branch; clicking a menu opens its settings beside the tree (MenuPanel).
 *
 * The field stays a plain many2many of the hidden menus, and only the topmost
 * hidden menu of a branch is kept in it: the engine hides the children of a
 * hidden menu on its own. The panel writes its changes through the server.
 *
 * Under a menu that opens data come the reports and Action menu entries of
 * that data, each with its box: they are hidden through the server too.
 */
export class MenuTreeField extends Component {
    static template = "om_access_manager.MenuTreeField";
    static components = { CheckBox, MenuPanel };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            expanded: {},
            filterToggles: {}, // while filtering: the branches clicked away from their default
            search: "",
            filter: "all", // "all" | "open" | "restricted"
            selected: null,
            panel: null,
            tree: { menu_rules: {}, models: {}, apps: {}, hidden_prints: [] },
            busy: false,
            appAccess: {},
        });
        // The apps the users can open: on a profile they follow its users, on a
        // User Role its Access Rights (the role's groups), saved or not.
        this.accessKey = null;
        this.accessSeq = 0;
        // apps ticked on this role since the last save: {menuId: {field, previous}}
        this.roleGrants = {};
        useRecordObserver((record) => {
            if (this.isRole) {
                if (!record.dirty) {
                    this.roleGrants = {};
                }
                const groupIds = this.roleGroupIds(record);
                const key = groupIds.join(",");
                if (key !== this.accessKey) {
                    this.accessKey = key;
                    return this.loadAppAccess([], groupIds);
                }
                return;
            }
            const users = record.data.user_ids;
            const key = users ? users.currentIds.join(",") : "";
            if (key !== this.accessKey) {
                this.accessKey = key;
                return this.loadAppAccess(users ? users.currentIds : []);
            }
        });
        this.menus = {};
        this.children = {};
        this.roots = [];
        onWillStart(async () => {
            const menus = await this.orm.call(MODEL, "om_menu_tree", []);
            for (const menu of menus) {
                this.menus[menu.id] = menu;
                (this.children[menu.parent_id] ||= []).push(menu.id);
            }
            this.roots = menus.filter((menu) => !menu.parent_id).map((menu) => menu.id);
            this.prints = await this.orm.call(MODEL, "om_tree_prints", []);
            await this.loadTreeState();
        });
    }

    get record() {
        return this.props.record;
    }

    /** On a User Role, the Access Rights tab is the one source of the
     * groups: the tree reads and writes them, not the profile's groups. */
    get isRole() {
        return this.record.resModel === "security.role";
    }

    /** The groups set on the Access Rights tab of a role, saved or not: its
     * in_group_X boxes and sel_groups_X selections. */
    roleGroupIds(record = this.record) {
        const ids = new Set();
        for (const [name, value] of Object.entries(record.data)) {
            if (name.startsWith("in_group_")) {
                if (value) {
                    ids.add(parseInt(name.slice("in_group_".length), 10));
                }
            } else if (name.startsWith("sel_groups_") && value) {
                ids.add(Number(Array.isArray(value) ? value[0] : value));
            }
        }
        return [...ids].filter((id) => Number.isInteger(id)).sort((a, b) => a - b);
    }

    get profileId() {
        if (this.record.resModel === "security.role") {
            const rel = this.record.data.access_profile_id;
            return (Array.isArray(rel) ? rel[0] : rel?.id) || null;
        }
        return this.record.resId;
    }

    get hiddenIds() {
        return new Set(this.record.data[this.props.name]?.currentIds || []);
    }

    async loadTreeState() {
        const resId = this.profileId;
        this.state.tree = resId
            ? await this.orm.call(MODEL, "om_tree_state", [[resId]])
            : { menu_rules: {}, models: {}, apps: {}, hidden_prints: [] };
    }

    async loadAppAccess(userIds, groupIds = null) {
        const ids = this.profileId ? [this.profileId] : [];
        const seq = ++this.accessSeq;
        const kwargs = groupIds ? { group_ids: groupIds } : {};
        const result = await this.orm.call(MODEL, "om_app_access", [ids, userIds], kwargs);
        // an older answer must not overwrite a newer one
        if (seq === this.accessSeq) {
            this.state.appAccess = result;
        }
    }

    get grantedIds() {
        const granted = this.record.data.granted_group_ids;
        return new Set(granted ? granted.currentIds : []);
    }

    /** An app that some user of the profile cannot open, and that the
     * profile does not give: shown unticked, ticking it gives it. */
    notGiven(menuId) {
        const info = this.state.appAccess[menuId];
        if (!info || info.open) {
            return false;
        }
        const granted = this.grantedIds;
        return !info.gate_ids.some((id) => granted.has(id));
    }

    ancestors(menuId) {
        const result = [];
        let parentId = this.menus[menuId]?.parent_id;
        while (parentId) {
            result.push(parentId);
            parentId = this.menus[parentId]?.parent_id;
        }
        return result;
    }

    descendants(menuId) {
        const result = [];
        const stack = [...(this.children[menuId] || [])];
        while (stack.length) {
            const id = stack.pop();
            result.push(id);
            stack.push(...(this.children[id] || []));
        }
        return result;
    }

    /** What is restricted on a menu itself: its rule, and on its data. */
    marks(menuId) {
        const marks = [];
        const menu = this.menus[menuId];
        const rule = this.state.tree.menu_rules[menuId];
        if (rule) {
            const restrictive = this.ruleRestricts(menuId);
            marks.push({ icon: "sitemap", restrictive, title: restrictive
                ? _t("Restricts everything below") : _t("Set for everything below") });
        }
        if (this.state.tree.granted_apps?.includes(menuId)) {
            // giving an app opens it: not a restriction
            marks.push({ icon: "key", restrictive: false, title: _t("Opens the app to its users") });
        }
        if (this.state.tree.apps?.[menuId]) {
            marks.push({ icon: "list-ul", title: _t("Only some records allowed in this app") });
        }
        const data = menu.model && this.state.tree.models[menu.model];
        if (data) {
            if (data.rights.some((right) => !right)) {
                marks.push({ icon: "lock", title: data.rights[0]
                    ? _t("Some rights removed") : _t("No access to the data") });
            }
            if (data.records !== "all") {
                marks.push({ icon: "filter", title: _t("Only some records") });
            }
            if (data.fields || data.elements) {
                marks.push({ icon: "eye-slash", title: _t("Fields, tabs or filters hidden") });
            }
            if (data.buttons) {
                marks.push({ icon: "hand-pointer-o", title: _t("Buttons hidden or blocked") });
            }
            if (data.print) {
                marks.push({ icon: "print", title: _t("Reports or actions hidden") });
            }
            if (data.switches) {
                marks.push({ icon: "toggle-off", title: _t("Switches on") });
            }
        }
        return marks;
    }

    printsOf(menuId) {
        const model = this.menus[menuId].model;
        return (model && this.prints[model]) || [];
    }

    printKey(entry) {
        return `${entry.type},${entry.id}`;
    }

    /** The report and action rows to show under a menu: all of them when
     * unfolded, else those the search and the Open / Restricted filter keep. */
    shownPrints(menuId, search, filtering, hidden) {
        const hiddenPrints = new Set(this.state.tree.hidden_prints);
        const filter = this.state.filter;
        return this.printsOf(menuId).filter((entry) => {
            if (!filtering) {
                return true;
            }
            if (search && !entry.label.toLowerCase().includes(search)) {
                return false;
            }
            const isHidden = hiddenPrints.has(this.printKey(entry));
            if (filter === "restricted") {
                return isHidden;
            }
            if (filter === "open") {
                return !isHidden && this.isOpen(menuId, hidden || this.hiddenIds);
            }
            return true;
        });
    }

    /** A menu rule that takes something away from everything below it. */
    ruleRestricts(menuId) {
        const rule = this.state.tree.menu_rules[menuId];
        if (!rule) {
            return false;
        }
        return ["perm_read", "perm_create", "perm_write", "perm_unlink"].some((name) => !rule[name])
            || rule.records !== "all";
    }

    /** Restricted on the menu itself: hidden, an app its users are not
     * given, or a rule / data restriction set on it. */
    restricted(menuId, hidden) {
        return hidden.has(menuId)
            || this.notGiven(menuId)
            || this.marks(menuId).some((mark) => mark.restrictive !== false);
    }

    /** Fully open: nothing restricted on the menu, and nothing above it
     * hides it or restricts everything below. */
    isOpen(menuId, hidden) {
        if (this.restricted(menuId, hidden)) {
            return false;
        }
        return !this.ancestors(menuId).some(
            (id) => hidden.has(id) || this.notGiven(id) || this.ruleRestricts(id)
        );
    }

    passesFilter(menuId, hidden) {
        switch (this.state.filter) {
            case "open":
                return this.isOpen(menuId, hidden);
            case "restricted":
                return this.restricted(menuId, hidden);
            default:
                return true;
        }
    }

    ownMatch(menuId, search, hidden) {
        const menu = this.menus[menuId];
        return (!search || menu.name.toLowerCase().includes(search)
            || (menu.model_label || "").toLowerCase().includes(search))
            && this.passesFilter(menuId, hidden);
    }

    matches(menuId, search, hidden) {
        return this.ownMatch(menuId, search, hidden)
            || this.shownPrints(menuId, search, true, hidden).length > 0
            || (this.children[menuId] || []).some((id) => this.matches(id, search, hidden));
    }

    /** Counts of the filter buttons. Every menu is either open or not, so
     * Open + Restricted = All; Restricted includes the menus below a hidden
     * or restricting menu. */
    get filterCounts() {
        const hidden = this.hiddenIds;
        const ids = Object.keys(this.menus).map(Number);
        const open = ids.filter((id) => this.isOpen(id, hidden)).length;
        return { all: ids.length, open, restricted: ids.length - open };
    }

    /**
     * The rows on screen, depth first. A search, or the Open / Restricted
     * filter, shows every branch holding a match, unfolded; the menus shown
     * only to lead to a match are dimmed (context).
     */
    get rows() {
        const hidden = this.hiddenIds;
        const search = this.state.search.trim().toLowerCase();
        const filtering = Boolean(search) || this.state.filter !== "all";
        const rows = [];
        const walk = (menuId, depth, parentHidden) => {
            if (filtering && !this.matches(menuId, search, hidden)) {
                return;
            }
            const menu = this.menus[menuId];
            const descendants = this.descendants(menuId);
            const isHidden = parentHidden || hidden.has(menuId);
            const prints = this.printsOf(menuId);
            // when filtering, a caret only where something below is shown
            const hasChildren = filtering
                ? this.shownPrints(menuId, search, true, hidden).length > 0
                    || (this.children[menuId] || []).some((id) => this.matches(id, search, hidden))
                : Boolean(this.children[menuId]) || prints.length > 0;
            // Open / Restricted: folded until clicked. A text search unfolds
            // the branches holding a match (else the match would not show),
            // until folded by hand.
            const expanded = filtering
                ? Boolean(search) !== Boolean(this.state.filterToggles[menuId])
                : Boolean(this.state.expanded[menuId]);
            rows.push({
                id: menuId,
                name: menu.name,
                model: menu.model_label,
                shared: menu.shared,
                depth,
                hidden: isHidden,
                notGiven: depth === 0 && !isHidden && this.notGiven(menuId),
                grant: depth === 0 ? this.state.appAccess[menuId]?.grant : null,
                parentHidden,
                partial: !isHidden && descendants.some((id) => hidden.has(id)),
                hiddenCount: descendants.filter((id) => hidden.has(id)).length,
                hasChildren,
                expanded,
                selected: this.state.selected === menuId,
                marks: this.marks(menuId),
                context: filtering && !this.ownMatch(menuId, search, hidden),
            });
            if (hasChildren && expanded) {
                const hiddenPrints = new Set(this.state.tree.hidden_prints);
                for (const entry of this.shownPrints(menuId, search, filtering, hidden)) {
                    const key = this.printKey(entry);
                    rows.push({
                        id: `${menuId}:${key}`,
                        kind: "print",
                        entry,
                        key,
                        name: entry.label,
                        depth: depth + 1,
                        hidden: hiddenPrints.has(key),
                        icon: entry.kind === "report" ? "print" : "cog",
                    });
                }
                for (const childId of this.children[menuId] || []) {
                    walk(childId, depth + 1, isHidden);
                }
            }
        };
        for (const rootId of this.roots) {
            walk(rootId, 0, false);
        }
        return rows;
    }

    get filtering() {
        return Boolean(this.state.search.trim()) || this.state.filter !== "all";
    }

    toggleExpand(menuId) {
        // the filtered tree keeps its own folding: back on All, the tree is as it was
        const folds = this.filtering ? this.state.filterToggles : this.state.expanded;
        folds[menuId] = !folds[menuId];
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        this.state.filterToggles = {};
    }

    setFilter(filter) {
        this.state.filter = filter;
        this.state.filterToggles = {};
    }

    async toggle(menuId, shown) {
        const info = this.state.appAccess[menuId];
        if (info && this.isRole) {
            if (shown && this.notGiven(menuId)) {
                // ticking an app the role does not give: set it on its Access Rights
                const reified = info.reified;
                if (!reified || !(reified.field in this.record.data)) {
                    this.notification.add(
                        _t("Give %s from the Access Rights tab.", info.grant.name),
                        { type: "warning" }
                    );
                    return;
                }
                if (!(menuId in this.roleGrants)) {
                    this.roleGrants[menuId] = {
                        field: reified.field,
                        previous: this.record.data[reified.field],
                        hiddenBefore: this.hiddenIds.has(menuId),
                    };
                }
                await this.record.update({ [reified.field]: reified.value });
            } else if (!shown && this.roleGrants[menuId]) {
                // unticked again before saving: put the role back as it was
                const { field, previous, hiddenBefore } = this.roleGrants[menuId];
                delete this.roleGrants[menuId];
                await this.record.update({ [field]: previous });
                if (!hiddenBefore) {
                    return;
                }
            }
            // otherwise unticking only hides the menu: the Access Rights stay
        }
        const granted = this.record.data.granted_group_ids;
        if (info && granted && !this.isRole) {
            if (shown && this.notGiven(menuId)) {
                // ticking an app its users cannot open gives it to them
                await applyCommands(granted, [
                    [x2ManyCommands.LINK, info.grant.id, { id: info.grant.id, display_name: info.grant.name }],
                ]);
            } else if (!shown) {
                // unticking an app the profile gives takes it back
                const given = info.group_ids.filter((id) => this.grantedIds.has(id));
                if (given.length) {
                    await applyCommands(granted, given.map((id) => [x2ManyCommands.UNLINK, id]));
                }
            }
        }
        const hidden = this.hiddenIds;
        const commands = [];
        if (shown) {
            if (hidden.has(menuId)) {
                commands.push([x2ManyCommands.UNLINK, menuId]);
            }
        } else {
            const menu = this.menus[menuId];
            commands.push([x2ManyCommands.LINK, menuId, { id: menuId, display_name: menu.name }]);
            // the menu now hides its whole branch: what was hidden below it is redundant
            for (const id of this.descendants(menuId)) {
                if (hidden.has(id)) {
                    commands.push([x2ManyCommands.UNLINK, id]);
                }
            }
        }
        if (commands.length) {
            return applyCommands(this.record.data[this.props.name], commands);
        }
    }

    async togglePrint(entry, shown) {
        if (this.state.busy || !(await this.ensureSaved())) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(MODEL, "om_toggle_print", [[this.profileId], entry.type, entry.id, !shown]);
            await this.record.load();
            await this.loadTreeState();
            if (this.state.panel) {
                this.state.panel = await this.orm.call(
                    MODEL, "om_menu_panel", [[this.profileId], this.state.selected]
                );
            }
        } finally {
            this.state.busy = false;
        }
    }

    hiddenLabel(count) {
        return count === 1 ? _t("1 hidden") : _t("%s hidden", count);
    }

    // the panel

    /** The panel writes through the server: the profile must exist and hold
     * the changes made on the form first. */
    async ensureSaved() {
        if (this.record.isNew || (await this.record.isDirty())) {
            const saved = await this.record.save();
            if (!saved) {
                return false;
            }
        }
        return Boolean(this.profileId);
    }

    async select(menuId) {
        this.state.selected = menuId;
        if (!(await this.ensureSaved())) {
            this.state.panel = null;
            return;
        }
        this.state.panel = await this.orm.call(MODEL, "om_menu_panel", [[this.profileId], menuId]);
        if (window.innerWidth < 768) {
            // on a phone the panel sits above the tree
            document.querySelector(".o_om_menu_tree_panel")?.scrollIntoView({ block: "start" });
        }
    }

    async apply(change) {
        if (this.state.busy || !(await this.ensureSaved())) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.panel = await this.orm.call(
                MODEL, "om_menu_panel_set", [[this.profileId], this.state.selected, change]
            );
            // the other tabs show the same lines
            await this.record.load();
            await this.loadTreeState();
        } finally {
            this.state.busy = false;
        }
    }

    async openRule() {
        await this.apply({ kind: "data_line" });
        const lineId = this.state.panel?.line_id;
        if (!lineId) {
            return;
        }
        const action = await this.orm.call("om.access.profile.model", "action_open_rule", [[lineId]]);
        await this.action.doAction(action, {
            // a rule left at full access goes, as everywhere in the panel
            onClose: () => this.apply({ kind: "data_rights" }),
        });
    }
}

export const menuTreeField = {
    component: MenuTreeField,
    displayName: _t("Menu Tree"),
    supportedTypes: ["many2many"],
    relatedFields: () => [{ name: "display_name", type: "char" }],
    isEmpty: () => false,
};

registry.category("fields").add("om_access_menu_tree", menuTreeField);
