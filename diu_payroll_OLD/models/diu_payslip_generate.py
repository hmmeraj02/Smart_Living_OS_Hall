# -*- coding: utf-8 -*-
import babel
from datetime import date, datetime, time
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    employee = fields.Char(string='Employee ID', related="employee_id.employee_id", store=True, tracking=True)
    state = fields.Selection(selection_add=[
        ('apply', 'Apply'),
        ('approve', 'Approve'),
        ('process', 'Process')
    ], tracking=True)
    track_state = fields.Selection([
        ('draft', 'Draft'),
        ('apply', 'Apply'),
        ('approve', 'Approve'),
        ('process', 'Process'),
        ('done', 'Done'),
        ('close', 'Close'),
    ], string='Status payslip', index=True, readonly=True, copy=False, default='draft', tracking=True)
    salary_disbursement = fields.Boolean(string='Salary Disbursement', default=False)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get('date_from') and values.get('employee_id'):
                payroll = self.env['hr.payslip'].sudo().search([
                    ('date_from', '=', values['date_from']),
                    ('employee_id', '=', values['employee_id'])
                ])
                if payroll:
                    raise ValidationError(_("Duplicate payslip for employee %s on %s") % (values.get('name', ''), values['date_from']))
        return super().create(vals_list)

    def compute_sheet(self):
        """Backward compatibility for compute_sheet"""
        return self.action_compute_sheet()

    def action_compute_sheet(self):
        """Preserve already computed/imported payslip lines when confirming via Salary Done."""
        if self.env.context.get('skip_recompute_if_lines'):
            slips_to_compute = self.filtered(lambda s: not s.line_ids)
            slips_without_number = (self - slips_to_compute).filtered(lambda s: not s.number)
            for slip in slips_without_number:
                slip.write({'number': self.env['ir.sequence'].next_by_code('salary.slip')})
            if not slips_to_compute:
                return True
            return super(HrPayslip, slips_to_compute).action_compute_sheet()
        return super().action_compute_sheet()

    def _get_payslip_lines(self, contract_ids, payslip_id):
        def _sum_salary_rule_category(localdict, category, amount):
            if category.parent_id:
                localdict = _sum_salary_rule_category(localdict, category.parent_id, amount)
            localdict['categories'].dict[category.code] = category.code in localdict['categories'].dict and \
                                                          localdict['categories'].dict[category.code] + amount or amount
            return localdict

        class BrowsableObject(object):
            def __init__(self, employee_id, d, env):
                self.employee_id = employee_id
                self.dict = d
                self.env = env

            def __getattr__(self, attr):
                return attr in self.dict and self.dict.__getitem__(attr) or 0.0

        class InputLine(BrowsableObject):
            def sum(self, code, from_date, to_date=None):
                if to_date is None:
                    to_date = fields.Date.today()
                self.env.cr.execute("""
                    SELECT sum(amount) as sum
                    FROM hr_payslip as hp, hr_payslip_input as pi
                    WHERE hp.employee_id = %s AND hp.state = 'done'
                    AND hp.date_from >= %s AND hp.date_to <= %s AND hp.id = pi.payslip_id AND pi.code = %s""",
                                    (self.employee_id, from_date, to_date, code))
                return self.env.cr.fetchone()[0] or 0.0

        class WorkedDays(BrowsableObject):
            def _sum(self, code, from_date, to_date=None):
                if to_date is None:
                    to_date = fields.Date.today()
                self.env.cr.execute("""
                    SELECT sum(number_of_days) as number_of_days, sum(number_of_hours) as number_of_hours
                    FROM hr_payslip as hp, hr_payslip_worked_days as pi
                    WHERE hp.employee_id = %s AND hp.state = 'done'
                    AND hp.date_from >= %s AND hp.date_to <= %s AND hp.id = pi.payslip_id AND pi.code = %s""",
                                    (self.employee_id, from_date, to_date, code))
                return self.env.cr.fetchone()

            def sum(self, code, from_date, to_date=None):
                res = self._sum(code, from_date, to_date)
                return res and res[0] or 0.0

            def sum_hours(self, code, from_date, to_date=None):
                res = self._sum(code, from_date, to_date)
                return res and res[1] or 0.0

        class Payslips(BrowsableObject):
            def sum(self, code, from_date, to_date=None):
                if to_date is None:
                    to_date = fields.Date.today()
                self.env.cr.execute("""SELECT sum(case when hp.credit_note = False then (pl.total) else (-pl.total) end)
                            FROM hr_payslip as hp, hr_payslip_line as pl
                            WHERE hp.employee_id = %s AND hp.state = 'done'
                            AND hp.date_from >= %s AND hp.date_to <= %s AND hp.id = pl.slip_id AND pl.code = %s""",
                                    (self.employee_id, from_date, to_date, code))
                res = self.env.cr.fetchone()
                return res and res[0] or 0.0

        result_dict = {}
        rules_dict = {}
        worked_days_dict = {}
        inputs_dict = {}
        blacklist = []
        payslip = self.env['hr.payslip'].browse(payslip_id)
        category_name = ''
        if payslip.payslip_run_id and payslip.payslip_run_id.salary_category_id:
            category_name = payslip.payslip_run_id.salary_category_id.name

        for worked_days_line in payslip.worked_days_line_ids:
            worked_days_dict[worked_days_line.code] = worked_days_line
        for input_line in payslip.input_line_ids:
            inputs_dict[input_line.code] = input_line

        categories = BrowsableObject(payslip.employee_id.id, {}, self.env)
        inputs = InputLine(payslip.employee_id.id, inputs_dict, self.env)
        worked_days = WorkedDays(payslip.employee_id.id, worked_days_dict, self.env)
        payslips = Payslips(payslip.employee_id.id, payslip, self.env)
        rules = BrowsableObject(payslip.employee_id.id, rules_dict, self.env)

        baselocaldict = {'categories': categories, 'rules': rules, 'payslip': payslips, 'worked_days': worked_days,
                         'inputs': inputs}
        contracts = self.env['hr.contract'].browse(contract_ids)
        if len(contracts) == 1 and payslip.struct_id:
            structure_ids = list(set(payslip.struct_id._get_parent_structure().ids))
            rule_ids = self.env['hr.payroll.structure'].browse(structure_ids).get_all_rules()
            if category_name == 'Festival Allowance':
                contract_structures = contracts.get_all_structures()
                contract_rule_ids = self.env['hr.payroll.structure'].browse(contract_structures).get_all_rules()
                if contract_rule_ids:
                    rule_ids.append(contract_rule_ids[0])
        else:
            structure_ids = contracts.get_all_structures()
            rule_ids = self.env['hr.payroll.structure'].browse(structure_ids).get_all_rules()

        sorted_rule_ids = [id for id, sequence in sorted(rule_ids, key=lambda x: x[1])]
        sorted_rules = self.env['hr.salary.rule'].browse(sorted_rule_ids)

        for contract in contracts:
            employee = contract.employee_id
            localdict = dict(baselocaldict, employee=employee, contract=contract)
            for rule in sorted_rules:
                key = rule.code + '-' + str(contract.id)
                localdict['result'] = None
                localdict['result_qty'] = 1.0
                localdict['result_rate'] = 100
                if rule._satisfy_condition(localdict) and rule.id not in blacklist:
                    amount, qty, rate = rule._compute_rule(localdict)
                    previous_amount = rule.code in localdict and localdict[rule.code] or 0.0
                    tot_rule = amount * qty * rate / 100.0
                    localdict[rule.code] = tot_rule
                    rules_dict[rule.code] = rule
                    localdict = _sum_salary_rule_category(localdict, rule.category_id, tot_rule - previous_amount)

                    result_dict[key] = {
                        'salary_rule_id': rule.id,
                        'contract_id': contract.id,
                        'name': rule.name,
                        'code': rule.code,
                        'category_id': rule.category_id.id,
                        'sequence': rule.sequence,
                        'appears_on_payslip': rule.appears_on_payslip,
                        'condition_select': rule.condition_select,
                        'condition_python': rule.condition_python,
                        'condition_range': rule.condition_range,
                        'condition_range_min': rule.condition_range_min,
                        'condition_range_max': rule.condition_range_max,
                        'amount_select': rule.amount_select,
                        'amount_fix': rule.amount_fix,
                        'amount_python_compute': rule.amount_python_compute,
                        'amount_percentage': rule.amount_percentage,
                        'amount_percentage_base': rule.amount_percentage_base,
                        'register_id': rule.register_id.id,
                        'amount': amount,
                        'employee_id': contract.employee_id.id,
                        'quantity': qty,
                        'rate': rate,
                    }
                else:
                    blacklist += [id for id, seq in rule._recursive_search_of_rules()]

        return list(result_dict.values())

    def apply_approve_request(self):
        for line in self:
            salary_apply = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', line.id)])
            if salary_apply:
                salary_apply.unlink()
            approve_emp_id = line.employee_id.parent_id.id if line.employee_id.parent_id else line.employee_id.id
            self.env['diu_payroll.salary_apply_approve'].sudo().create({
                'name': line.name,
                'payslip_id': line.id,
                'payslip_sheet_id': line.payslip_run_id.id if line.payslip_run_id else False,
                'apply_employee_id': line.employee_id.id,
                'approve_employee_id': approve_emp_id,
                'start_date': line.payslip_run_id.application_date_start if line.payslip_run_id else False,
                'end_date': line.payslip_run_id.application_date_end if line.payslip_run_id else False,
                'state': "draft"
            })

    def salary_apply(self):
        for line in self:
            line.write({'track_state': 'apply'})
            salary_apply_approve = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', line.id)])
            salary_apply_approve.write({'state': 'apply'})

    def salary_disbursement_action(self):
        for line in self:
            line.write({'salary_disbursement': True})

    def salary_disbursement_not_action(self):
        for line in self:
            line.write({'salary_disbursement': False})

    def salary_approve(self):
        for line in self:
            line.write({'track_state': 'approve'})
            salary_apply_approve = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', line.id)])
            if salary_apply_approve:
                salary_apply_approve.write({'state': 'approve'})

    def reset_to_draft(self):
        for line in self:
            salary_apply_app = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', line.id)])
            if salary_apply_app:
                salary_apply_app.write({'state': 'draft'})
            line.write({
                'track_state': 'draft',
                'state': 'draft',
            })

    def _get_employee_partner(self):
        """Return the res.partner record associated with the payslip's employee."""
        self.ensure_one()
        employee = self.employee_id.sudo()
        if not employee:
            return self.env['res.partner']
        if not employee.work_contact_id and not employee.user_id:
            employee._create_work_contacts()
        return employee.work_contact_id or employee.user_id.partner_id

    def _sync_payslip_move_partner(self):
        """Ensure all journal items of the payslip's accounting entry have the employee's partner set."""
        for slip in self:
            move = getattr(slip, 'move_id', False)
            if not move or not slip.employee_id:
                continue
            partner = slip._get_employee_partner()
            if not partner:
                continue
            lines_without_partner = move.sudo().line_ids.filtered(lambda l: not l.partner_id)
            if lines_without_partner:
                lines_without_partner.write({'partner_id': partner.id})

    def init(self):
        super().init()
        if 'move_id' in self._fields:
            payslips = self.sudo().search([
                ('move_id', '!=', False),
                ('employee_id', '!=', False),
            ])
            for slip in payslips:
                try:
                    if any(not line.partner_id for line in slip.move_id.line_ids):
                        slip._sync_payslip_move_partner()
                except Exception:
                    continue

    def write(self, vals):
        res = super().write(vals)
        if 'move_id' in vals and vals.get('move_id'):
            self._sync_payslip_move_partner()
        return res

    def action_payslip_done(self):
        res = super().action_payslip_done()
        self._sync_payslip_move_partner()
        return res

    def unlink(self):
        for line in self:
            self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', line.id)]).unlink()
        return super(HrPayslip, self).unlink()


