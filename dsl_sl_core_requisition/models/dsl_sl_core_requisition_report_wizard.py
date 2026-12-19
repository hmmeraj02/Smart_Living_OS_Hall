# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class DslSlCoreRequisitionReportWizard(models.TransientModel):
    _name = 'dsl.sl.core.requisition.report.wizard'
    _description = 'Core Requisition Summary Report Wizard'

    from_date = fields.Date(
        string='From Date', required=True, default=fields.Date.context_today,
    )
    to_date = fields.Date(
        string='To Date', required=True, default=fields.Date.context_today,
    )

    sl_ids = fields.Many2many('dsl.sl', string='Smart Livings')
    level_ids = fields.Many2many('dsl.level', string='Levels')
    room_ids = fields.Many2many('dsl.room', string='Rooms')

    state = fields.Selection([
        ('all', 'All'),
        ('new', 'New Request'),
        ('in_progress', 'In Progress'),
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='all', required=True)

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for rec in self:
            if rec.from_date and rec.to_date and rec.to_date < rec.from_date:
                raise UserError("'To Date' cannot be before 'From Date'.")

    def action_print_report(self):
        self.ensure_one()
        domain = [
            ('requisition_date', '>=', self.from_date),
            ('requisition_date', '<=', self.to_date),
        ]
        if self.sl_ids:
            domain.append(('sl_id', 'in', self.sl_ids.ids))
        if self.level_ids:
            domain.append(('level_id', 'in', self.level_ids.ids))
        if self.room_ids:
            domain.append(('room_id', 'in', self.room_ids.ids))
        if self.state != 'all':
            domain.append(('state', '=', self.state))

        requisitions = self.env['dsl.sl.core.requisition'].search(
            domain, order='requisition_date asc, id asc',
        )

        state_labels = dict(self._fields['state'].selection)

        data = {
            'requisition_ids': requisitions.ids,
            'from_date': fields.Date.to_string(self.from_date),
            'to_date': fields.Date.to_string(self.to_date),
            'state_label': state_labels.get(self.state, 'All'),
            'sl_names': ', '.join(self.sl_ids.mapped('name')) if self.sl_ids else 'All',
            'level_names': ', '.join(self.level_ids.mapped('name')) if self.level_ids else 'All',
            'room_names': ', '.join(self.room_ids.mapped('name')) if self.room_ids else 'All',
        }

        return self.env.ref(
            'dsl_sl_core_requisition.action_report_core_requisition_summary'
        ).report_action(self, data=data)


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _get_rendering_context(self, report, docids, data):
        res = super()._get_rendering_context(report, docids, data)
        if report.report_name == 'dsl_sl_core_requisition.report_sl_core_requisition_summary':
            req_data = dict(data or {})
            wizard_ids = docids or (
                [self.env.context['active_id']] if self.env.context.get('active_id') else []
            )
            if 'from_date' not in req_data and wizard_ids:
                wizard = self.env['dsl.sl.core.requisition.report.wizard'].browse(wizard_ids[0])
                if wizard.exists():
                    domain = [
                        ('requisition_date', '>=', wizard.from_date),
                        ('requisition_date', '<=', wizard.to_date),
                    ]
                    if wizard.sl_ids:
                        domain.append(('sl_id', 'in', wizard.sl_ids.ids))
                    if wizard.level_ids:
                        domain.append(('level_id', 'in', wizard.level_ids.ids))
                    if wizard.room_ids:
                        domain.append(('room_id', 'in', wizard.room_ids.ids))
                    if wizard.state != 'all':
                        domain.append(('state', '=', wizard.state))
                    requisitions = self.env['dsl.sl.core.requisition'].search(
                        domain, order='requisition_date asc, id asc',
                    )
                    state_labels = dict(wizard._fields['state'].selection)
                    req_data.update({
                        'requisition_ids': requisitions.ids,
                        'from_date': fields.Date.to_string(wizard.from_date),
                        'to_date': fields.Date.to_string(wizard.to_date),
                        'state_label': state_labels.get(wizard.state, 'All'),
                        'sl_names': ', '.join(wizard.sl_ids.mapped('name')) if wizard.sl_ids else 'All',
                        'level_names': ', '.join(wizard.level_ids.mapped('name')) if wizard.level_ids else 'All',
                        'room_names': ', '.join(wizard.room_ids.mapped('name')) if wizard.room_ids else 'All',
                    })

            req_ids = req_data.get('requisition_ids') or []
            docs = self.env['dsl.sl.core.requisition'].browse(req_ids)
            res.update({
                'doc_ids': docs.ids,
                'doc_model': 'dsl.sl.core.requisition',
                'docs': docs,
                'data': req_data,
            })
        return res

