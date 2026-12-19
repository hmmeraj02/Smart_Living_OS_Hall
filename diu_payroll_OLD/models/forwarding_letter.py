# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    from num2words import num2words
except ImportError:
    num2words = None


class ForwardingLetterTemplate(models.Model):
    _name = 'forwarding.letter.template'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Forwarding Letter Template'
    _rec_name = 'name'

    name = fields.Char("Template", tracking=True)
    letter_content = fields.Html('Certificate Content')
    template_employee = fields.Many2many(comodel_name='hr.employee', string='Employee')


class ForwardingLetter(models.Model):
    _name = 'forwarding.letter'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Forwarding Letter'
    _order = 'id desc'

    name = fields.Char(string='Name', required=True, readonly=True, default='/', copy=False, tracking=True)
    partner_id = fields.Many2one('res.partner', string='Contact', tracking=True)
    email_id = fields.Char(related='partner_id.email', string="Email", store=True, readonly=True)
    address_id = fields.Char(related='partner_id.city', string="Address", store=True, readonly=True)
    date = fields.Date('Date', default=fields.Date.today, tracking=True)
    letter_content = fields.Html('Letter Content')
    print_header_in_report = fields.Boolean(string="Print Header", default=False)
    template_id = fields.Many2one('forwarding.letter.template', string="Letter Template", required=True, tracking=True)
    hide_email_button = fields.Boolean(default=False)
    batch_number = fields.Many2one(comodel_name='hr.payslip.run', string='Batch Name', tracking=True)
    attachment_data = fields.Binary(string='Attach File')
    attachment_name = fields.Char(string="Attachment Filename")
    employee_ids = fields.One2many('employee.forwarding.letter', 'forwarding_letter_id', string='Employees')
    subtotal = fields.Float('Subtotal', compute='_compute_subtotal', store=True)
    amount_in_words = fields.Char(
        string='Amount in Words', compute='_compute_amount_in_words', store=True, readonly=True
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
    ], string='Status', default="draft", tracking=True)

    @api.depends('subtotal')
    def _compute_amount_in_words(self):
        for record in self:
            if record.subtotal:
                if num2words:
                    record.amount_in_words = num2words(record.subtotal, lang='en').capitalize() + " Taka Only"
                else:
                    record.amount_in_words = f"{record.subtotal:,.2f} Taka Only"
            else:
                record.amount_in_words = "Zero Taka Only"

    @api.depends('employee_ids.salary_amount')
    def _compute_subtotal(self):
        for record in self:
            record.subtotal = sum(record.employee_ids.mapped('salary_amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code('forwarding.letter') or '/'
        return super().create(vals_list)

    def action_done(self):
        self.write({'state': 'done'})

    @api.onchange('template_id')
    def onchange_template(self):
        if self.template_id:
            self.letter_content = self.template_id.letter_content
            self.employee_ids = [(5, 0, 0)]
            new_employee_lines = []
            for employee in self.template_id.template_employee:
                new_employee_lines.append((0, 0, {'employee': employee.id}))
            self.employee_ids = new_employee_lines
        else:
            self.letter_content = ''
            self.employee_ids = [(5, 0, 0)]

    def action_print_attachment(self):
        report = self.env.ref('diu_payroll_OLD.report_letter_management', raise_if_not_found=False) or \
                 self.env.ref('diu_payroll.report_letter_management', raise_if_not_found=False)
        if not report:
            raise UserError(_("Forwarding Letter report action not found."))
        return report.report_action(self)

    def reset_to_draft(self):
        self.write({
            'state': 'draft',
            'hide_email_button': False,
        })

    def send_email(self):
        self.ensure_one()
        if not self.email_id:
            raise UserError(_("No email address specified for the contact."))

        subject = f"Batch Number: {self.batch_number.name if self.batch_number else 'N/A'}"
        date_str = fields.Date.to_string(self.date)

        letter_content = f"""
            <div style="margin-bottom: 0;">
                <span>{self.letter_content or ''}</span>
            </div>
        """

        employee_table = """
            <table style="width: 100%; border-collapse: collapse; border: 1px solid black;">
                <thead>
                    <tr>
                        <th style="border: 1px solid black; padding: 8px; text-align: center;">S/N</th>
                        <th style="border: 1px solid black; padding: 8px; text-align: center;">Employee Name</th>
                        <th style="border: 1px solid black; padding: 8px; text-align: center;">Account Number</th>
                        <th style="border: 1px solid black; padding: 8px; text-align: center;">Salary Amount</th>
                    </tr>
                </thead>
                <tbody>
        """

        for index, line in enumerate(self.employee_ids, start=1):
            employee_table += f"""
                <tr>
                    <td style="border: 1px solid black; padding: 8px; text-align: center;">{index}</td>
                    <td style="border: 1px solid black; padding: 8px;">{line.employee.name or ''}</td>
                    <td style="border: 1px solid black; padding: 8px; text-align: center;">{line.account_number or ''}</td>
                    <td style="border: 1px solid black; padding: 8px; text-align: center;">{line.salary_amount or 0.0}</td>
                </tr>
            """

        employee_table += f"""
                </tbody>
                <tfoot>
                    <tr>
                        <td style="border: 1px solid black; padding: 8px; text-align: center;"></td>
                        <td style="border: 1px solid black; padding: 8px;"></td>
                        <td style="border: 1px solid black; text-align: right; font-weight: bold; padding: 8px;">Total</td>
                        <td style="border: 1px solid black; padding: 8px; text-align: center;">{self.subtotal}</td>
                    </tr>
                </tfoot>
            </table>
        """

        body_html = f"""
            <div style="color: black;">
                <p style="margin-bottom: -5px;">Date: {date_str}</p>
            </div>
            {letter_content}
            {employee_table}
        """

        attachment_id = False
        if self.attachment_data:
            attachment = self.env['ir.attachment'].create({
                'name': self.attachment_name or 'attachment.pdf',
                'type': 'binary',
                'datas': self.attachment_data,
                'res_model': 'forwarding.letter',
                'res_id': self.id,
                'mimetype': 'application/pdf',
            })
            attachment_id = attachment.id

        mail_values = {
            'subject': subject,
            'body_html': body_html,
            'email_from': self.env.user.email or self.env.company.email,
            'email_to': self.email_id,
            'auto_delete': True,
        }
        if attachment_id:
            mail_values['attachment_ids'] = [(4, attachment_id)]

        mail = self.env['mail.mail'].create(mail_values)
        if mail:
            mail.send()
            self.hide_email_button = True
            self.message_post(body=f"Email sent successfully to {self.email_id} with subject '{subject}'.")
        else:
            raise UserError(_("Failed to create email. Please check the email configuration."))
        self.hide_email_button = True


class EmployeeForwardingLetter(models.Model):
    _name = 'employee.forwarding.letter'
    _description = 'Employee Forwarding Letter'

    employee = fields.Many2one(comodel_name="hr.employee", string='Employee', required=True)
    account_number = fields.Char(
        string="Bank Account Number", compute="_compute_account_number", store=True, readonly=False
    )
    salary_amount = fields.Float(string='Salary Amount', compute="_compute_salary_amount", store=True, readonly=True)
    forwarding_letter_id = fields.Many2one('forwarding.letter', string='Forwarding Letter', ondelete='cascade')

    @api.depends('employee')
    def _compute_account_number(self):
        for record in self:
            if record.employee:
                contract = self.env['hr.contract'].search([('employee_id', '=', record.employee.id)], limit=1)
                bank_account_number = contract.bank_account_id.acc_number if contract and contract.bank_account_id else False
                record.account_number = bank_account_number or False
            else:
                record.account_number = False

    @api.depends('employee', 'forwarding_letter_id.batch_number', 'forwarding_letter_id.template_id')
    def _compute_salary_amount(self):
        for record in self:
            salary_amount_value = 0.0
            if record.forwarding_letter_id and record.forwarding_letter_id.batch_number and record.employee:
                batch = record.forwarding_letter_id.batch_number
                for slip in batch.slip_ids:
                    if slip.employee_id == record.employee:
                        net_line = next(
                            (
                                line for line in slip.line_ids
                                if (line.category_id and (line.category_id.name == "Net" or line.category_id.code == "NET"))
                                or line.code == "NET"
                            ),
                            None,
                        )
                        if net_line:
                            salary_amount_value = net_line.total
                            break
            record.salary_amount = salary_amount_value