class HrPayslipLine(models.Model):
    _inherit = 'hr.payslip.line'

    def _get_partner_id(self, credit_account):
        """Return the employee's partner for both debit and credit journal item lines."""
        self.ensure_one()
        register_partner = self.salary_rule_id.register_id.partner_id or self.register_id.partner_id
        if register_partner:
            return register_partner.id
        if self.slip_id:
            partner = self.slip_id._get_employee_partner()
            if partner:
                return partner.id
        employee = self.employee_id.sudo()
        if employee:
            if not employee.work_contact_id and not employee.user_id:
                employee._create_work_contacts()
            partner = employee.work_contact_id or employee.user_id.partner_id
            if partner:
                return partner.id
        return super()._get_partner_id(credit_account) if hasattr(super(), '_get_partner_id') else False


class HrPayslipEmployees(models.TransientModel):
    _inherit = 'hr.payslip.employees'

    def compute_sheet(self):
        """Backward compatibility redirect to action_compute_sheet"""
        return self.action_compute_sheet()

    def action_compute_sheet(self):
        payslips = self.env['hr.payslip']
        [data] = self.read()
        active_id = self.env.context.get('active_id')
        run_data = {}
        if active_id:
            run_rec = self.env['hr.payslip.run'].browse(active_id)
            run_data = {
                'date_start': run_rec.date_start,
                'date_end': run_rec.date_end,
                'credit_note': run_rec.credit_note,
                'salary_category_id': run_rec.salary_category_id.id if run_rec.salary_category_id else False,
            }
        from_date = run_data.get('date_start')
        to_date = run_data.get('date_end')

        if not data['employee_ids']:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))
        for employee in self.env['hr.employee'].browse(data['employee_ids']):
            slip_data = self.env['hr.payslip'].onchange_employee_id(from_date, to_date, employee.id, contract_id=False)
            salary_name = ''
            struct_id = False
            if run_data.get('salary_category_id'):
                salary_category_id = self.env['diu_payroll.payslip.category'].sudo().browse(run_data.get('salary_category_id'))
                if salary_category_id.exists():
                    ttyme = datetime.combine(fields.Date.from_string(from_date), time.min)
                    locale = self.env.context.get('lang') or 'en_US'
                    cat_name = salary_category_id.name or ''
                    date_str = babel.dates.format_date(date=ttyme, format='MMMM-y', locale=locale)
                    salary_name = _('%s Slip of %s for %s') % (cat_name, employee.name, tools.ustr(date_str))
                    if salary_category_id.struct_id:
                        struct_id = salary_category_id.struct_id.id
            else:
                struct_id = slip_data['value'].get('struct_id')
                salary_name = slip_data['value'].get('name')

            res = {
                'employee_id': employee.id,
                'name': salary_name,
                'struct_id': struct_id,
                'contract_id': slip_data['value'].get('contract_id'),
                'payslip_run_id': active_id,
                'input_line_ids': [(0, 0, x) for x in slip_data['value'].get('input_line_ids', [])],
                'worked_days_line_ids': [(0, 0, x) for x in slip_data['value'].get('worked_days_line_ids', [])],
                'date_from': from_date,
                'date_to': to_date,
                'credit_note': run_data.get('credit_note'),
                'company_id': employee.company_id.id,
            }
            payslips += self.env['hr.payslip'].create(res)
        payslips.action_compute_sheet()
        return {'type': 'ir.actions.act_window_close'}


