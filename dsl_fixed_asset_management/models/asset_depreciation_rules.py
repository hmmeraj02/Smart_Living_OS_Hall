# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import datetime
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar


class AccountAssetAsset(models.Model):
    _inherit = "account.asset.asset"


    # @api.multi
    def write(self, vals):
        res = super(AccountAssetAsset, self).write(vals)
        for asset in self:
            if not asset.date:
                continue
            gross_value = asset.value
            degressive_factor = asset.method_progress_factor or 0.0
            date = fields.Date.to_date(asset.date)
            first_year_depreciation_month_count = 12 - (int(date.month) - 1)
            asset_depreciation_entry_count = asset.category_id.method_number if asset.category_id else 0
            asset_depreciation_list = self.env['account.asset.depreciation.line'].search([('asset_id', '=', asset.id)])
            
            ## Update Depreciation Line
            i = 1
            asset_depreciation_list_length = len(asset_depreciation_list)
            total_depreciated_value = 0
            previous_depreciated_value = 0
            previous_remaining_value = 0
            for item in asset_depreciation_list:
                if not item.depreciation_date:
                    continue
                current_depreciation_date = fields.Date.to_date(item.depreciation_date)
                update_depreciation_date = current_depreciation_date.replace(month=12, day=31)
                update_depreciated_value = item.depreciated_value
                update_remaining_value = item.remaining_value
                update_amount = item.amount

                if first_year_depreciation_month_count == 12:
                    break

                if asset_depreciation_list_length != 1:
                    if i == 1 and first_year_depreciation_month_count != 12:
                        update_depreciated_value = ((gross_value * degressive_factor) / 12) * first_year_depreciation_month_count
                        total_depreciated_value = total_depreciated_value + update_depreciated_value
                        update_remaining_value = gross_value - update_depreciated_value
                        update_amount = update_depreciated_value
                    else:
                        if i == asset_depreciation_list_length:
                            update_amount = previous_remaining_value
                        else:
                            if i == 1:
                                update_depreciated_value = gross_value * degressive_factor
                                update_amount = update_depreciated_value
                                total_depreciated_value = total_depreciated_value + update_depreciated_value
                                update_depreciated_value = update_depreciated_value + previous_depreciated_value
                                update_remaining_value = gross_value - update_depreciated_value
                            else:
                                update_depreciated_value = previous_remaining_value * degressive_factor
                                update_amount = update_depreciated_value
                                total_depreciated_value = total_depreciated_value + update_depreciated_value
                                update_depreciated_value = update_depreciated_value + previous_depreciated_value
                                update_remaining_value = gross_value - update_depreciated_value

                item.write({
                    'depreciation_date': update_depreciation_date,
                    'depreciated_value': update_depreciated_value,
                    'remaining_value': update_remaining_value,
                    'amount': update_amount
                })

                previous_depreciated_value = update_depreciated_value
                previous_remaining_value = update_remaining_value
                i = i + 1
        
        return res

