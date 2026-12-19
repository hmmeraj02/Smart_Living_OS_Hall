# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime, timedelta

from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError


class FixedAssetScheduleReport(models.Model):
    _name = "fixed.asset.schedule.report"
    _description = "Fixed Asset Schedule Report"

    category_id = fields.Many2one("account.asset.category", string = 'Asset Category')
    currency_id = fields.Many2one("res.currency", string = 'Currency')
    search_start_date = fields.Date(string = 'Search Start Date')
    search_end_date = fields.Date(string = 'Search End Date')

    opening_balance_cost = fields.Float(string = 'Opening Balance', default = 0)
    addition_cost = fields.Float(string = 'Addition During Period', default = 0)
    disposal_cost = fields.Float(string = 'Disposal During Period', default = 0)
    closing_balance_cost = fields.Float(string = 'Closing Balance', default = 0)

    rate = fields.Float(string = 'Rate', default = 0)

    opening_balance_accumulated_depreciation = fields.Float(string = 'Opening Balance', default = 0)
    depreciation_accumulated_depreciation = fields.Float(string = 'Depreciation Charge During Period', default = 0)
    disposal_accumulated_depreciation = fields.Float(string = 'Disposal During Period', default = 0)
    closing_balance_accumulated_depreciation = fields.Float(string = 'Closing Balance', default = 0)

    net_book = fields.Float(string = 'Net Book', default = 0)

    @api.model
    def _get_previous_period_dates(self, search_start_date, search_end_date):
        start_date = search_start_date if isinstance(search_start_date, date) else fields.Date.from_string(search_start_date)
        end_date = search_end_date if isinstance(search_end_date, date) else fields.Date.from_string(search_end_date)
        previous_end_date = start_date - timedelta(days=1)
        previous_start_date = previous_end_date - (end_date - start_date)
        return (
            fields.Date.to_string(previous_start_date),
            fields.Date.to_string(previous_end_date),
        )

    @api.model
    def _get_schedule_rows(self, search_start_date, search_end_date, company_id):
        condition_for_daterange = ""
        condition_for_daterange_cost = "AND (date BETWEEN '" + search_start_date + "' AND '" + search_end_date + "')"
        condition_for_daterange_cost_OB = "AND (date < '" + search_start_date + "')"
        condition_for_daterange_accumulated_depreciation = "AND (line.depreciation_date BETWEEN '" + search_start_date + "' AND '" + search_end_date + "')"
        condition_for_daterange_accumulated_depreciation_OB = "AND (line.depreciation_date < '" + search_start_date + "')"
        self.env.cr.execute(""" SELECT
                                    aaa.category_id
                                    , ( CASE
                                            WHEN (SELECT sum(value) FROM account_asset_asset WHERE state = 'open' {0} AND category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(value) FROM account_asset_asset WHERE state = 'open' {1} AND category_id = aaa.category_id)
                                        END ) AS opening_balance_cost
                                    , ( CASE
                                            WHEN (SELECT sum(value) FROM account_asset_asset WHERE (state = 'open' OR state = 'close') {2} AND category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(value) FROM account_asset_asset WHERE (state = 'open' OR state = 'close') {3} AND category_id = aaa.category_id)
                                        END ) AS addition_cost
                                    , ( CASE
                                            WHEN (SELECT sum(value) FROM account_asset_asset WHERE state = 'close' {4} AND category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(value) FROM account_asset_asset WHERE state = 'close' {5} AND category_id = aaa.category_id)
                                        END ) AS disposal_cost
                                    , ( CASE
                                            WHEN aac.method_progress_factor IS NULL THEN '0'
                                            ELSE CAST((aac.method_progress_factor * 100) AS int)
                                        END ) AS rate
                                    , ( CASE
                                            WHEN (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' AND line.move_posted_check = true {6} AND asset.category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' AND line.move_posted_check = true {7} AND asset.category_id = aaa.category_id)
                                        END ) AS opening_balance_accumulated_depreciation
                                    , ( CASE
                                            WHEN (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' AND line.move_posted_check = true {8} AND asset.category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' AND line.move_posted_check = true {9} AND asset.category_id = aaa.category_id)
                                        END ) AS depreciation_accumulated_depreciation
                                    , ( CASE
                                            WHEN (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'close' AND line.move_posted_check = true {10} AND asset.category_id = aaa.category_id) IS NULL THEN '0'
                                            ELSE (SELECT sum(line.amount) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'close' AND line.move_posted_check = true {11} AND asset.category_id = aaa.category_id)
                                        END ) AS disposal_accumulated_depreciation
                                FROM account_asset_asset aaa
                                LEFT JOIN account_asset_category aac ON aaa.category_id = aac.id
                                WHERE aaa.company_id = %s
                                {12}
                                GROUP BY aaa.category_id, aac.method_progress_factor; """.format(
                                    condition_for_daterange_cost_OB,
                                    condition_for_daterange_cost_OB,
                                    condition_for_daterange_cost,
                                    condition_for_daterange_cost,
                                    condition_for_daterange_cost,
                                    condition_for_daterange_cost,
                                    condition_for_daterange_accumulated_depreciation_OB,
                                    condition_for_daterange_accumulated_depreciation_OB,
                                    condition_for_daterange_accumulated_depreciation,
                                    condition_for_daterange_accumulated_depreciation,
                                    condition_for_daterange_accumulated_depreciation,
                                    condition_for_daterange_accumulated_depreciation,
                                    condition_for_daterange
                                ),
                            (company_id,))
        rows = self.env.cr.dictfetchall()
        for item in rows:
            item['closing_balance_cost'] = (
                float(item['opening_balance_cost']) + float(item['addition_cost'])
            ) - float(item['disposal_cost'])
            item['closing_balance_accumulated_depreciation'] = (
                float(item['opening_balance_accumulated_depreciation']) +
                float(item['depreciation_accumulated_depreciation'])
            ) - float(item['disposal_accumulated_depreciation'])
            item['net_book'] = item['closing_balance_cost'] - item['closing_balance_accumulated_depreciation']
        return rows

    @api.model
    def _get_schedule_totals(self, rows):
        keys = [
            'opening_balance_cost',
            'addition_cost',
            'disposal_cost',
            'closing_balance_cost',
            'opening_balance_accumulated_depreciation',
            'depreciation_accumulated_depreciation',
            'disposal_accumulated_depreciation',
            'closing_balance_accumulated_depreciation',
            'net_book',
        ]
        return dict((key, sum(float(row.get(key) or 0.0) for row in rows)) for key in keys)

    def get_previous_period_summary(self):
        self.ensure_one()
        previous_start_date, previous_end_date = self._get_previous_period_dates(
            self.search_start_date, self.search_end_date
        )
        rows = self._get_schedule_rows(
            previous_start_date,
            previous_end_date,
            self.env.company.id,
        )
        totals = self._get_schedule_totals(rows)
        totals.update({
            'label': 'W.D.V. %s' % datetime.strptime(previous_end_date, '%Y-%m-%d').strftime('%d %B %Y'),
            'search_start_date': previous_start_date,
            'search_end_date': previous_end_date,
        })
        return totals
