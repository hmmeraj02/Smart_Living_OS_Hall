# -*- coding: utf-8 -*-
from itertools import chain, repeat
from odoo import api, fields, models
from odoo.addons.base.models.res_users import (
    name_boolean_group, name_selection_groups, is_boolean_group,
    is_selection_groups, is_reified_group, get_boolean_group,
    get_selection_groups, parse_m2m
)
from odoo.tools import partition

class HideMenuTemplate(models.Model):
    _name = 'sh.hide.menu.template'
    _description = "Hide Menu Template"

    name = fields.Char(string="Name", required=True)
    menu_ids = fields.Many2many('ir.ui.menu', string="Menus", required=True)

    group_ids = fields.Many2many(
        'res.groups',
        'res_groups_hide_menu_template_rel',
        'res_group_id',
        'template_id',
        string='Access Rights'
    )

    def read(self, fields=None, load="_classic_read"):
        fields1 = fields or list(self.fields_get())
        group_fields, other_fields = partition(is_reified_group, fields1)
        drop_group_ids = False
        if group_fields and fields:
            if "group_ids" not in other_fields:
                other_fields.append("group_ids")
                drop_group_ids = True
        else:
            other_fields = fields
        res = super().read(other_fields, load=load)
        if group_fields:
            for values in res:
                self._add_reified_groups(group_fields, values)
                if drop_group_ids:
                    values.pop("group_ids", None)
        return res

    @api.model
    def default_get(self, fields):
        group_fields, fields2 = partition(is_reified_group, fields)
        fields2 = (fields2 + ["group_ids"]) if group_fields else fields2
        values = super().default_get(fields2)
        self._add_reified_groups(group_fields, values)
        return values

    def _determine_fields_to_fetch(self, field_names, ignore_when_in_cache=False):
        valid_fields = partition(is_reified_group, field_names)[1]
        return super()._determine_fields_to_fetch(valid_fields, ignore_when_in_cache)

    def _read_format(self, fnames, load="_classic_read"):
        valid_fields = partition(is_reified_group, fnames)[1]
        return super()._read_format(valid_fields, load)

    def onchange(self, values, field_names, fields_spec):
        reified_fnames = [fname for fname in fields_spec if is_reified_group(fname)]
        if reified_fnames:
            values = {key: val for key, val in values.items() if key != "group_ids"}
            values = self._remove_reified_groups(values)

            if any(is_reified_group(fname) for fname in field_names):
                field_names = [fname for fname in field_names if not is_reified_group(fname)]
                field_names.append("group_ids")

            fields_spec = {
                field_name: field_spec
                for field_name, field_spec in fields_spec.items()
                if not is_reified_group(field_name)
            }
            fields_spec["group_ids"] = {}

        result = super().onchange(values, field_names, fields_spec)

        if reified_fnames and "group_ids" in result.get("value", {}):
            self._add_reified_groups(reified_fnames, result["value"])
            result["value"].pop("group_ids", None)

        return result

    def _remove_reified_groups(self, values):
        add, rem = [], []
        values1 = {}
        for key, val in values.items():
            if is_boolean_group(key):
                (add if val else rem).append(get_boolean_group(key))
            elif is_selection_groups(key):
                rem += get_selection_groups(key)
                if val:
                    add.append(val)
            else:
                values1[key] = val
        if "group_ids" not in values and (add or rem):
            values1["group_ids"] = list(chain(
                zip(repeat(3), rem),
                zip(repeat(4), add)
            ))
        return values1

    def _add_reified_groups(self, fields, values):
        gids = set(parse_m2m(values.get("group_ids") or []))
        for f in fields:
            if is_boolean_group(f):
                values[f] = get_boolean_group(f) in gids
            elif is_selection_groups(f):
                sel_groups = self.env["res.groups"].sudo().browse(get_selection_groups(f))
                sel_order = {g: len(g.trans_implied_ids & sel_groups) for g in sel_groups}
                sel_groups = sel_groups.sorted(key=sel_order.get)
                selected = [gid for gid in sel_groups.ids if gid in gids]
                if self.env.ref("base.group_user").id in selected:
                    values[f] = self.env.ref("base.group_user").id
                else:
                    values[f] = selected and selected[-1] or False

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(allfields, attributes=attributes)
        Group = self.env["res.groups"].sudo()
        for app, kind, gs, category_name in Group.get_groups_by_application():
            if kind == "selection":
                selection_vals = []
                if app.xml_id != "base.module_category_user_type":
                    selection_vals = [(False, "")]
                field_name = name_selection_groups(gs.ids)
                if allfields and field_name not in allfields:
                    continue
                tips = ["%s: %s" % (g.name, g.comment) for g in gs if g.comment]
                res[field_name] = {
                    "type": "selection",
                    "string": app.name or "Other",
                    "selection": selection_vals + [(g.id, g.name) for g in gs],
                    "help": "\n".join(tips),
                    "exportable": False,
                    "selectable": False,
                }
            else:
                for g in gs:
                    field_name = name_boolean_group(g.id)
                    if allfields and field_name not in allfields:
                        continue
                    res[field_name] = {
                        "type": "boolean",
                        "string": g.name,
                        "help": g.comment,
                        "exportable": False,
                        "selectable": False,
                    }
        return res

    @api.model_create_multi
    def create(self, vals_list):
        cleaned = [self._remove_reified_groups(v) for v in vals_list]
        return super().create(cleaned)

    def write(self, vals):
        vals = self._remove_reified_groups(vals)
        return super().write(vals)
