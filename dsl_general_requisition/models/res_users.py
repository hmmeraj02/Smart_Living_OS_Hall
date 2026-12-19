# -*- coding: utf-8 -*-
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    requisition_team_ids = fields.Many2many(
        'dsl.requisition.team',
        'dsl_requisition_team_user_rel',
        'user_id',
        'team_id',
        string="Requisition Teams",
        help="Requisition Teams this user belongs to (inverse of Requisition Team Members). "
             "Used for automatic team-based visibility on Requisitions, SRFs, Purchase Orders, and Dashboard.",
    )

    def _has_all_supply_team_access(self):
        """Return True if this user oversees all Supply Chain teams."""
        self.ensure_one()
        return bool(
            self.env.is_superuser()
            or self.env.is_admin()
            or self.has_group('base.group_system')
            or self.has_group('dsl_general_requisition.group_requisition_manager')
            or self.has_group('dsl_general_requisition.group_requisition_dept_manager')
            or self.has_group('dsl_general_requisition.group_requisition_po_approver_1')
            or self.has_group('dsl_general_requisition.group_requisition_po_approver_2')
            or self.has_group('dsl_general_requisition.group_requisition_po_signatory')
            or (
                not self.requisition_team_ids
                and (
                    self.has_group('dsl_general_requisition.group_requisition_store_keeper')
                    or self.has_group('dsl_general_requisition.group_requisition_purchase_officer')
                )
            )
        )

    def _get_default_requisition_team(self):
        self.ensure_one()
        if len(self.requisition_team_ids) == 1:
            return self.requisition_team_ids.id
        return False
