# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def _auto_init(self):
        super()._auto_init()
        # Self-healing: Ensure required standard account menus exist in ir.model.data
        # to prevent upgrade failures if the base account module was not updated.
        parent_reports = self.env.ref('account.menu_finance_reports', raise_if_not_found=False)
        parent_config = self.env.ref('account.menu_finance_configuration', raise_if_not_found=False)

        menus_to_ensure = [
            ('account', 'account_reports_management_menu', 'Management', parent_reports, 4),
            ('account', 'account_reports_partners_reports_menu', 'Partner Reports', parent_reports, 3),
            ('account', 'account_reports_legal_statements_menu', 'Statement Reports', parent_reports, 1),
            ('account', 'account_management_menu', 'Management', parent_config, 5),
            ('account', 'account_account_menu', 'Accounting', parent_config, 3),
        ]

        for module_name, xml_id, menu_name, parent_menu, seq in menus_to_ensure:
            if not self.env['ir.model.data'].search([('module', '=', module_name), ('name', '=', xml_id)], limit=1):
                menu = False
                if parent_menu:
                    menu = self.search([
                        ('name', '=', menu_name),
                        ('parent_id', '=', parent_menu.id)
                    ], limit=1)
                    if not menu:
                        menu = self.create({
                            'name': menu_name,
                            'parent_id': parent_menu.id,
                            'sequence': seq,
                        })
                if menu:
                    self.env['ir.model.data'].create({
                        'module': module_name,
                        'name': xml_id,
                        'model': 'ir.ui.menu',
                        'res_id': menu.id,
                        'noupdate': True,
                    })

    def _visible_menu_ids(self, debug=False):
        visible_ids = super()._visible_menu_ids(debug)
        # These menus should only be visible to accountants (users with group_account_readonly) and the group specified on the menu
        # We want to avoid moving these menus to the new `accountant` module
        if not self.env.user.has_group('account.group_account_readonly'):
            accounting_menus = [
                'dsl_accounting.account_tag_menu',
                'dsl_accounting.menu_account_group',
                'dsl_accounting.menu_action_account_report_multicurrency_revaluation',
            ]
            hidden_menu_ids = {self.env.ref(r).sudo().id for r in accounting_menus if self.env.ref(r, raise_if_not_found=False)}
            return visible_ids - hidden_menu_ids
        return visible_ids
