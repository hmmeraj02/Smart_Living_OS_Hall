from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re

def generate_ean(ean):
    """Creates and returns a valid ean13 from an invalid one"""
    if not ean:
        return "0000000000000"
    ean = re.sub("[A-Za-z]", "0", ean)
    ean = re.sub("[^0-9]", "", ean)
    ean = ean[:13]
    if len(ean) < 13:
        ean = ean + '0' * (13 - len(ean))
    return ean[:-1] + str(ean_checksum(ean))


def ean_checksum(eancode):
    """returns the checksum of an ean string of length 13, returns -1 if the string has the wrong length"""
    if len(eancode) != 13:
        return -1
    oddsum = 0
    evensum = 0
    eanvalue = eancode
    reversevalue = eanvalue[::-1]
    finalean = reversevalue[1:]

    for i in range(len(finalean)):
        if i % 2 == 0:
            oddsum += int(finalean[i])
        else:
            evensum += int(finalean[i])
    total = (oddsum * 3) + evensum

    check = int(10 - math.ceil(total % 10.0)) % 10
    return check


def check_ean(eancode):
        """returns True if eancode is a valid ean13 string, or null"""
        if not eancode:
            return True
        if len(eancode) != 13:
            return False
        try:
            int(eancode)
        except:
            return False
        return ean_checksum(eancode) == int(eancode[-1])


class AssetGroup(models.Model):
    _name = "asset.group"
    _description = "Asset Group"
    name = fields.Char(string='Group Name')


class AssetManufacturer(models.Model):
    _name = "asset.manufacturer"
    _description = "Asset Manufacturer"
    name = fields.Char(string='Manufacturer Name')