class SalaryInvoicesItems(models.Model):
    _name = 'salary.invoice.items'
    _description = 'Salary Invoices'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one(comodel_name='res.partner', string='Partner')
    invoice_items = fields.Many2many(comodel_name='product.product', domain=[('type', '=', 'service')], required=True)

    @api.model_create_multi
    def create(self, vals_list):
        if self.search([]):
            raise UserError(_('You cannot create more than one record for Salary Invoice Items.'))
        return super().create(vals_list)


class DiuPayslipGenerate(models.Model):
    _inherit = 'hr.payslip.run'
    _order = "id desc"

    slip_ids = fields.One2many('hr.payslip', 'payslip_run_id', string='Payslips', readonly=False, tracking=True)
    state = fields.Selection(selection_add=[
        ('apply_approve', 'Apply and Approve'),
        ('process', 'Process'),
        ('done', 'Done')
    ], tracking=True)

    payslip_run_parent_id = fields.Many2one('hr.payslip.run', "Parent", tracking=True)
    salary_category_id = fields.Many2one('diu_payroll.payslip.category', "Salary Category", tracking=True)

    application_date_start = fields.Datetime(string='Application Start', tracking=True)
    application_date_end = fields.Datetime(string='Application End', tracking=True)

    apply_employee = fields.Integer(string='Apply Employee', store=True, compute='_compute_apply')
    approve_employee = fields.Integer(string='Approve Employee', store=True, compute='_compute_approve')

    payslip_signature_ids = fields.One2many(
        'diu_payroll.payslip.signature', compute="_compute_value", string="Payslip Signatures"
    )
    compile_all = fields.Boolean(string="Compile All", default=False, tracking=True)

    seq_year = fields.Integer(string="Year", compute="_get_year_month", store=True, tracking=True)
    seq_month = fields.Char(string="Month", compute="_get_year_month", store=True, tracking=True)
    batch_sequence = fields.Char(string="Batch Sequence", tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', readonly=True, copy=False,
        default=lambda self: self.env.company, tracking=True
    )

    def _compute_value(self):
        signatures = self.env['diu_payroll.payslip.signature'].sudo().search([])
        for line in self:
            line.payslip_signature_ids = signatures

    def process_all_payslips(self):
        """Process salary workflow for all payslips in the batch and set compile_all to True."""
        for run in self:
            for payslip in run.slip_ids:
                payslip.salary_apply()
                payslip.salary_approve()
                payslip.salary_disbursement_action()
            run.compile_all = True

    def init(self):
        super().init()
        self.env.cr.execute("""
            UPDATE hr_payslip_run
               SET company_id = %s
             WHERE company_id IS NULL
        """, (self.env.company.id,))

    @api.depends('slip_ids.track_state')
    def _compute_apply(self):
        for line in self:
            line.apply_employee = self.env['hr.payslip'].search_count([
                ('payslip_run_id', '=', line.id),
                ('track_state', '=', 'apply')
            ])

    @api.depends('slip_ids.track_state')
    def _compute_approve(self):
        for line in self:
            line.approve_employee = self.env['hr.payslip'].search_count([
                ('payslip_run_id', '=', line.id),
                ('track_state', '=', 'approve')
            ])

    @api.depends('date_start')
    def _get_year_month(self):
        for item in self:
            if item.date_start:
                item.seq_year = int(item.date_start.strftime("%Y"))
                item.seq_month = item.date_start.strftime("%b")
            else:
                item.seq_year = 0
                item.seq_month = False

    def set_sequence(self):
        for item in self:
            if not item.date_start:
                continue
            year = item.date_start.strftime("%Y")
            month = item.date_start.strftime("%b")
            seq = self.env['hr.payslip.run'].search_count([
                ('seq_year', '=', int(year)),
                ('seq_month', '=', month)
            ])
            complete_sequence = f"{month}-{year}-{seq}"
            exist = self.env['hr.payslip.run'].search([('batch_sequence', '=', complete_sequence)])
            increment = 0
            while exist:
                increment += 1
                complete_sequence = f"{month}-{year}-{seq + increment}"
                exist = self.env['hr.payslip.run'].search([('batch_sequence', '=', complete_sequence)])
            item.batch_sequence = complete_sequence
        return True

    def canceled_progressbar(self):
        return {
            'name': _('Are you sure?'),
            'type': 'ir.actions.act_window',
            'res_model': 'diu_payroll.confirm_wizard',
            'view_mode': 'form',
            'target': 'new',
        }

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if not rec.batch_sequence and rec.date_start:
                rec.set_sequence()
        return records

    def delete_data(self):
        for line in self:
            self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_sheet_id', '=', line.id)]).unlink()

    def re_generate(self):
        for line in self:
            payslips = self.env['hr.payslip'].sudo().search([('payslip_run_id', '=', line.id)])
            payslips.action_compute_sheet()

    def generate_salary_apply_approve(self):
        for line in self:
            for employee_line in line.slip_ids:
                salary_apply = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', employee_line.id)])
                if not salary_apply:
                    approve_emp_id = employee_line.employee_id.parent_id.id if employee_line.employee_id.parent_id else employee_line.employee_id.id
                    self.env['diu_payroll.salary_apply_approve'].sudo().create({
                        'name': employee_line.name,
                        'payslip_id': employee_line.id,
                        'payslip_sheet_id': line.id,
                        'apply_employee_id': employee_line.employee_id.id,
                        'approve_employee_id': approve_emp_id,
                        'start_date': line.application_date_start,
                        'end_date': line.application_date_end,
                        'state': "draft"
                    })
            line.state = "apply_approve"

    def salary_process(self):
        for line in self:
            payslip_run_id = line.copy()
            checkv = True
            for slip in line.slip_ids:
                salary_apply_app = self.env['diu_payroll.salary_apply_approve'].sudo().search([
                    ('payslip_id', '=', slip.id),
                    ('apply_employee_id', '=', slip.employee_id.id)
                ])
                if slip.salary_disbursement:
                    salary_apply_app.write({'state': 'process'})
                    slip.track_state = 'process'
                else:
                    slip.payslip_run_id = payslip_run_id.id
                    payslip_run_id.state = 'draft'
                    checkv = False

            if checkv:
                payslip_run_id.unlink()
            line.state = 'process'

    def salary_done(self):
        for line in self:
            for employee_line in line.slip_ids:
                salary_apply_app = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', employee_line.id)])
                if salary_apply_app:
                    salary_apply_app.write({'state': 'done'})
                if (
                    'journal_id' in employee_line._fields
                    and not employee_line.journal_id
                    and 'journal_id' in line._fields
                    and line.journal_id
                ):
                    employee_line.journal_id = line.journal_id.id
                has_accounting_entry = (
                    'move_id' in employee_line._fields
                    and employee_line.move_id
                    and employee_line.move_id.state != 'cancel'
                )
                if not has_accounting_entry and (
                    employee_line.state != 'done' or 'move_id' in employee_line._fields
                ):
                    employee_line.with_context(skip_recompute_if_lines=True).action_payslip_done()
                elif employee_line.state != 'done':
                    employee_line.state = 'done'
                employee_line.track_state = 'done'
            line.state = 'done'

    def reset_to_draft(self):
        for line in self:
            for employee_line in line.slip_ids:
                salary_apply_app = self.env['diu_payroll.salary_apply_approve'].sudo().search([('payslip_id', '=', employee_line.id)])
                if salary_apply_app:
                    salary_apply_app.write({'state': 'draft'})
                employee_line.write({
                    'track_state': 'draft',
                    'state': 'draft',
                })
            line.write({
                'state': 'draft',
                'compile_all': False,
            })

    def split_applied(self):
        for line in self:
            payslip_run_id = line.copy()
            for slip in line.slip_ids:
                if getattr(slip, 'application_state', False) == "applied":
                    slip.payslip_run_id = payslip_run_id.id
            line.payslip_run_parent_id = payslip_run_id.id
            payslip_run_id.state = 'split'


class DiuPayslipCategory(models.Model):
    _name = 'diu_payroll.payslip.category'
    _description = 'Salary Category'

    name = fields.Char(string='Name', required=True)
    struct_id = fields.Many2one('hr.payroll.structure', string='Salary Structure')
