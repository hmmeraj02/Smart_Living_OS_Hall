from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class ConcernDashboardSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dashboard_config_id = fields.Many2one(
        'daff.dashboard.config',
        string="Dashboard Config",
        default=lambda self: self.env['daff.dashboard.config'].sudo().get_singleton()
    )

    # -----------------------
    # Related fields to the permanent daff.dashboard.config singleton.
    # Because they are related with readonly=False, Odoo's framework
    # will automatically load and save them. Since only the fields present
    # in the active view are submitted during settings save, this prevents
    # values from being cleared when other settings pages are saved.
    # -----------------------
    loan_balance_account_ids = fields.Many2many(
        related='dashboard_config_id.loan_balance_account_ids',
        readonly=False
    )
    stock_balance_account_ids = fields.Many2many(
        related='dashboard_config_id.stock_balance_account_ids',
        readonly=False
    )
    total_pf_account_ids = fields.Many2many(
        related='dashboard_config_id.total_pf_account_ids',
        readonly=False
    )
    pf_reserve_account_ids = fields.Many2many(
        related='dashboard_config_id.pf_reserve_account_ids',
        readonly=False
    )
    office_rent_account_ids = fields.Many2many(
        related='dashboard_config_id.office_rent_account_ids',
        readonly=False
    )
    office_rent_due_account_ids = fields.Many2many(
        related='dashboard_config_id.office_rent_due_account_ids',
        readonly=False
    )
    common_fund_payment_account_ids = fields.Many2many(
        related='dashboard_config_id.common_fund_payment_account_ids',
        readonly=False
    )
    common_fund_due_account_ids = fields.Many2many(
        related='dashboard_config_id.common_fund_due_account_ids',
        readonly=False
    )
    remuneration_payment_account_ids = fields.Many2many(
        related='dashboard_config_id.remuneration_payment_account_ids',
        readonly=False
    )
    remuneration_due_account_ids = fields.Many2many(
        related='dashboard_config_id.remuneration_due_account_ids',
        readonly=False
    )
    tax_vat_payment_account_ids = fields.Many2many(
        related='dashboard_config_id.tax_vat_payment_account_ids',
        readonly=False
    )
    tax_vat_payable_account_ids = fields.Many2many(
        related='dashboard_config_id.tax_vat_payable_account_ids',
        readonly=False
    )
    gf_reserve_account_ids = fields.Many2many(
        related='dashboard_config_id.gf_reserve_account_ids',
        readonly=False
    )
    advance_employee_loan_account_ids = fields.Many2many(
        related='dashboard_config_id.advance_employee_loan_account_ids',
        readonly=False
    )

    # Note: All 14 fields above are related (readonly=False) to the permanent
    # daff.dashboard.config singleton record via dashboard_config_id.
    # Odoo automatically reads and writes only the fields present in the active
    # settings view, preventing accidental clearing when saving other settings pages.