class AccountAssetAsset(models.Model):
    _inherit = "account.asset.asset"

    def action_post_backdated_depreciation(self):
        """Generate and post every due depreciation entry for this asset.

        A depreciation line is considered backdated when its depreciation date
        is earlier than the user's current date. Existing draft journal entries
        are posted, while missing journal entries are generated first and then
        posted in the same transaction.
        """
        self.ensure_one()
        if self.state != 'open':
            raise UserError(_('Only a running asset can post depreciation entries.'))

        today = fields.Date.context_today(self)
        lines = self.env['account.asset.depreciation.line'].search([
            ('asset_id', '=', self.id),
            ('depreciation_date', '<', today),
        ], order='depreciation_date, sequence')

        if not lines:
            raise UserError(_(
                'No backdated depreciation line was found for this asset.'
            ))

        lines_without_move = lines.filtered(lambda line: not line.move_id)
        if lines_without_move:
            if self.category_id.group_entries:
                # Keep the original depreciation date on grouped journal entries.
                depreciation_dates = sorted(set(
                    lines_without_move.mapped('depreciation_date')
                ))
                for depreciation_date in depreciation_dates:
                    date_lines = lines_without_move.filtered(
                        lambda line: line.depreciation_date == depreciation_date
                    )
                    date_lines.with_context(
                        depreciation_date=depreciation_date
                    ).create_grouped_move(post_move=False)
            else:
                lines_without_move.create_move(post_move=False)

        # Refresh links created by create_move/create_grouped_move.
        lines.invalidate_recordset([
            'move_id',
            'move_check',
            'move_posted_check',
        ])
        moves = lines.mapped('move_id').exists()
        draft_moves = moves.filtered(lambda move: move.state == 'draft')

        if not draft_moves:
            cancelled_moves = moves.filtered(lambda move: move.state == 'cancel')
            if cancelled_moves:
                raise UserError(_(
                    'The backdated depreciation entries are cancelled. '
                    'Reset or recreate those journal entries before posting.'
                ))
            raise UserError(_(
                'All backdated depreciation entries are already posted.'
            ))

        posted_count = len(draft_moves)
        # Some installed account.move extensions are only singleton-safe.  Do
        # not pass the complete set of backdated entries to their action_post
        # overrides, otherwise reading a field on ``self`` raises "Expected
        # singleton" before any entry can be posted.
        for move in draft_moves:
            move.action_post()
        self.message_post(body=_(
            '%(count)s backdated depreciation journal entry/entries were posted.'
        ) % {'count': posted_count})

        # Reload the asset form so the depreciation board immediately reflects
        # the newly linked and posted journal entries.
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }


    asset_code = fields.Char(string = 'Asset Code', readonly=True)
    inventory_number = fields.Char(string = 'Inventory Number')
    manufacturer = fields.Many2one("asset.manufacturer", string = 'Manufacturer')
    serial_number = fields.Char(string = 'Serial Number')
    model_number = fields.Char(string = 'Model Number')

    ## Extended
    barcode = fields.Char(string = 'Barcode')
    purchase_order_id = fields.Many2one("purchase.order", string = 'Purchase Order')
    purchase_order_number = fields.Char(string = 'Purchase Order Number')
    challan_number = fields.Char(string = 'Challan Number')
    warranty_guarantee_selection = fields.Selection(
        string='Warranty/Guarantee',
        selection=[
            ('Warranty', 'Warranty'),
            ('Guarantee', 'Guarantee'),
        ],
        default=False,
    )
    warranty_guarantee_date_selection = fields.Date(string='Warranty/Guarantee Date')
    expiry_date = fields.Date(string='Expiry Date')
    location = fields.Char(string='Location')
    date_of_issue = fields.Date(string='Issue Date', default=fields.Date.context_today)
    date_of_purchase_approve = fields.Date(string='Purchase Approve Date', default=fields.Date.context_today)
    remarks = fields.Text(string = 'Remarks')
    staff_name = fields.Char(string = 'Staff Name')
    staff_designation = fields.Char(string = 'Designation')
    unit = fields.Char(string = 'Unit')
    staff_id = fields.Many2one("fixed.asset.under.custody.staff", string = 'Staff Name')
    staff_designation_id = fields.Many2one("fixed.asset.under.custody.designation", string = 'Designation')
    employee_id = fields.Many2one("hr.employee", string = 'Employee Name')
    employee_designation_id = fields.Many2one("hr.job", string = 'Designation', readonly=True)
    location_id = fields.Many2one("fixed.asset.under.custody.location", string = 'Asset Location')
    sub_location_id = fields.Many2one("fixed.asset.under.custody.location", string = 'Asset Sub Location')
    unit_id = fields.Many2one("fixed.asset.under.custody.unit", string = 'Unit')
    asset_group_id = fields.Many2one("asset.group", string = 'Main Asset')

    _sql_constraints = [
        ('barcode_uniq', 'unique (barcode)', "Barcode already exists."),
    ]

    @api.onchange('purchase_order_id')
    def onchange_purchase_order_id(self):
        if self.purchase_order_id:
            self.purchase_order_number = self.purchase_order_id.name

    @api.onchange('employee_id')
    def onchange_employee_id(self):
        if self.employee_id:
            self.employee_designation_id = self.employee_id.job_id

    @api.onchange('barcode')
    def onchange_barcode(self):
        if self.barcode:
            barcode_list = self.env['account.asset.asset'].search([
                ('barcode', '=', self.barcode),
                ('id', 'not in', self.ids),
            ])
            if barcode_list:
                raise UserError(_("Barcode already exists."))

    @api.onchange('location_id', 'sub_location_id')
    def onchange_custody_location(self):
        if self.sub_location_id and self.sub_location_id.manager_id:
            self.employee_id = self.sub_location_id.manager_id.id
        elif self.location_id and self.location_id.manager_id:
            self.employee_id = self.location_id.manager_id.id

    def write(self, vals):
        if vals.get('barcode'):
            barcode_list = self.env['account.asset.asset'].search([
                ('barcode', '=', vals['barcode']),
                ('id', 'not in', self.ids),
            ])
            if barcode_list:
                raise UserError(_("Barcode already exists."))

        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('barcode'):
                barcode_list = self.env['account.asset.asset'].search([('barcode', '=', vals['barcode'])])
                if barcode_list:
                    raise UserError(_("Barcode already exists."))
            if not vals.get('asset_code'):
                vals['asset_code'] = self.env['ir.sequence'].next_by_code('account.asset.asset')

        records = super().create(vals_list)

        for record in records:
            company_id = record.company_id.id or self.env.company.id
            config = self.env['asset.barcode.configuration'].search([('company_id', '=', company_id)], limit=1)
            if config and config.barcode_generate_type == "dynamic" and not record.barcode:
                record.barcode = generate_ean(str(record.id))

        return records
