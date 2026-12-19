# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError


class FixedAssetUnderCustodyReport(models.Model):
    _name = "fixed.asset.under.custody.report"
    _description = "Fixed Asset Under Custody Report"

    currency_id = fields.Many2one("res.currency", string='Currency')
    company_id = fields.Many2one("res.company", string='Company')

    staff_name = fields.Char(string='Staff Name')
    staff_designation = fields.Char(string='Designation')
    location = fields.Char(string='Location')
    unit = fields.Char(string='Unit')

    asset_id = fields.Many2one("account.asset.asset", string='Asset')
    asset_code = fields.Char(string='Asset Code')
    asset_name = fields.Char(string='Asset Name')
    remarks = fields.Char(string='Remarks')

    barcode = fields.Char(string='Barcode')
    report_type = fields.Char(string='Report Type')

    staff_id = fields.Many2one("fixed.asset.under.custody.staff", string='Staff Name')
    staff_designation_id = fields.Many2one("fixed.asset.under.custody.designation", string='Designation')
    employee_id = fields.Many2one("hr.employee", string='Employee Name')
    employee_designation_id = fields.Many2one("hr.job", string='Designation')
    location_id = fields.Many2one("fixed.asset.under.custody.location", string='Asset Location')
    unit_id = fields.Many2one("fixed.asset.under.custody.unit", string='Unit')
    emp_search = fields.Boolean("emp_search")
    location_search = fields.Boolean("location_search")
    sub_location_search = fields.Boolean("sub_location_search")


class UnderCustodyStaffName(models.Model):
    _name = "fixed.asset.under.custody.staff"
    _description = "Fixed Asset Under Custody Staff"

    name = fields.Char(string='Staff Name')


class UnderCustodyDesignation(models.Model):
    _name = "fixed.asset.under.custody.designation"
    _description = "Fixed Asset Under Custody Designation"

    name = fields.Char(string='Designation Name')


class UnderCustodyLocation(models.Model):
    _name = "fixed.asset.under.custody.location"
    _description = "Fixed Asset Under Custody Location"

    name = fields.Char(string='Location Name', required=True)
    parent_location_id = fields.Many2one("fixed.asset.under.custody.location", string='Parent Location')
    manager_id = fields.Many2one("hr.employee", string="Location Manager", required=True)

    @api.onchange('parent_location_id')
    def onchange_parent_location_id(self):
        if self.parent_location_id and self.parent_location_id.manager_id:
            self.manager_id = self.parent_location_id.manager_id.id


class UnderCustodyUnit(models.Model):
    _name = "fixed.asset.under.custody.unit"
    _description = "Fixed Asset Under Custody Unit"

    name = fields.Char(string='Unit Name')
