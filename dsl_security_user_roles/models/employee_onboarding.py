# -*- coding: utf-8 -*-
import re

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DslEmployeeOnboarding(models.Model):
    _name = "dsl.employee.onboarding"
    _description = "Employee Onboarding"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _rec_name = "display_title"

    display_title = fields.Char(
        string="Reference",
        compute="_compute_display_title",
        store=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("overview", "Overview"),
            ("validated", "Validated"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
        copy=False,
    )
    wizard_step = fields.Selection(
        [
            ("user", "1. User Information"),
            ("employee", "2. Employee Information"),
            ("contract", "3. Contract Information"),
        ],
        string="Step",
        default="user",
        required=True,
        copy=False,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        readonly=True,
    )

    # -------------------------------------------------------------------------
    # Step 1: User Information
    # -------------------------------------------------------------------------
    user_name = fields.Char(string="Full Name", tracking=True)
    login_email = fields.Char(string="Email / Login", tracking=True)
    security_role_ids = fields.Many2many(
        "security.role",
        "dsl_onboarding_security_role_rel",
        "onboarding_id",
        "role_id",
        string="Assigned Role(s)",
    )

    # -------------------------------------------------------------------------
    # Step 2: Employee Information
    # -------------------------------------------------------------------------
    employee_name = fields.Char(string="Employee Name", tracking=True)
    image_1920 = fields.Image(string="Image", max_width=1920, max_height=1920)
    category_ids = fields.Many2many(
        "hr.employee.category",
        "dsl_onboarding_emp_category_rel",
        "onboarding_id",
        "category_id",
        string="Tags",
    )
    contract_type_id = fields.Many2one(
        "hr.contract.type",
        string="Contract Type",
        tracking=True,
    )
    employee_code = fields.Char(string="Employee ID", tracking=True)
    department_id = fields.Many2one("hr.department", string="Department", tracking=True)
    job_id = fields.Many2one("hr.job", string="Job Position", tracking=True)
    parent_id = fields.Many2one("hr.employee", string="Supervisor", tracking=True)
    address_id = fields.Many2one(
        "res.partner",
        string="Work Address",
        default=lambda self: self.env.company.partner_id,
    )
    leave_validation_level = fields.Selection(
        [
            ("1_layer", "1 Layer (Supervisor Only)"),
            ("2_layer", "2 Layer (Supervisor + Approver)"),
            ("no_validation", "No Validation (Auto-Approve)"),
        ],
        string="Leave Validation",
        default="2_layer",
        required=True,
        tracking=True,
    )
    approver_id = fields.Many2one(
        "hr.employee",
        string="Approver",
        tracking=True,
        help="Second-level approver used when Leave Validation is 2 Layer (Supervisor + Approver).",
    )
    work_phone = fields.Char(string="Work Phone")

    # -------------------------------------------------------------------------
    # Step 3: Contract Information
    # -------------------------------------------------------------------------
    contract_name = fields.Char(string="Contract Reference", tracking=True)
    date_start = fields.Date(
        string="Joining Date",
        default=fields.Date.context_today,
        tracking=True,
    )
    resource_calendar_id = fields.Many2one(
        "resource.calendar",
        string="Working Schedule",
        default=lambda self: self.env.company.resource_calendar_id,
    )
    structure_type_id = fields.Many2one(
        "hr.payroll.structure.type",
        string="Salary Structure Type",
        default=lambda self: self._default_structure_type_id(),
    )
    struct_id = fields.Many2one(
        "hr.payroll.structure",
        string="Salary Structure",
    )
    payment_type = fields.Selection(
        [
            ("cash", "Cash"),
            ("bank", "Bank"),
            ("cheque", "Cheque"),
        ],
        string="Payment Type",
        default="cash",
        required=True,
        tracking=True,
    )
    bank_acc_number = fields.Char(string="Bank Account Number", tracking=True)
    bank_id = fields.Many2one("res.bank", string="Bank")
    wage = fields.Monetary(
        string="Gross Salary",
        currency_field="currency_id",
        tracking=True,
    )

    # -------------------------------------------------------------------------
    # Created Records & Audit Metadata
    # -------------------------------------------------------------------------
    created_user_id = fields.Many2one("res.users", string="Created User", readonly=True, copy=False)
    created_employee_id = fields.Many2one("hr.employee", string="Created Employee", readonly=True, copy=False)
    created_contract_id = fields.Many2one("hr.contract", string="Created Contract", readonly=True, copy=False)
    validated_by_id = fields.Many2one("res.users", string="Validated By", readonly=True, copy=False)
    validated_date = fields.Datetime(string="Validated On", readonly=True, copy=False)

    @api.model
    def _default_structure_type_id(self):
        StructType = self.env["hr.payroll.structure.type"].sudo()
        emp_type = StructType.search([("name", "=", "Employee")], limit=1)
        if not emp_type:
            emp_type = StructType.search([("name", "ilike", "Employee")], limit=1)
        if not emp_type:
            emp_type = StructType.search([], limit=1)
        return emp_type

    @api.depends("employee_name", "user_name", "employee_code")
    def _compute_display_title(self):
        for rec in self:
            base_name = (rec.employee_name or rec.user_name or "").strip()
            code = (rec.employee_code or "").strip()
            if base_name and code:
                rec.display_title = f"({code}) {base_name}"
            elif base_name:
                rec.display_title = base_name
            else:
                rec.display_title = _("New Onboarding")

    # -------------------------------------------------------------------------
    # Onchange Automations
    # -------------------------------------------------------------------------
    @api.onchange("user_name")
    def _onchange_user_name(self):
        if self.user_name:
            name_clean = self.user_name.strip()
            prev_user_name = (self._origin.user_name or "").strip()
            curr_emp_name = (self.employee_name or "").strip()
            curr_contract_name = (self.contract_name or "").strip()
            if not curr_emp_name or curr_emp_name == prev_user_name or self.wizard_step == "user":
                self.employee_name = name_clean
            if (
                not curr_contract_name
                or curr_contract_name in (prev_user_name, curr_emp_name)
                or self.wizard_step == "user"
            ):
                self.contract_name = (self.employee_name or name_clean).strip()

    @api.onchange("employee_name")
    def _onchange_employee_name(self):
        if self.employee_name:
            name_clean = self.employee_name.strip()
            prev_emp_name = (self._origin.employee_name or "").strip()
            curr_contract_name = (self.contract_name or "").strip()
            if not curr_contract_name or curr_contract_name == prev_emp_name or self.wizard_step == "employee":
                self.contract_name = name_clean

    def write(self, vals):
        if "user_name" in vals and vals.get("user_name") and "employee_name" not in vals:
            new_user_name = vals["user_name"].strip()
            for rec in self:
                old_user_name = (rec.user_name or "").strip()
                old_emp_name = (rec.employee_name or "").strip()
                old_contract_name = (rec.contract_name or "").strip()
                rec_vals = dict(vals)
                if not old_emp_name or old_emp_name == old_user_name or (rec.state == "draft" and rec.wizard_step == "user"):
                    rec_vals["employee_name"] = new_user_name
                    if (
                        "contract_name" not in rec_vals
                        and (
                            not old_contract_name
                            or old_contract_name in (old_user_name, old_emp_name)
                            or (rec.state == "draft" and rec.wizard_step == "user")
                        )
                    ):
                        rec_vals["contract_name"] = new_user_name
                super(DslEmployeeOnboarding, rec).write(rec_vals)
            return True
        if "employee_name" in vals and vals.get("employee_name") and "contract_name" not in vals:
            new_emp_name = vals["employee_name"].strip()
            for rec in self:
                old_emp_name = (rec.employee_name or "").strip()
                old_contract_name = (rec.contract_name or "").strip()
                rec_vals = dict(vals)
                if not old_contract_name or old_contract_name == old_emp_name or (rec.state == "draft" and rec.wizard_step == "employee"):
                    rec_vals["contract_name"] = new_emp_name
                super(DslEmployeeOnboarding, rec).write(rec_vals)
            return True
        return super().write(vals)

    @api.onchange("payment_type")
    def _onchange_payment_type(self):
        if self.payment_type != "bank":
            self.bank_acc_number = False
            self.bank_id = False

    @api.onchange("leave_validation_level")
    def _onchange_leave_validation_level(self):
        if self.leave_validation_level != "2_layer":
            self.approver_id = False

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if self.company_id:
            if not self.address_id:
                self.address_id = self.company_id.partner_id
            if not self.resource_calendar_id:
                self.resource_calendar_id = self.company_id.resource_calendar_id

    # -------------------------------------------------------------------------
    # Validation Helpers
    # -------------------------------------------------------------------------
    def _validate_step_user(self):
        self.ensure_one()
        if not (self.user_name or "").strip():
            raise ValidationError(_("Please enter the User Full Name."))
        login_clean = (self.login_email or "").strip().lower()
        if not login_clean:
            raise ValidationError(_("Please enter the User Email / Login."))
        if not EMAIL_REGEX.match(login_clean):
            raise ValidationError(_("Please enter a valid Email address (e.g. name@domain.com)."))
        if not self.security_role_ids:
            raise ValidationError(_("Please assign at least one Role to the user."))
        existing_user = self.env["res.users"].sudo().with_context(active_test=False).search(
            [("login", "=ilike", login_clean)],
            limit=1,
        )
        if existing_user:
            raise ValidationError(
                _("A user with Email / Login '%s' already exists in the system (%s).")
                % (login_clean, existing_user.name)
            )

    def _validate_step_employee(self):
        self.ensure_one()
        if not (self.employee_name or "").strip():
            raise ValidationError(_("Please enter the Employee Name."))
        emp_code = (self.employee_code or "").strip()
        if emp_code:
            Emp = self.env["hr.employee"].sudo().with_context(
                active_test=False, show_all_employees=True
            )
            if "employee_id" in Emp._fields:
                existing_emp = Emp.search([("employee_id", "=", emp_code)], limit=1)
                if existing_emp:
                    raise ValidationError(
                        _("Employee ID '%s' already exists (%s). Please use a unique Employee ID.")
                        % (emp_code, existing_emp.name)
                    )
        if self.leave_validation_level == "2_layer" and not self.approver_id:
            raise ValidationError(
                _("Please select an Approver when Leave Validation is set to '2 Layer (Supervisor + Approver)'.")
            )

    def _validate_step_contract(self):
        self.ensure_one()
        if not (self.contract_name or "").strip():
            raise ValidationError(_("Please enter the Contract Reference."))
        if not self.date_start:
            raise ValidationError(_("Please enter the Joining Date."))
        if not self.resource_calendar_id:
            raise ValidationError(_("Please select a Working Schedule."))
        if not self.struct_id:
            raise ValidationError(_("Please select a Salary Structure."))
        if self.payment_type == "bank" and not (self.bank_acc_number or "").strip():
            raise ValidationError(_("Please enter the Bank Account Number when Payment Type is Bank."))
        if self.wage < 0:
            raise ValidationError(_("Gross Salary cannot be negative."))

    # -------------------------------------------------------------------------
    # Step & Stage Navigation Actions
    # -------------------------------------------------------------------------
    def action_next_to_employee(self):
        self.ensure_one()
        self._validate_step_user()
        vals = {"wizard_step": "employee"}
        if not (self.employee_name or "").strip():
            vals["employee_name"] = self.user_name.strip()
        self.write(vals)
        return True

    def action_prev_to_user(self):
        self.ensure_one()
        self.write({"wizard_step": "user"})
        return True

    def action_next_to_contract(self):
        self.ensure_one()
        self._validate_step_employee()
        vals = {"wizard_step": "contract"}
        if not (self.contract_name or "").strip():
            vals["contract_name"] = (self.employee_name or self.user_name or "").strip()
        self.write(vals)
        return True

    def action_prev_to_employee(self):
        self.ensure_one()
        self.write({"wizard_step": "employee"})
        return True

    def action_submit_overview(self):
        self.ensure_one()
        if not (self.employee_name or "").strip() and (self.user_name or "").strip():
            self.employee_name = self.user_name.strip()
        if not (self.contract_name or "").strip() and (self.employee_name or "").strip():
            self.contract_name = self.employee_name.strip()
        self._validate_step_user()
        self._validate_step_employee()
        self._validate_step_contract()
        self.write({"state": "overview"})
        return True

    def action_back_to_draft(self):
        self.ensure_one()
        if self.state != "overview":
            raise UserError(_("Only records in Overview stage can be returned to Draft."))
        self.write({"state": "draft", "wizard_step": "user"})
        return True

    def action_validate(self):
        """
        Atomically creates:
          1. res.users (with assigned security roles + automatic Odoo invitation email)
          2. hr.employee (linked to user + custom employee_id & leave settings)
          3. res.partner.bank (if Payment Type == 'bank')
          4. hr.contract (Running / 'open' state)
        """
        for rec in self:
            if rec.state != "overview":
                raise UserError(_("Only records in the Overview stage can be validated."))

            if not (rec.employee_name or "").strip() and (rec.user_name or "").strip():
                rec.employee_name = rec.user_name.strip()
            if not (rec.contract_name or "").strip() and (rec.employee_name or "").strip():
                rec.contract_name = rec.employee_name.strip()

            rec._validate_step_user()
            rec._validate_step_employee()
            rec._validate_step_contract()

            login_clean = rec.login_email.strip().lower()
            user_name_clean = rec.user_name.strip()
            emp_name_clean = rec.employee_name.strip()
            contract_name_clean = rec.contract_name.strip()
            emp_code_clean = (rec.employee_code or "").strip()

            # 1. Create res.users (auth_signup automatically sends invitation email)
            user_vals = {
                "name": user_name_clean,
                "login": login_clean,
                "email": login_clean,
                "company_id": rec.company_id.id,
                "company_ids": [(6, 0, [rec.company_id.id])],
                "security_role_ids": [(6, 0, rec.security_role_ids.ids)],
            }
            if rec.image_1920:
                user_vals["image_1920"] = rec.image_1920
            new_user = self.env["res.users"].sudo().create(user_vals)

            # 2. Create hr.employee linked to created user
            EmpModel = self.env["hr.employee"].sudo()
            emp_vals = {
                "name": emp_name_clean,
                "user_id": new_user.id,
                "work_email": login_clean,
                "work_phone": (rec.work_phone or "").strip() or False,
                "category_ids": [(6, 0, rec.category_ids.ids)],
                "department_id": rec.department_id.id or False,
                "job_id": rec.job_id.id or False,
                "parent_id": rec.parent_id.id or False,
                "address_id": rec.address_id.id or False,
                "company_id": rec.company_id.id,
                "resource_calendar_id": rec.resource_calendar_id.id or False,
            }
            if rec.image_1920:
                emp_vals["image_1920"] = rec.image_1920
            if "employee_id" in EmpModel._fields and emp_code_clean:
                emp_vals["employee_id"] = emp_code_clean
            if "leave_validation_level" in EmpModel._fields and rec.leave_validation_level:
                emp_vals["leave_validation_level"] = rec.leave_validation_level
            if (
                "supervisor_id" in EmpModel._fields
                and rec.leave_validation_level == "2_layer"
                and rec.approver_id
            ):
                emp_vals["supervisor_id"] = rec.approver_id.id

            new_employee = EmpModel.create(emp_vals)

            # Sync Employee ID to Partner ref (matching daffodil_employee_extension behavior)
            if emp_code_clean and new_user.partner_id:
                new_user.partner_id.sudo().write({"ref": emp_code_clean})

            # 3. Create / Link Bank Account if Payment Type is Bank
            bank_account = False
            if rec.payment_type == "bank" and (rec.bank_acc_number or "").strip():
                acc_num = rec.bank_acc_number.strip()
                BankAcc = self.env["res.partner.bank"].sudo()
                bank_account = BankAcc.search([("acc_number", "=", acc_num)], limit=1)
                if not bank_account:
                    bank_vals = {
                        "acc_number": acc_num,
                        "partner_id": new_user.partner_id.id,
                        "acc_holder_name": emp_name_clean,
                        "company_id": rec.company_id.id,
                    }
                    if rec.bank_id:
                        bank_vals["bank_id"] = rec.bank_id.id
                    bank_account = BankAcc.create(bank_vals)
                if "bank_account_id" in EmpModel._fields:
                    new_employee.write({"bank_account_id": bank_account.id})

            # 4. Create hr.contract in Running ('open') state
            ContractModel = self.env["hr.contract"].sudo()
            contract_vals = {
                "name": contract_name_clean,
                "employee_id": new_employee.id,
                "department_id": rec.department_id.id or False,
                "job_id": rec.job_id.id or False,
                "contract_type_id": rec.contract_type_id.id or False,
                "date_start": rec.date_start,
                "resource_calendar_id": rec.resource_calendar_id.id or False,
                "structure_type_id": rec.structure_type_id.id or False,
                "company_id": rec.company_id.id,
                "wage": rec.wage,
                "state": "open",
            }
            if "struct_id" in ContractModel._fields and rec.struct_id:
                contract_vals["struct_id"] = rec.struct_id.id
            if "payment_type" in ContractModel._fields and rec.payment_type:
                contract_vals["payment_type"] = rec.payment_type
            if "bank_account_id" in ContractModel._fields and bank_account:
                contract_vals["bank_account_id"] = bank_account.id

            new_contract = ContractModel.create(contract_vals)

            rec.sudo().write({
                "state": "validated",
                "created_user_id": new_user.id,
                "created_employee_id": new_employee.id,
                "created_contract_id": new_contract.id,
                "validated_by_id": self.env.user.id,
                "validated_date": fields.Datetime.now(),
            })

            role_names = ", ".join(rec.security_role_ids.mapped("name"))
            rec.message_post(
                body=Markup(
                    "<p><strong>Employee Onboarding Validated</strong></p>"
                    "<ul>"
                    "<li><strong>User:</strong> %s (<code>%s</code>) — Roles: %s — Invitation email sent</li>"
                    "<li><strong>Employee:</strong> %s</li>"
                    "<li><strong>Contract (Running):</strong> %s</li>"
                    "</ul>"
                )
                % (
                    new_user.name,
                    new_user.login,
                    role_names,
                    new_employee.display_name,
                    new_contract.name,
                )
            )
        return True

    # -------------------------------------------------------------------------
    # Smart Button & Navigation Actions
    # -------------------------------------------------------------------------
    def action_open_onboarding_record(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.display_title or _("Employee Onboarding"),
            "res_model": "dsl.employee.onboarding",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_created_user(self):
        self.ensure_one()
        if not self.created_user_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("User"),
            "res_model": "res.users",
            "res_id": self.created_user_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_created_employee(self):
        self.ensure_one()
        if not self.created_employee_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Employee"),
            "res_model": "hr.employee",
            "res_id": self.created_employee_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_created_contract(self):
        self.ensure_one()
        if not self.created_contract_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Contract"),
            "res_model": "hr.contract",
            "res_id": self.created_contract_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def unlink(self):
        for rec in self:
            if rec.state == "validated":
                raise UserError(_("You cannot delete a validated Employee Onboarding record."))
        return super().unlink()
