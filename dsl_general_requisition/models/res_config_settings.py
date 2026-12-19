# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    requisition_source_location_id = fields.Many2one(
        'stock.location',
        string="Requisition Source Location",
        domain=[('usage', '=', 'internal')],
        help="Default central stock location from which requisitions are sourced.",
    )

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'dsl_general_requisition.requisition_source_location_id',
            self.requisition_source_location_id.id or False,
        )

    @api.model
    def get_values(self):
        res = super().get_values()
        param = self.env['ir.config_parameter'].sudo().get_param(
            'dsl_general_requisition.requisition_source_location_id', False
        )
        res.update(
            requisition_source_location_id=int(param) if param else False,
        )
        return res


class ResGroups(models.Model):
    _inherit = 'res.groups'

    @api.model
    def get_groups_by_application(self):
        """Keep General Requisition security roles ordered sequentially by process flow
        instead of alphabetical sorting on the group name."""
        res = super().get_groups_by_application()
        req_cat = self.env.ref(
            'dsl_general_requisition.module_category_dsl_general_requisition',
            raise_if_not_found=False,
        )
        if not req_cat:
            return res

        ordered_xmlids = [
            'dsl_general_requisition.group_requisition_user',
            'dsl_general_requisition.group_requisition_dept_manager',
            'dsl_general_requisition.group_requisition_verifier',
            'dsl_general_requisition.group_requisition_store_keeper',
            'dsl_general_requisition.group_requisition_manager',
            'dsl_general_requisition.group_requisition_purchase_officer',
            'dsl_general_requisition.group_requisition_po_approver_1',
            'dsl_general_requisition.group_requisition_po_approver_2',
        ]
        order_map = {}
        for idx, xmlid in enumerate(ordered_xmlids):
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                order_map[grp.id] = idx

        if not order_map:
            return res

        updated_res = []
        for app, kind, gs, category_name in res:
            if app == req_cat:
                gs = gs.sorted(key=lambda g: (order_map.get(g.id, 999), g.id))
            updated_res.append((app, kind, gs, category_name))
        return updated_res

    def _register_hook(self):
        res = super()._register_hook()
        try:
            self.sudo()._update_user_groups_view()
        except Exception:
            pass
        return res

