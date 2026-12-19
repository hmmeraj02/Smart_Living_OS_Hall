# -*- coding: utf-8 -*-

from lxml import etree
from lxml.builder import E

from odoo import _, api, models
from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG
from odoo.addons.base.models.res_users import name_boolean_group, name_selection_groups

# The marker of the current layout of the generated view: security.role
# regenerates the view when it is missing (see security_role.get_views).
VIEW_MARKER = "2COL_GIVEN_V1"


def _hide_when_not_given(field_names):
    """ The invisible expression of a field / section in "Given" mode: hidden
    while none of its fields is set. """
    return "rights_display == 'given' and " + " and ".join(f"not {name}" for name in field_names)


class res_groups(models.Model):
    """
    Extend to update XML views for security roles.
    """
    _inherit = "res.groups"

    @api.model
    def _update_user_groups_view(self):
        """
        Extend to update the security.role access rights matrix.
        """
        super(res_groups, self)._update_user_groups_view()
        self._update_security_role_view()

    @api.model
    def _update_security_role_view(self):
        """
        Build the Access Rights matrix on security.role form.

        Every field and section carries an invisible condition so that the
        "Given" mode of the tab shows only what the role gives. The fields are
        only hidden, never removed: their values are kept and saved.
        """
        self = self.with_context(lang=None)
        view = self.sudo().env.ref("dsl_security_user_roles.security_groups_view", raise_if_not_found=False)
        if not (view and view.exists() and view._name == "ir.ui.view"):
            return

        group_no_one = view.env.ref("base.group_no_one")
        group_employee = view.env.ref("base.group_user")
        xml0, xml1, xml3, xml3_wide, xml4 = [], [], [], [], []
        xml_by_category = {}
        xml1.append(E.separator(string="User Type", colspan="2", groups="base.group_no_one"))

        user_type_field_name = ""
        user_type_readonly = ""
        invisible_information = (
            "All fields linked to groups must be present in the view due to the "
            "overwrite of create and write. The implied groups are calculated using this values."
        )
        sorted_tuples = sorted(
            self.get_groups_by_application(),
            key=lambda t: t[0].xml_id != "base.module_category_user_type"
        )
        boolean_multi_apps = []
        boolean_single_fields = []

        profile_group_ids = set()
        if "om.access.profile" in self.env:
            profile_group_ids = set(
                self.env["om.access.profile"]
                .sudo()
                .with_context(active_test=False)
                .search([("group_id", "!=", False)])
                .mapped("group_id")
                .ids
            )

        for app, kind, gs, category_name in sorted_tuples:
            if app.xml_id == "base.module_category_hidden":
                continue

            sep_attrs = {}
            if app.xml_id in self._get_hidden_extra_categories():
                sep_attrs["groups"] = "base.group_no_one"
            field_attrs = dict(sep_attrs)

            if app.xml_id == "base.module_category_user_type":
                field_name = name_selection_groups(gs.ids)
                xml0.append(E.field(name=field_name, invisible="True", on_change="1"))
                xml0.append(etree.Comment(invisible_information))
                user_type_field_name = field_name
                user_type_readonly = f"{user_type_field_name} != {group_employee.id}"
                field_attrs["widget"] = "radio"
                field_attrs["options"] = "{'horizontal': true}"
                field_attrs["on_change"] = "1"
                xml1.append(E.field(name=field_name, **field_attrs))

            elif kind == "selection":
                field_name = name_selection_groups(gs.ids)
                field_attrs["readonly"] = user_type_readonly
                field_attrs["on_change"] = "1"
                if category_name not in xml_by_category:
                    xml_by_category[category_name] = []
                xml_by_category[category_name].append((field_name, field_attrs))
                if field_attrs.get("groups") == "base.group_no_one":
                    xml0.append(E.field(name=field_name, **dict(field_attrs, invisible="True", groups="!base.group_no_one")))
                    xml0.append(etree.Comment(invisible_information))
            else:
                field_attrs["readonly"] = user_type_readonly
                visible_gs = [g for g in gs if g != group_no_one and g.id not in profile_group_ids]
                for g in gs:
                    field_name = name_boolean_group(g.id)
                    if g == group_no_one or g.id in profile_group_ids:
                        xml0.append(E.field(name=field_name, invisible="True", **dict(field_attrs, groups="base.group_no_one")))
                    else:
                        xml0.append(E.field(name=field_name, **dict(field_attrs, invisible="True", groups="!base.group_no_one")))
                    xml0.append(etree.Comment(invisible_information))

                if len(visible_gs) > 1:
                    boolean_multi_apps.append((app.name or _("Other"), visible_gs, sep_attrs, field_attrs))
                elif visible_gs:
                    for g in visible_gs:
                        field_name = name_boolean_group(g.id)
                        app_title = (app.name or "").strip()
                        g_title = (g.name or "").strip()
                        if app_title and g_title and app_title.lower() not in g_title.lower():
                            label = f"{app_title}: {g_title}"
                        else:
                            label = g_title or app_title or _("Extra Right")
                        boolean_single_fields.append((field_name, label, field_attrs))

        def field_node(name, attrs, **extra):
            """ A field, hidden in "Given" mode while it is not set. """
            return E.field(name=name, invisible=_hide_when_not_given([name]), **dict(attrs, **extra))

        def column(items, **extra):
            """ A column of fields, hidden in "Given" mode while all are empty. """
            names = [name for name, _attrs in items]
            if not names:
                return E.group()
            return E.group(*[field_node(name, attrs, **extra) for name, attrs in items],
                           invisible=_hide_when_not_given(names))

        # Render multi-group applications (balanced 50/50 across 2 columns)
        for app_title, gs_list, sep_attrs, field_attrs in boolean_multi_apps:
            items = [(name_boolean_group(g.id), field_attrs) for g in gs_list]
            names = [name for name, _attrs in items]
            xml4.append(E.separator(string=app_title, colspan="2",
                                    invisible=_hide_when_not_given(names), **sep_attrs))
            xml4.append(column(items[0::2]))
            xml4.append(column(items[1::2]))

        # Render all single-group applications / extra rights balanced 50/50 across 2 columns
        if boolean_single_fields:
            names = [fname for fname, _label, _attrs in boolean_single_fields]
            xml4.append(E.separator(string=_("Other Applications / Extra Rights"), colspan="2",
                                    invisible=_hide_when_not_given(names)))
            for half in (boolean_single_fields[0::2], boolean_single_fields[1::2]):
                half_names = [fname for fname, _label, _attrs in half]
                if not half_names:
                    xml4.append(E.group())
                    continue
                xml4.append(E.group(
                    *[field_node(fname, f_attrs, string=label) for fname, label, f_attrs in half],
                    invisible=_hide_when_not_given(half_names),
                ))

        xml4.append({"class": "o_label_nowrap"})
        user_type_invisible = f"{user_type_field_name} != {group_employee.id}" if user_type_field_name else ""

        for xml_cat in sorted(xml_by_category.keys(), key=lambda it: it[0]):
            master_category_name = xml_cat[1]
            items = xml_by_category[xml_cat]
            names = [name for name, _attrs in items]
            if len(items) > 5:
                xml3_wide.append(E.separator(string=master_category_name, colspan="2",
                                             invisible=_hide_when_not_given(names)))
                xml3_wide.append(column(items[0::2]))
                xml3_wide.append(column(items[1::2]))
            else:
                xml3.append(E.group(*[field_node(name, attrs) for name, attrs in items],
                                    string=master_category_name,
                                    invisible=_hide_when_not_given(names)))

        xml_groups = [
            E.group(*(xml1), groups="base.group_no_one"),
            E.group(*(xml3), invisible=user_type_invisible),
        ]
        if xml3_wide:
            xml_groups.append(E.group(*(xml3_wide), invisible=user_type_invisible))
        xml_groups.append(E.group(*(xml4), invisible=user_type_invisible, groups="base.group_no_one"))

        xml = E.field(
            *(xml0),
            *(xml_groups),
            name="group_ids",
            position="replace",
        )
        xml.addprevious(etree.Comment(f"GENERATED AUTOMATICALLY BY DSL SECURITY USER ROLES - {VIEW_MARKER}"))

        xml_content = etree.tostring(xml, pretty_print=True, encoding="unicode")
        if xml_content != view.arch:
            new_context = dict(view._context)
            new_context.pop("install_filename", None)
            new_context["lang"] = None
            view.with_context(new_context).write({"arch": xml_content})
