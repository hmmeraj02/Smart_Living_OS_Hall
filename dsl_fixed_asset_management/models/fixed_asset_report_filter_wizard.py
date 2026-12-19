# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
from datetime import datetime
from html import escape
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar


class FixedAssetReportWizard(models.TransientModel):
    _name = "fixed.asset.report.wizard"
    _description = "Fixed Asset Report Wizard"

    from_date = fields.Date(string = 'From Date')
    to_date = fields.Date(string = 'To Date')
    xls_file = fields.Binary("XLS File")
    xls_filename = fields.Char("XLS Filename")
    month = fields.Selection(
        string = 'Month',
        selection = [
            ('1', 'January'),
            ('2', 'February'),
            ('3', 'March'),
            ('4', 'April'),
            ('5', 'May'),
            ('6', 'June'),
            ('7', 'July'),
            ('8', 'August'),
            ('9', 'Setember'),
            ('10', 'October'),
            ('11', 'November'),
            ('12', 'December')
        ],
        default = ''
    )
    radio_selection = fields.Selection(
        string = 'Chose Report Type',
        selection = [
            ('0', 'Schedule'),
            ('1', 'Register'),
            ('2', 'Under Custody')
        ],
        default = '0'
    )

    ## Extended
    staff_name = fields.Char(string = 'Staff Name')
    staff_designation = fields.Char(string = 'Designation')
    location = fields.Char(string = 'Location')
    unit = fields.Char(string = 'Unit')
    staff_id = fields.Many2one("fixed.asset.under.custody.staff", string = 'Staff Name')
    staff_designation_id = fields.Many2one("fixed.asset.under.custody.designation", string = 'Designation')
    employee_id = fields.Many2one("hr.employee", string = 'Employee Name')
    employee_designation_id = fields.Many2one("hr.job", string = 'Designation')
    location_id = fields.Many2one("fixed.asset.under.custody.location", string = 'Asset Location')
    sub_location_id = fields.Many2one("fixed.asset.under.custody.location", string = 'Asset Sub Location')
    unit_id = fields.Many2one("fixed.asset.under.custody.unit", string = 'Unit')
    
    
    def action_fixed_asset_report_search_button(self):
        self.ensure_one()        
        name = _('Fixed Asset Report Search')

        company_id = self.env.company.id
        currency_id = self.env.company.currency_id.id
        month_search = self.month
        from_date_search = self.from_date
        to_date_search = self.to_date
        radio_selection_search = self.radio_selection
        search_start_date = datetime.now()
        search_end_date = datetime.now()

        
        ## Print Report
        if radio_selection_search == '0':
            if not from_date_search or not to_date_search:
                raise UserError("Please select date range.")
            else:
                search_start_date = str(from_date_search)
                search_end_date = str(to_date_search)

                ## Get Fixed Asset Schedule Report
                return self.print_fixed_asset_schedule_report(search_start_date, search_end_date, company_id, currency_id)
        elif radio_selection_search == '1':
            if not month_search:
                raise UserError("Please select month.")
            else:
                # search_month = month_search.capitalize()
                search_month = month_search

                ## Get Fixed Asset Schedule Report
                return self.print_fixed_asset_register_report(search_month, company_id, currency_id)
        elif radio_selection_search == '2':
            ## Get Fixed Asset Under Custody Report
            # return self.print_fixed_asset_under_custody_report_static_fields(company_id, currency_id)
            return self.print_fixed_asset_under_custody_report(company_id, currency_id)

    def action_fixed_asset_report_xls_button(self):
        self.ensure_one()
        if self.radio_selection != '0':
            raise UserError("XLS export is available for Schedule report only.")
        if not self.from_date or not self.to_date:
            raise UserError("Please select date range.")
        company_id = self.env.company.id
        search_start_date = str(self.from_date)
        search_end_date = str(self.to_date)
        report_model = self.env['fixed.asset.schedule.report']
        rows = report_model._get_schedule_rows(search_start_date, search_end_date, company_id)
        if not rows:
            raise UserError("No data found.")

        current_totals = report_model._get_schedule_totals(rows)
        previous_start_date, previous_end_date = report_model._get_previous_period_dates(
            search_start_date, search_end_date
        )
        previous_rows = report_model._get_schedule_rows(previous_start_date, previous_end_date, company_id)
        previous_totals = report_model._get_schedule_totals(previous_rows)

        category_model = self.env['account.asset.category']
        lines = []
        for row in rows:
            category = category_model.browse(row['category_id'])
            row['category_name'] = category.display_name
            lines.append(row)

        current_label = 'W.D.V. %s' % datetime.strptime(search_end_date, '%Y-%m-%d').strftime('%d %B %Y')
        previous_label = 'W.D.V. %s' % datetime.strptime(previous_end_date, '%Y-%m-%d').strftime('%d %B %Y')
        xls_content = self._get_schedule_xls_content(
            lines,
            current_totals,
            previous_totals,
            current_label,
            previous_label,
            search_start_date,
            search_end_date,
        )
        filename = 'fixed_asset_schedule_%s_to_%s.xls' % (search_start_date, search_end_date)
        self.write({
            'xls_file': base64.b64encode(xls_content.encode('utf-8')),
            'xls_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xls_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    def _format_xls_amount(self, amount):
        return '{:,.0f}'.format(float(amount or 0.0))

    def _get_schedule_xls_content(self, lines, current_totals, previous_totals, current_label, previous_label, search_start_date, search_end_date):
        headers = [
            'Particulars',
            'Opening<br/>Balance',
            'Addition during<br/>the Period',
            'Disposal during<br/>the Period',
            'Closing<br/>Balance',
            'Dep rate (%)',
            'Opening<br/>Balance',
            'Depreciation Charged<br/>during the Period',
            'Disposal during<br/>the Period',
            'Closing<br/>Balance',
            'Written Down<br/>Value',
        ]
        headers = [header.replace('<br/>', '\n') for header in headers]

        def text_cell(value, style='Text'):
            return '<Cell ss:StyleID="%s"><Data ss:Type="String">%s</Data></Cell>' % (
                style, escape(value or '')
            )

        def number_cell(value, style='Amount'):
            return '<Cell ss:StyleID="%s"><Data ss:Type="Number">%s</Data></Cell>' % (
                style, float(value or 0.0)
            )

        def blank_cell(style='Text'):
            return '<Cell ss:StyleID="%s"/>' % style

        def row(cells, height=None):
            height_attr = ' ss:Height="%s"' % height if height else ''
            return '<Row%s>%s</Row>' % (height_attr, ''.join(cells))

        body_rows = []
        for line in lines:
            body_rows.append(row([
                text_cell(line.get('category_name') or ''),
                number_cell(line.get('opening_balance_cost')),
                number_cell(line.get('addition_cost')),
                number_cell(line.get('disposal_cost')),
                number_cell(line.get('closing_balance_cost')),
                number_cell(line.get('rate'), 'Rate'),
                number_cell(line.get('opening_balance_accumulated_depreciation')),
                number_cell(line.get('depreciation_accumulated_depreciation')),
                number_cell(line.get('disposal_accumulated_depreciation')),
                number_cell(line.get('closing_balance_accumulated_depreciation')),
                number_cell(line.get('net_book')),
            ], 22))

        def total_row(label, totals, text_style, amount_style):
            return row([
                text_cell(label, text_style),
                number_cell(totals['opening_balance_cost'], amount_style),
                number_cell(totals['addition_cost'], amount_style),
                number_cell(totals['disposal_cost'], amount_style),
                number_cell(totals['closing_balance_cost'], amount_style),
                blank_cell(text_style),
                number_cell(totals['opening_balance_accumulated_depreciation'], amount_style),
                number_cell(totals['depreciation_accumulated_depreciation'], amount_style),
                number_cell(totals['disposal_accumulated_depreciation'], amount_style),
                number_cell(totals['closing_balance_accumulated_depreciation'], amount_style),
                number_cell(totals['net_book'], amount_style),
            ], 24)

        header_cells = ''.join(text_cell(header, 'Header') for header in headers)
        return """<?xml version="1.0" encoding="UTF-8"?>
<?mso-application progid="Excel.Sheet"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:o="urn:schemas-microsoft-com:office:office"
 xmlns:x="urn:schemas-microsoft-com:office:excel"
 xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:html="http://www.w3.org/TR/REC-html40">
 <Styles>
  <Style ss:ID="Title"><Alignment ss:Horizontal="Center" ss:Vertical="Center"/><Font ss:Bold="1" ss:Size="15"/></Style>
  <Style ss:ID="SubTitle"><Alignment ss:Horizontal="Center" ss:Vertical="Center"/><Font ss:Bold="1" ss:Size="13"/></Style>
  <Style ss:ID="Period"><Alignment ss:Horizontal="Center" ss:Vertical="Center"/><Font ss:Bold="1" ss:Size="11"/></Style>
  <Style ss:ID="Group"><Alignment ss:Horizontal="Center" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1"/></Borders><Font ss:Bold="1" ss:Size="12"/><Interior ss:Color="#BDD7EE" ss:Pattern="Solid"/></Style>
  <Style ss:ID="Header"><Alignment ss:Horizontal="Center" ss:Vertical="Center" ss:WrapText="1"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1"/></Borders><Font ss:Bold="1"/><Interior ss:Color="#E2F0D9" ss:Pattern="Solid"/></Style>
  <Style ss:ID="Text"><Alignment ss:Horizontal="Left" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1"/></Borders></Style>
  <Style ss:ID="Amount"><Alignment ss:Horizontal="Right" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1"/></Borders><NumberFormat ss:Format="#,##0"/></Style>
  <Style ss:ID="Rate"><Alignment ss:Horizontal="Center" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1"/></Borders><NumberFormat ss:Format="#,##0"/></Style>
  <Style ss:ID="CurrentText"><Alignment ss:Horizontal="Left" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="2"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="2"/></Borders><Font ss:Bold="1"/><Interior ss:Color="#FFFF00" ss:Pattern="Solid"/></Style>
  <Style ss:ID="CurrentAmount"><Alignment ss:Horizontal="Right" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="2"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="2"/></Borders><Font ss:Bold="1"/><Interior ss:Color="#FFFF00" ss:Pattern="Solid"/><NumberFormat ss:Format="#,##0"/></Style>
  <Style ss:ID="PreviousText"><Alignment ss:Horizontal="Left" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="2"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="2"/></Borders><Font ss:Bold="1"/><Interior ss:Color="#F4B183" ss:Pattern="Solid"/></Style>
  <Style ss:ID="PreviousAmount"><Alignment ss:Horizontal="Right" ss:Vertical="Center"/><Borders><Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="2"/><Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1"/><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="2"/></Borders><Font ss:Bold="1"/><Interior ss:Color="#F4B183" ss:Pattern="Solid"/><NumberFormat ss:Format="#,##0"/></Style>
 </Styles>
 <Worksheet ss:Name="Fixed Asset Schedule">
  <Table>
   <Column ss:Width="175"/><Column ss:Width="105"/><Column ss:Width="125"/><Column ss:Width="125"/><Column ss:Width="105"/><Column ss:Width="85"/><Column ss:Width="105"/><Column ss:Width="145"/><Column ss:Width="125"/><Column ss:Width="105"/><Column ss:Width="130"/>
   <Row ss:Height="24"><Cell ss:MergeAcross="10" ss:StyleID="Title"><Data ss:Type="String">%s</Data></Cell></Row>
   <Row ss:Height="22"><Cell ss:MergeAcross="10" ss:StyleID="SubTitle"><Data ss:Type="String">Fixed Assets Schedule</Data></Cell></Row>
   <Row ss:Height="20"><Cell ss:MergeAcross="10" ss:StyleID="Period"><Data ss:Type="String">For the period from %s to %s</Data></Cell></Row>
   <Row ss:Height="12"/>
   <Row ss:Height="24"><Cell ss:StyleID="Group"/><Cell ss:MergeAcross="3" ss:StyleID="Group"><Data ss:Type="String">Historical Cost</Data></Cell><Cell ss:StyleID="Group"/><Cell ss:MergeAcross="3" ss:StyleID="Group"><Data ss:Type="String">Depreciation</Data></Cell><Cell ss:StyleID="Group"><Data ss:Type="String">Net Book</Data></Cell></Row>
   <Row ss:Height="42">%s</Row>
   %s
   %s
   <Row ss:Height="12"/>
   %s
  </Table>
  <WorksheetOptions xmlns="urn:schemas-microsoft-com:office:excel">
   <FreezePanes/><FrozenNoSplit/><SplitHorizontal>6</SplitHorizontal><TopRowBottomPane>6</TopRowBottomPane>
  </WorksheetOptions>
 </Worksheet>
</Workbook>""" % (
            escape(self.env.company.name or ''),
            escape(search_start_date),
            escape(search_end_date),
            header_cells,
            ''.join(body_rows),
            total_row(current_label, current_totals, 'CurrentText', 'CurrentAmount'),
            total_row(previous_label, previous_totals, 'PreviousText', 'PreviousAmount'),
        )

    def print_fixed_asset_schedule_report(self, search_start_date, search_end_date, company_id, currency_id):
        res = self.env['fixed.asset.schedule.report']._get_schedule_rows(search_start_date, search_end_date, company_id)


        ## Clear existing table data
        self.env.cr.execute(""" DELETE FROM fixed_asset_schedule_report ; """)

        
        ## Push new data to the table
        for item in res:
            self.env['fixed.asset.schedule.report'].create({
                'category_id': item['category_id'],
                'currency_id': currency_id,
                'search_start_date': search_start_date,
                'search_end_date': search_end_date,

                'opening_balance_cost': item['opening_balance_cost'],
                'addition_cost': item['addition_cost'],
                'disposal_cost': item['disposal_cost'],
                'closing_balance_cost': item['closing_balance_cost'],

                'rate': item['rate'],

                'opening_balance_accumulated_depreciation': item['opening_balance_accumulated_depreciation'],
                'depreciation_accumulated_depreciation': item['depreciation_accumulated_depreciation'],
                'disposal_accumulated_depreciation': item['disposal_accumulated_depreciation'],
                'closing_balance_accumulated_depreciation': item['closing_balance_accumulated_depreciation'],

                'net_book': item['net_book']
            })
        
        
        ## Redirect to the Tree View or Export Report
        data = self.env['fixed.asset.schedule.report'].search([])
        if data:
            # return data.env['report'].get_action(data, 'dsl_fixed_asset_management.fixed_asset_schedule_report_template') ## v10.0
            return self.env.ref('dsl_fixed_asset_management.report_fixed_asset_schedule').report_action(data) ## v11.0
        else:
            raise UserError("No data found.")


    def print_fixed_asset_register_report(self, search_month, company_id, currency_id):
        now = datetime.now().date()
        days = calendar.monthrange(now.year, int(search_month))[1]
        search_start_date = datetime(now.year, int(search_month), 1).date().strftime('%Y-%m-%d')
        search_end_date = datetime(now.year, int(search_month), days).date().strftime('%Y-%m-%d')

        
        ## Get Month Name
        months = [ 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'Setember', 'October', 'November', 'December' ]
        month_name = months[int(search_month) - 1]
        month_name = month_name.capitalize()

        
        ## Get Fixed Asset Register
        condition_for_daterange = "AND (aadl.depreciation_date BETWEEN '" + search_start_date + "' AND '" + search_end_date + "')"
        condition_for_daterange_line = "AND (line.depreciation_date BETWEEN '" + search_start_date + "' AND '" + search_end_date + "')"
        self.env.cr.execute(""" SELECT 
                                    aac.id AS category_id
                                    , aaa.id AS asset_id
                                    , aaa.asset_code
                                    , aaa.barcode
                                    , aaa.name AS asset_name

                                    , aaa.date_of_purchase_approve
                                    , aaa.purchase_order_number
                                    , aaa.challan_number

                                    , aaa.manufacturer
                                    , aaa.serial_number
                                    , aaa.model_number

                                    , aaa.partner_id
                                    , aaa.warranty_guarantee_selection
                                    , aaa.warranty_guarantee_date_selection
                                    , faucl.name AS location
                                    , aaa.date_of_issue
                                    , ( CASE
                                        WHEN aac.method_progress_factor IS NULL THEN '0'
                                        ELSE CAST((aac.method_progress_factor * 100) AS int)
                                    END ) AS rate_of_depreciation

                                    , aaa.create_date AS purchase_date
                                    , aaa.value AS cost
                                    , ( CASE 
                                            WHEN (SELECT sum(line.depreciated_value) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' {0} AND asset.id = aaa.id) IS NULL THEN '0'
                                            ELSE (SELECT sum(line.depreciated_value) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' {1} AND asset.id = aaa.id)
                                    END ) AS accumulated_depreciation
                                    , ( CASE
                                        WHEN (SELECT sum(line.remaining_value) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' {2} AND asset.id = aaa.id) IS NULL THEN '0'
                                        ELSE (SELECT sum(line.remaining_value) FROM account_asset_depreciation_line line LEFT JOIN account_asset_asset asset ON line.asset_id = asset.id WHERE asset.state = 'open' {3} AND asset.id = aaa.id)
                                    END ) AS net_book
                                    , aaa.remarks
                                    , aaa.currency_id
                                    , aaa.company_id
                                FROM account_asset_depreciation_line aadl
                                LEFT JOIN account_asset_asset aaa ON aadl.asset_id = aaa.id
                                LEFT JOIN account_asset_category aac ON aaa.category_id = aac.id
                                LEFT JOIN res_partner part ON aaa.partner_id = part.id
                                LEFT JOIN fixed_asset_under_custody_staff faucs ON aaa.staff_id = faucs.id
                                LEFT JOIN fixed_asset_under_custody_designation faucd ON aaa.staff_designation_id = faucd.id
                                LEFT JOIN fixed_asset_under_custody_location faucl ON aaa.location_id = faucl.id
                                LEFT JOIN fixed_asset_under_custody_unit faucu ON aaa.unit_id = faucu.id
                                WHERE aaa.company_id = %s
                                {4}
                                GROUP BY aaa.id
                                        , aac.id
                                        , aaa.asset_code
                                        , aaa.name
                                        , aaa.manufacturer
                                        , aaa.serial_number
                                        , aaa.model_number
                                        , aaa.create_date
                                        , aaa.currency_id
                                        , aaa.company_id
                                        
                                        , aaa.date_of_purchase_approve
                                        , aaa.purchase_order_number
                                        , aaa.challan_number
                                        , aaa.warranty_guarantee_selection
                                        , aaa.warranty_guarantee_date_selection
                                        , faucl.name
                                        , aaa.date_of_issue
                                        , aaa.remarks; """.format(
                                                                        condition_for_daterange_line,
                                                                        condition_for_daterange_line,
                                                                        condition_for_daterange_line,
                                                                        condition_for_daterange_line,
                                                                        condition_for_daterange
                                                                    ), (company_id,))
        res = self.env.cr.dictfetchall()


        ## Clear existing table data
        self.env.cr.execute(""" DELETE FROM fixed_asset_register_report ; """)

        
        ## Push new data to the table
        for item in res:
            self.env['fixed.asset.register.report'].create({
                'category_id': item['category_id'],
                'asset_id': item['asset_id'],
                'asset_code': item['asset_code'],
                'barcode': item['barcode'],
                'asset_name': item['asset_name'],

                'purchase_approve_date': item['date_of_purchase_approve'],
                'purchase_order_number': item['purchase_order_number'],
                'challan_number': item['challan_number'],
                
                'manufacturer': item['manufacturer'],
                'serial_number': item['serial_number'],
                'model_number': item['model_number'],

                'partner_id': item['partner_id'],
                'warranty_guarantee': item['warranty_guarantee_selection'],
                'warranty_guarantee_date': item['warranty_guarantee_date_selection'],
                'location': item['location'],
                'issue_date': item['date_of_issue'],
                'rate_of_depreciation': item['rate_of_depreciation'],
                
                'purchase_date': item['purchase_date'],
                'cost': item['cost'],
                'accumulated_depreciation': item['accumulated_depreciation'],
                'net_book': item['net_book'],

                'remarks': item['remarks'],
                'month': month_name,
                'currency_id': currency_id
            })
        
        
        ## Redirect to the Tree View or Export Report
        data = self.env['fixed.asset.register.report'].search([])
        if data:
            # return data.env['report'].get_action(data, 'dsl_fixed_asset_management.fixed_asset_register_report_template1') ##v10.0
            return self.env.ref('dsl_fixed_asset_management.report_fixed_asset_register1').report_action(data) ## v11.0
        else:
            raise UserError("No data found.")


    def print_fixed_asset_under_custody_report(self, company_id, currency_id):
        domain = []
        location = ""
        emp_search = False
        location_search = False
        sub_location_search = False
        if self.employee_id:
            domain.append(('employee_id','=',self.employee_id.id))
            emp_search = True
        if self.location_id:
            domain.append(('location_id','=',self.location_id.id))
            location = location + self.location_id.name
            location_search = True
        if self.sub_location_id:
            domain.append(('sub_location_id','=',self.sub_location_id.id))
            sub_location_search = True

        self.env.cr.execute(""" DELETE FROM fixed_asset_under_custody_report ; """)
        all_asset_ids = self.env['account.asset.asset'].search(domain)
        for asset in all_asset_ids:
            self.env['fixed.asset.under.custody.report'].create({
                'emp_search': emp_search,
                'location_search': location_search,
                'sub_location_search': sub_location_search,
                'staff_name': asset.employee_id.name,
                'employee_id': asset.employee_id.id,
                'asset_id': asset.id,
                'asset_code': asset.asset_code,
                'remarks': asset.remarks,
                'company_id': company_id,
                'currency_id': currency_id
            })
        
        
        ## Redirect to the Tree View or Export Report
        data = self.env['fixed.asset.under.custody.report'].search([])
        if data:
            # return data.env['report'].get_action(data, 'dsl_fixed_asset_management.fixed_asset_under_custody_report_template') ##v10.0
            return self.env.ref('dsl_fixed_asset_management.report_fixed_asset_under_custody').report_action(data) ## v11.0
        else:
            raise UserError("No data found.")


    def print_fixed_asset_under_custody_report_static_fields(self, company_id, currency_id):

        ## Parameter Initialize
        staff_name_search = self.staff_name
        staff_designation_search = self.staff_designation
        location_search = self.location
        unit_search = self.unit


        ## Get Fixed Asset Under Custody
        condition = " aaa.company_id = " + str(company_id)
        if staff_name_search:
            condition = condition + " AND aaa.staff_name LIKE '" + staff_name_search + "%' "
        if staff_designation_search:
            condition = condition + " AND aaa.staff_designation LIKE '" + staff_designation_search + "%' "
        if location_search:
            condition = condition + " AND aaa.location LIKE '" + location_search + "%' "
        if unit_search:
            condition = condition + " AND aaa.unit LIKE '" + unit_search + "%' "
        self.env.cr.execute(""" SELECT 
                                    aaa.id AS asset_id
                                    , aaa.asset_code
                                    , aaa.barcode
                                    , aaa.name AS asset_name
                                    , aaa.remarks

                                    , aaa.staff_name
                                    , aaa.staff_designation
                                    , aaa.location
                                    , aaa.unit
                                    
                                    , aaa.company_id
                                    , aaa.currency_id
                                FROM account_asset_asset aaa
                                WHERE {0}; """.format(condition))
        res = self.env.cr.dictfetchall()


        ## Clear existing table data
        self.env.cr.execute(""" DELETE FROM fixed_asset_under_custody_report ; """)

        
        ## Push new data to the table
        for item in res:
            self.env['fixed.asset.under.custody.report'].create({
                'staff_name': item['staff_name'],
                'staff_designation': item['staff_designation'],
                'location': item['location'],
                'unit': item['unit'],

                'asset_id': item['asset_id'],
                'asset_code': item['asset_code'],
                'barcode': item['barcode'],
                'asset_name': item['asset_name'],
                'remarks': item['remarks'],

                'company_id': item['company_id'],
                'currency_id': currency_id
            })
        
        
        ## Redirect to the Tree View or Export Report
        data = self.env['fixed.asset.under.custody.report'].search([])
        if data:
            # return data.env['report'].get_action(data, 'dsl_fixed_asset_management.fixed_asset_under_custody_report_template') ## v10.0
            return self.env.ref('dsl_fixed_asset_management.report_fixed_asset_under_custody').report_action(data) ## v11.0
        else:
            raise UserError("No data found.")
