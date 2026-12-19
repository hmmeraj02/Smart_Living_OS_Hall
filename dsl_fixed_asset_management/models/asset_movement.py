# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountAssetMovement(models.Model):
    _name = "account.asset.movement"
    _description = "Account Asset Movement"
    _rec_name = "movement_code"

    source_manager_id = fields.Many2one("hr.employee", string="Location Manager", required=True)
    target_manager_id = fields.Many2one("hr.employee", string="Location Manager", required=True)
    source_location_id = fields.Many2one("fixed.asset.under.custody.location", string='Asset Location', required=False)
    source_sub_location_id = fields.Many2one("fixed.asset.under.custody.location", string='Asset Sub Location', required=False)
    target_location_id = fields.Many2one("fixed.asset.under.custody.location", string='Asset Location', required=False)
    target_sub_location_id = fields.Many2one("fixed.asset.under.custody.location", string='Asset Sub Location', required=False)

    asset_line_ids = fields.One2many("account.asset.movement.line", 'asset_movement_id', string="Asset Line")
    state = fields.Selection([
        ('draft', "Draft"),
        ('confirm', "Waiting for Approval"),
        ('approve', "Approved"),
        ('transfer', "Transfered"),
        ('receive', "Received"),
        ('cancel', "Cancel")
    ], default='draft', string="State")
    movement_code = fields.Char("Movement Code")
    date = fields.Date("Movement Date")

    @api.onchange('source_location_id', 'source_sub_location_id', 'target_location_id', 'target_sub_location_id')
    def onchange_location(self):
        if self.source_location_id:
            self.source_manager_id = self.source_location_id.manager_id.id
        if self.source_sub_location_id:
            self.source_manager_id = self.source_sub_location_id.manager_id.id
        if self.target_location_id:
            self.target_manager_id = self.target_location_id.manager_id.id
        if self.target_sub_location_id:
            self.target_manager_id = self.target_sub_location_id.manager_id.id

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if not values.get('date'):
                values['date'] = fields.Date.context_today(self)
            if not values.get('movement_code'):
                values['movement_code'] = self.env['ir.sequence'].next_by_code('account.asset.movement')
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirm'})

    def action_approve(self):
        for rec in self:
            if self.env.user.id != rec.source_manager_id.user_id.id:
                raise UserError(_("You are not allowed to approve this."))
        self.write({'state': 'approve'})

    def action_transfer(self):
        self.write({'state': 'transfer'})

    def action_receive(self):
        for rec in self:
            if self.env.user.id != rec.target_manager_id.user_id.id:
                raise UserError(_("You are not allowed to receive this."))
            rec.state = 'receive'
            for item in rec.asset_line_ids:
                item.asset_id.write({
                    'employee_id': rec.target_manager_id.id,
                    'location_id': rec.target_location_id.id,
                    'sub_location_id': rec.target_sub_location_id.id,
                    'date_of_issue': fields.Date.context_today(self),
                })

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def unlink(self):
        for item in self:
            if item.state in ['cancel', 'receive']:
                raise UserError(_("You cannot delete this record."))
        return super().unlink()


class AccountAssetMovementLine(models.Model):
    _name = "account.asset.movement.line"
    _description = "Account Asset Movement Line"

    asset_id = fields.Many2one("account.asset.asset", string="Asset", required=True)
    asset_movement_id = fields.Many2one("account.asset.movement", string='Asset Movement')
    asset_code = fields.Char(string='Asset Code', readonly=True)
    manufacturer = fields.Many2one("asset.manufacturer", string='Manufacturer', readonly=True)
    serial_number = fields.Char(string='Serial Number', readonly=True)
    model_number = fields.Char(string='Model Number', readonly=True)

    @api.onchange('asset_id')
    def onchange_asset_id(self):
        if self.asset_id:
            self.asset_code = self.asset_id.asset_code
            self.manufacturer = self.asset_id.manufacturer
            self.serial_number = self.asset_id.serial_number
            self.model_number = self.asset_id.model_number

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get('asset_id'):
                asset = self.env['account.asset.asset'].browse(values['asset_id'])
                if asset.exists():
                    values.setdefault('asset_code', asset.asset_code)
                    values.setdefault('manufacturer', asset.manufacturer.id if asset.manufacturer else False)
                    values.setdefault('serial_number', asset.serial_number)
                    values.setdefault('model_number', asset.model_number)
        return super().create(vals_list)