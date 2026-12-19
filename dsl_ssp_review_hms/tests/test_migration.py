import json
from unittest.mock import patch
from types import SimpleNamespace

from odoo import Command, fields
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.dsl_ssp_review_hms.controllers import main
from odoo.exceptions import AccessError, ValidationError
from werkzeug.exceptions import Forbidden, BadRequest, NotFound


@tagged('post_install', '-at_install')
class TestSSPMigration(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.sudo().groups_id |= cls.env.ref("dsl_ssp_review_hms.group_ssp_review_dashboard_manager")
        cls.review = cls.env['ssp.review'].create({'name': 'Migration review'})
        cls.dashboard = cls.env.ref('dsl_ssp_review_hms.ssp_review_dashboard_daily')

    def test_dashboard_and_template(self):
        for period in ('daily', 'weekly', 'monthly', 'quarterly'):
            dashboard = self.dashboard.with_context(periodicity=period)
            self.assertTrue(dashboard.start_date)
            self.assertEqual(len(json.loads(dashboard.company_statistics)), 2)
            self.review.periodicity = period
            html = self.review.template_id._render_field('body_html', self.review.ids)[self.review.id]
            self.assertIn('Migration review', html)
            self.assertNotIn('${', html)
        self.assertTrue(self.dashboard.with_context(periodicity=False).start_date)
        self.env['ssp.review']._cron_ssp_review_refresh()

    def test_post_reset_and_rebuild(self):
        today = fields.Date.today()
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner_a.id,
            'invoice_date': today,
            'invoice_line_ids': [Command.create({
                'name': 'Review test', 'quantity': 1, 'price_unit': 100,
                'account_id': self.company_data['default_account_revenue'].id,
                'tax_ids': [Command.clear()],
            })],
        })
        def income():
            return sum(self.env['ssp.review.income'].search([
                ('company_id', '=', self.env.company.id), ('date', '=', today),
            ]).mapped('total_value'))
        initial = income()
        invoice.action_post()
        self.assertAlmostEqual(income(), initial + 100)
        sales = self.review.compute_sales_data(self.env.company, today, today)
        self.assertGreaterEqual(sales['total_invoice_amount'], 100)
        invoice.button_draft()
        self.assertAlmostEqual(income(), initial)
        invoice.action_post()
        self.assertAlmostEqual(income(), initial + 100)
        self.dashboard.with_context(before_mail=True).generate_summary_data()
        self.assertAlmostEqual(income(), initial + 100)
        self.dashboard.with_context(before_mail=True).generate_summary_data()
        self.assertAlmostEqual(income(), initial + 100)

    def test_reports_and_access(self):
        today = fields.Date.to_string(fields.Date.today())
        rendered = []
        def render(template, values):
            result = self.env['ir.qweb']._render(template, values)
            rendered.append(result)
            return result
        fake_request = SimpleNamespace(env=self.env, render=render)
        report_types = (
            'total-invoiced-amount', 'total-invoice-received-amount', 'total-invoice-due-amount',
            'total-due-collection-amount', 'total-received-amount', 'total-invoice-refund-amount',
            'total-bill-amount', 'total-bill-paid-amount', 'total-bill-due_amount',
            'total-due-paid-amount', 'total-payment-amount', 'total-bill-refund-amount',
            'current-stock-value', 'cost-of-good-sold', 'cash-in-hand', 'cash-at-bank',
            'revenue', 'income', 'expense', 'payable', 'receivable',
        )
        controller = main.SSPReviewController()
        with patch.object(main, 'request', fake_request):
            for report_type in report_types:
                controller.ssp_review(self.env.company.id, report_type, today, today)
            with self.assertRaises(Forbidden):
                controller.ssp_review(0, 'income', today, today)
            with self.assertRaises(BadRequest):
                controller.ssp_review(self.env.company.id, 'income', 'invalid', today)
            with self.assertRaises(NotFound):
                controller.ssp_review(self.env.company.id, 'invalid', today, today)
        self.assertEqual(len(rendered), len(report_types))

    def test_batch_create_and_dates(self):
        records = self.env['ssp.review'].create([
            {'name': 'One', 'next_run_date': '2026-01-01'}, {'name': 'Two'},
        ])
        self.assertEqual(fields.Date.to_string(records[0].next_run_date), '2026-01-01')
        wizard = self.env['ssp.review.dashboard.custom.date'].create({
            'start_date': '2026-02-01', 'end_date': '2026-01-01',
        })
        with self.assertRaises(ValidationError):
            wizard.calculate_custom_date_wise_data()

    def test_partial_payment_allocation(self):
        today = fields.Date.today()
        from datetime import timedelta
        for move_type, payment_type, partner_type, account, method, result_key, due_key in (
            ('out_invoice', 'inbound', 'customer', self.company_data['default_account_revenue'], self.inbound_payment_method_line, 'total_invoice_received_amount', 'total_due_collection_amount'),
            ('in_invoice', 'outbound', 'supplier', self.company_data['default_account_expense'], self.outbound_payment_method_line, 'total_bill_paid_amount', 'total_due_paid_amount'),
        ):
            invoices = self.env['account.move'].create([{
                'move_type': move_type, 'partner_id': self.partner_a.id,
                'invoice_date': invoice_date,
                'invoice_line_ids': [Command.create({
                    'name': 'Allocated payment', 'quantity': 1, 'price_unit': amount,
                    'account_id': account.id, 'tax_ids': [Command.clear()],
                })],
            } for invoice_date, amount in ((today - timedelta(days=2), 40), (today, 100))])
            invoices.action_post()
            payment = self.env['account.payment'].create({
                'amount': 90, 'date': today, 'payment_type': payment_type,
                'partner_type': partner_type, 'partner_id': self.partner_a.id,
                'journal_id': self.company_data['default_journal_bank'].id,
                'payment_method_line_id': method.id,
            })
            payment.action_post()
            (invoices.line_ids + payment.move_id.line_ids).filtered(
                lambda line: line.account_type in ('asset_receivable', 'liability_payable')
            ).reconcile()
            compute = self.review.compute_sales_data if move_type == 'out_invoice' else self.review.compute_purchase_data
            result = compute(self.env.company, today, today)
            self.assertAlmostEqual(result[result_key], 50)
            self.assertAlmostEqual(result[due_key], 40)

    def test_scheduled_post_does_not_double_count(self):
        from datetime import timedelta
        future = fields.Date.today() + timedelta(days=5)
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': future,
            'journal_id': self.company_data['default_journal_misc'].id,
            'line_ids': [
                Command.create({'name': 'Debit', 'account_id': self.company_data['default_account_expense'].id, 'debit': 75}),
                Command.create({'name': 'Credit', 'account_id': self.company_data['default_account_revenue'].id, 'credit': 75}),
            ],
        })
        move._post(soft=True)
        self.assertEqual(move.state, 'draft')
        domain = [('company_id', '=', self.env.company.id), ('date', '=', future)]
        self.assertFalse(self.env['ssp.review.income'].search(domain))
        move.auto_post = 'no'
        move._post(soft=False)
        self.assertAlmostEqual(sum(self.env['ssp.review.income'].search(domain).mapped('total_value')), 75)


from odoo.tests import HttpCase


@tagged('post_install', '-at_install')
class TestSSPDashboardBrowser(HttpCase):
    def test_dashboard_chart(self):
        action = self.env.ref('dsl_ssp_review_hms.ssp_review_dashboard_daily_action')
        self.browser_js(
            '/web#action=%s' % action.id,
            """
            const canvas = document.querySelector('.ssp_graph_linechart canvas');
            const chart = Chart.getChart(canvas);
            if (!chart || chart.data.datasets.length !== 2) {
                throw new Error('Expected asset and investment chart datasets');
            }
            console.log('test successful');
            """,
            ready="document.querySelector('.ssp_graph_linechart canvas') && typeof Chart !== 'undefined' && Boolean(Chart.getChart(document.querySelector('.ssp_graph_linechart canvas')))",
            login='admin',
            timeout=60,
        )
