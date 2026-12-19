# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DslSlCoreRequisition(models.Model):
    _inherit = 'dsl.sl.core.requisition'

    general_requisition_id = fields.Many2one(
        'dsl.general.requisition',
        string='General Requisition',
        copy=False,
        readonly=True,
        index=True,
        ondelete='set null',
        help="General Requisition that this Hall Requisition has been added to."
    )

    def write(self, vals):
        if 'general_requisition_id' in vals and vals['general_requisition_id']:
            for rec in self:
                if rec.general_requisition_id and rec.general_requisition_id.id != vals['general_requisition_id']:
                    raise UserError(
                        _("Hall Requisition '%s' is already added to General Requisition '%s' and cannot be added to another General Requisition.")
                        % (rec.code or rec.name, rec.general_requisition_id.name)
                    )
        return super().write(vals)



