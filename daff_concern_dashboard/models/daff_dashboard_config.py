from odoo import models, fields, api


class DaffDashboardConfig(models.Model):
    """
    Permanent singleton model to store DAFF Dashboard account configuration.
    Using a regular Model (not TransientModel) ensures records are NEVER
    auto-vacuumed by Odoo, so Many2many selections persist indefinitely.
    """
    _name = 'daff.dashboard.config'
    _description = 'DAFF Concern Dashboard Configuration'

    name = fields.Char(
        string='Name',
        default='DAFF Dashboard Config',
        required=True,
        readonly=True
    )

    # -----------------------
    # Table 3E - Balance Fields
    # -----------------------
    loan_balance_account_ids = fields.Many2many(
        'account.account',
        'daff_config_loan_balance_rel',
        'config_id', 'account_id',
        string="Loan Balance Accounts"
    )
    stock_balance_account_ids = fields.Many2many(
        'account.account',
        'daff_config_stock_balance_rel',
        'config_id', 'account_id',
        string="Stock Balance Accounts"
    )
    total_pf_account_ids = fields.Many2many(
        'account.account',
        'daff_config_total_pf_rel',
        'config_id', 'account_id',
        string="Total PF Accounts"
    )
    pf_reserve_account_ids = fields.Many2many(
        'account.account',
        'daff_config_pf_reserve_rel',
        'config_id', 'account_id',
        string="PF Reserve Accounts"
    )

    # -----------------------
    # Table 3F - Payment / Due Fields
    # -----------------------
    office_rent_account_ids = fields.Many2many(
        'account.account',
        'daff_config_office_rent_rel',
        'config_id', 'account_id',
        string="Office Rent Accounts"
    )
    office_rent_due_account_ids = fields.Many2many(
        'account.account',
        'daff_config_office_rent_due_rel',
        'config_id', 'account_id',
        string="Office Rent Due Accounts"
    )
    common_fund_payment_account_ids = fields.Many2many(
        'account.account',
        'daff_config_common_fund_payment_rel',
        'config_id', 'account_id',
        string="Common Fund Payment Accounts"
    )
    common_fund_due_account_ids = fields.Many2many(
        'account.account',
        'daff_config_common_fund_due_rel',
        'config_id', 'account_id',
        string="Common Fund Due Accounts"
    )
    remuneration_payment_account_ids = fields.Many2many(
        'account.account',
        'daff_config_remuneration_payment_rel',
        'config_id', 'account_id',
        string="Remuneration Payment Accounts"
    )
    remuneration_due_account_ids = fields.Many2many(
        'account.account',
        'daff_config_remuneration_due_rel',
        'config_id', 'account_id',
        string="Remuneration Due Accounts"
    )
    tax_vat_payment_account_ids = fields.Many2many(
        'account.account',
        'daff_config_tax_vat_payment_rel',
        'config_id', 'account_id',
        string="Tax & VAT Payment Accounts"
    )
    tax_vat_payable_account_ids = fields.Many2many(
        'account.account',
        'daff_config_tax_vat_payable_rel',
        'config_id', 'account_id',
        string="Tax & VAT Payable Accounts"
    )
    gf_reserve_account_ids = fields.Many2many(
        'account.account',
        'daff_config_gf_reserve_rel',
        'config_id', 'account_id',
        string="G.F Reserve Accounts"
    )
    advance_employee_loan_account_ids = fields.Many2many(
        'account.account',
        'daff_config_advance_employee_loan_rel',
        'config_id', 'account_id',
        string="Advance / Employee Loan Accounts"
    )

    @api.model
    def get_singleton(self):
        """
        Returns the single configuration record.
        Creates it automatically if it does not exist yet.
        """
        record = self.sudo().search([], limit=1)
        if not record:
            record = self.sudo().create({'name': 'DAFF Dashboard Config'})
        return record

    @api.model
    def action_open_settings(self):
        """
        Opens the singleton Journal Settings form directly so authorized managers
        (Administration: Access Rights / Accounting Advisor) can configure
        accounts without needing full Administration: Settings (base.group_system).
        """
        config = self.get_singleton()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Journal Settings',
            'res_model': 'daff.dashboard.config',
            'res_id': config.id,
            'view_mode': 'form',
            'view_id': self.env.ref('daff_concern_dashboard.view_daff_dashboard_config_form').id,
            'target': 'current',
        }
